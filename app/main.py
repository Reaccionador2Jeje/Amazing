import os
import re
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from app.d1 import first, rows, run
from app.search import build_fts_query, normalize_terms, merge_results

DEFAULT_ISSUER = "https://atdev-accounts.cristopheriguaran-7.workers.dev"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def setting(request: Request, name: str, default: str = "") -> str:
    env = request.scope.get("env")
    value = getattr(env, name, None) if env is not None else None
    return str(value or os.getenv(name, default))



app = FastAPI(title="Amazing Search API", version="0.3.0")


@app.get("/healthz")
async def healthz(request: Request):
    await first(request, "SELECT 1 AS healthy")
    count = await first(request, "SELECT count(*) AS indexed_pages FROM search_pages")
    return {"status": "ok", "database": "cloudflare-d1", "indexed_pages": count["indexed_pages"]}


@app.get("/api/config")
def public_config(request: Request):
    return {"issuer": setting(request, "ACCOUNTS_ISSUER", DEFAULT_ISSUER).rstrip("/"),
            "client_id": setting(request, "OIDC_CLIENT_ID"),
            "redirect_uri": setting(request, "OIDC_REDIRECT_URI"),
            "cloudinary_cloud_name": setting(request, "CLOUDINARY_CLOUD_NAME").strip(),
            "cloudinary_upload_preset": setting(request, "CLOUDINARY_UPLOAD_PRESET").strip()}


async def account_for(request: Request):
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "authentication_required")
    issuer = setting(request, "ACCOUNTS_ISSUER", DEFAULT_ISSUER).rstrip("/")
    async with httpx.AsyncClient(timeout=8) as client:
        try:
            response = await client.get(issuer + "/oauth/userinfo", headers={"Authorization": authorization})
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            raise HTTPException(401, "invalid_atdev_session")


@app.get("/api/me")
async def me(request: Request):
    user = await account_for(request)
    return {"authenticated": True, "user": {k: user.get(k) for k in ("sub", "preferred_username", "name", "email") if user.get(k)}}


async def searxng_search(request: Request, q: str, page: int = 1):
    base = setting(request, "SEARXNG_URL", "https://search.utilibre.org").strip().rstrip("/")
    if not base:
        return []
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(6.0), follow_redirects=True,
                                     headers={"Accept": "application/json", "User-Agent": "AmazingSearch/0.4 (+https://github.com/Reaccionador2Jeje/Amazing)"}) as client:
            response = await client.get(base + "/search", params={
                "q": q, "format": "json", "pageno": page, "language": "auto", "safesearch": 1
            })
            response.raise_for_status()
            payload = response.json()
        results = []
        for item in payload.get("results", [])[:10]:
            url = str(item.get("url") or "").strip()
            if not url.startswith(("https://", "http://")):
                continue
            results.append({
                "url": url,
                "title": str(item.get("title") or url)[:300],
                "description": str(item.get("content") or item.get("description") or "")[:1000],
                "source": "searxng",
            })
            await run(request, """INSERT OR IGNORE INTO crawl_queue(url,depth,discovered_from)
                VALUES(?,0,'searxng')""", url)
        return results
    except (httpx.HTTPError, ValueError, TypeError):
        return []


@app.get("/api/search")
async def search(request: Request, q: str = Query(min_length=1, max_length=200), page: int = Query(1, ge=1, le=100)):
    terms = normalize_terms(q)
    if not terms:
        return {"query": q, "page": page, "results": [], "indexed_pages": 0,
                "provider": "amazing", "external_results": 0}
    await run(request, """INSERT INTO search_metrics(id,total_searches,last_searched) VALUES(1,1,CURRENT_TIMESTAMP)
        ON CONFLICT(id) DO UPDATE SET total_searches=total_searches+1,last_searched=CURRENT_TIMESTAMP""")
    for term in set(terms):
        await run(request, """INSERT INTO search_terms(term,search_count,last_searched)
            VALUES(?,1,CURRENT_TIMESTAMP)
            ON CONFLICT(term) DO UPDATE SET search_count=search_count+1,last_searched=CURRENT_TIMESTAMP""", term[:64])

    strict_query = build_fts_query(terms, operator="AND")
    loose_query = build_fts_query(terms, operator="OR")
    phrase = q.strip()[:200]
    local = await rows(request, """SELECT p.url,p.title,p.description,p.language,
        snippet(search_pages_fts,2,'','', ' … ',22) AS snippet,
        bm25(search_pages_fts,10.0,5.0,1.0) AS relevance_score,
        (SELECT COUNT(*) FROM search_links l WHERE l.target_url=p.url) AS authority_links,
        (SELECT COUNT(*) FROM search_pages newer
          WHERE newer.canonical_url=p.canonical_url AND newer.url<>p.url) AS duplicate_variants
        FROM search_pages_fts JOIN search_pages p ON p.id=search_pages_fts.rowid
        WHERE search_pages_fts MATCH ?
        ORDER BY CASE WHEN instr(lower(p.title),lower(?))>0 THEN 0 ELSE 1 END,
                 authority_links DESC, duplicate_variants ASC,
                 relevance_score ASC,p.fetched_at DESC
        LIMIT ? OFFSET ?""", strict_query, phrase, 10, (page - 1) * 10)
    match_mode = "all_terms"
    if not local and len(terms) > 1:
        local = await rows(request, """SELECT p.url,p.title,p.description,p.language,
            snippet(search_pages_fts,2,'','', ' … ',22) AS snippet,
            bm25(search_pages_fts,10.0,5.0,1.0) AS relevance_score,
            (SELECT COUNT(*) FROM search_links l WHERE l.target_url=p.url) AS authority_links,
            (SELECT COUNT(*) FROM search_pages newer
              WHERE newer.canonical_url=p.canonical_url AND newer.url<>p.url) AS duplicate_variants
            FROM search_pages_fts JOIN search_pages p ON p.id=search_pages_fts.rowid
            WHERE search_pages_fts MATCH ?
            ORDER BY CASE WHEN instr(lower(p.title),lower(?))>0 THEN 0 ELSE 1 END,
                         authority_links DESC, duplicate_variants ASC,
                         relevance_score ASC,p.fetched_at DESC
            LIMIT ? OFFSET ?""", loose_query, phrase, 10, (page - 1) * 10)
        match_mode = "any_term"
    external = await searxng_search(request, q, page)
    combined = merge_results(local, external)
    count = await first(request, "SELECT count(*) AS indexed_pages FROM search_pages")
    return {"query": q, "page": page, "results": combined[:10],
            "indexed_pages": count["indexed_pages"], "provider": "amazing",
            "match_mode": match_mode, "external_results": len(external)}


