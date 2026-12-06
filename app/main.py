import hashlib
import os
import re
import uuid
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from app.d1 import first, rows, run
from app.tigris import authorization_headers, presign_url

DEFAULT_ISSUER = "https://atdev-accounts.cristopheriguaran-7.workers.dev"
DEFAULT_TIGRIS_ENDPOINT = "https://t3.storage.dev"
MAX_IMAGE_UPLOAD = 8 * 1024 * 1024
IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
    "image/avif": "avif",
}
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def setting(request: Request, name: str, default: str = "") -> str:
    env = request.scope.get("env")
    value = getattr(env, name, None) if env is not None else None
    return str(value or os.getenv(name, default))


def tigris_config(request: Request) -> tuple[str, str, str, str]:
    return (
        setting(request, "TIGRIS_ENDPOINT", DEFAULT_TIGRIS_ENDPOINT).strip().rstrip("/"),
        setting(request, "TIGRIS_BUCKET").strip(),
        setting(request, "TIGRIS_ACCESS_KEY").strip(),
        setting(request, "TIGRIS_SECRET_KEY").strip(),
    )


def user_storage_prefix(user: dict) -> str:
    subject = str(user.get("sub") or "")
    if not subject:
        raise HTTPException(401, "invalid_atdev_session")
    return "uploads/" + hashlib.sha256(subject.encode("utf-8")).hexdigest()[:24] + "/"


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
            "redirect_uri": setting(request, "OIDC_REDIRECT_URI")}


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


@app.get("/api/search")
async def search(request: Request, q: str = Query(min_length=1, max_length=200), page: int = Query(1, ge=1, le=100)):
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
    # Prefix matching makes short queries useful (for example, "a" matches "Amazing").
    fts_query = " OR ".join('"' + term.replace('"', '""') + '"*' for term in terms)
    result = await rows(request, """SELECT p.url,p.title,p.description,bm25(search_pages_fts) AS score
        FROM search_pages_fts JOIN search_pages p ON p.id=search_pages_fts.rowid
        WHERE search_pages_fts MATCH ? ORDER BY score ASC,p.fetched_at DESC LIMIT ? OFFSET ?""",
        fts_query, 10, (page - 1) * 10)
    count = await first(request, "SELECT count(*) AS indexed_pages FROM search_pages")
    return {"query": q, "page": page, "results": result, "indexed_pages": count["indexed_pages"]}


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
    endpoint, bucket, access_key, secret_key = tigris_config(request)
    if not all((bucket, access_key, secret_key)):
        return {"provider": "tigris", "configured": False, "reachable": False}
    try:
        url = presign_url(
            "HEAD", endpoint=endpoint, bucket=bucket, key="",
            access_key=access_key, secret_key=secret_key, expires=30,
        )
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0), follow_redirects=False) as client:
            response = await client.head(url)
        return {
            "provider": "tigris",
            "configured": True,
            "reachable": response.status_code == 200,
            "bucket": bucket,
            "http_status": response.status_code,
        }
    except (httpx.HTTPError, ValueError):
        return {"provider": "tigris", "configured": True, "reachable": False, "bucket": bucket}


@app.post("/api/storage/upload")
async def storage_upload(request: Request):
    user = await account_for(request)
    prefix = user_storage_prefix(user)
    endpoint, bucket, access_key, secret_key = tigris_config(request)
    if not all((bucket, access_key, secret_key)):
        raise HTTPException(503, "tigris_not_configured")

    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    extension = IMAGE_TYPES.get(content_type)
    if not extension:
        raise HTTPException(415, "unsupported_image_type")
    body = await request.body()
    if not body:
        raise HTTPException(400, "empty_image")
    if len(body) > MAX_IMAGE_UPLOAD:
        raise HTTPException(413, "image_too_large")

    key = prefix + uuid.uuid4().hex + "." + extension
    url, headers = authorization_headers(
        "PUT", endpoint=endpoint, bucket=bucket, key=key,
        access_key=access_key, secret_key=secret_key,
        body=body, content_type=content_type,
    )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=5.0)) as client:
            response = await client.put(url, content=body, headers=headers)
        if response.status_code not in (200, 201, 204):
            raise HTTPException(502, "tigris_upload_failed")
    except httpx.HTTPError:
        raise HTTPException(502, "tigris_unavailable")

    download_url = presign_url(
        "GET", endpoint=endpoint, bucket=bucket, key=key,
        access_key=access_key, secret_key=secret_key, expires=900,
    )
    return {"stored": True, "provider": "tigris", "key": key,
            "download_url": download_url, "download_url_expires_in": 900}


@app.get("/api/storage/download-url")
async def storage_download_url(request: Request, key: str = Query(min_length=1, max_length=512)):
    user = await account_for(request)
    prefix = user_storage_prefix(user)
    if not key.startswith(prefix) or ".." in key.split("/"):
        raise HTTPException(404, "object_not_found")
    endpoint, bucket, access_key, secret_key = tigris_config(request)
    if not all((bucket, access_key, secret_key)):
        raise HTTPException(503, "tigris_not_configured")
    try:
        url = presign_url(
            "GET", endpoint=endpoint, bucket=bucket, key=key,
            access_key=access_key, secret_key=secret_key, expires=900,
        )
    except ValueError:
        raise HTTPException(400, "invalid_object_key")
    return {"download_url": url, "expires_in": 900}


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