@app.get("/api/images")
async def image_search(request: Request, q: str = Query(min_length=1, max_length=200), page: int = Query(1, ge=1, le=100)):
    terms = re.findall(r"[\w-]+", q, flags=re.UNICODE)[:12]
    if not terms:
        return {"query": q, "page": page, "results": []}
    await run(request, """INSERT INTO search_metrics(id,total_searches,last_searched) VALUES(1,1,CURRENT_TIMESTAMP)
        ON CONFLICT(id) DO UPDATE SET total_searches=total_searches+1,last_searched=CURRENT_TIMESTAMP""")
    ignored = {"the", "and", "for", "with", "from", "that", "this", "what", "como", "para", "con", "una", "uno", "los", "las", "del", "por", "que", "www", "http", "https"}
    for term in set(token.lower() for token in terms if len(token) > 1 and token.lower() not in ignored):
        await run(request, """INSERT INTO search_terms(term,search_count,last_searched)
            VALUES(?,1,CURRENT_TIMESTAMP)
            ON CONFLICT(term) DO UPDATE SET search_count=search_count+1,last_searched=CURRENT_TIMESTAMP""", term[:64])
    fts_query = " OR ".join('"' + term.replace('"', '""') + '"*' for term in terms)
    result = await rows(request, """SELECT i.image_url,i.page_url,i.title,i.alt_text,i.page_title,
        bm25(search_images_fts) AS score
        FROM search_images_fts JOIN search_images i ON i.id=search_images_fts.rowid
        WHERE search_images_fts MATCH ? ORDER BY score ASC,i.fetched_at DESC LIMIT ? OFFSET ?""",
        fts_query, 24, (page - 1) * 24)
    return {"query": q, "page": page, "results": result}


@app.get("/api/trending")
async def trending(request: Request):
    # Suppress low-volume terms so individual searches are not exposed.
    terms = await rows(request, """SELECT term,search_count FROM search_terms
        WHERE search_count>=5 ORDER BY search_count DESC,last_searched DESC LIMIT 10""")
    return {"trending": terms}


@app.get("/api/storage/status")
async def storage_status(request: Request):
    cloud_name = setting(request, "CLOUDINARY_CLOUD_NAME").strip()
    upload_preset = setting(request, "CLOUDINARY_UPLOAD_PRESET").strip()
    return {
        "provider": "cloudinary",
        "configured": bool(cloud_name and upload_preset),
        "upload_mode": "unsigned_public",
        "private_credentials_required": False,
    }


@app.get("/api/stats")
async def stats(request: Request):
    count = await first(request, "SELECT count(*) AS indexed_pages FROM search_pages")
    images = await first(request, "SELECT count(*) AS indexed_images FROM search_images")
    searches = await first(request, "SELECT total_searches FROM search_metrics WHERE id=1")
    queue = await first(request, """SELECT COUNT(*) AS queued_urls,
        SUM(CASE WHEN processed_at IS NULL AND attempts<5 THEN 1 ELSE 0 END) AS pending_urls,
        SUM(CASE WHEN attempts>=5 THEN 1 ELSE 0 END) AS failed_urls FROM crawl_queue""")
    return {"indexed_pages": count["indexed_pages"], "indexed_images": images["indexed_images"],
            "total_searches": searches["total_searches"], "queued_urls": queue["queued_urls"],
            "pending_urls": queue["pending_urls"] or 0, "failed_urls": queue["failed_urls"] or 0, "status": "ok"}


@app.get("/{asset_path:path}")
async def frontend(asset_path: str, request: Request):
    target = asset_path or "index.html"
    env = request.scope.get("env")
    assets = getattr(env, "ASSETS", None) if env is not None else None
    if assets is not None:
        upstream = await assets.fetch("https://assets.local/" + target)
        return Response(content=await upstream.bytes(), status_code=upstream.status,
                        headers={"content-type": upstream.headers.get("content-type", "application/octet-stream")})
    candidate = (WEB_DIR / target).resolve()
    if candidate != WEB_DIR and WEB_DIR not in candidate.parents:
        raise HTTPException(404, "not_found")
    if candidate.is_dir():
        candidate = candidate / "index.html"
    if not candidate.is_file():
        raise HTTPException(404, "not_found")
    return FileResponse(candidate)
