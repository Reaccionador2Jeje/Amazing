import asyncio
import ipaddress
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

import httpx
from bs4 import BeautifulSoup

BOT = "AmazingBot/0.4"
MAX_DEPTH = 3
MAX_RESPONSE_BYTES = 2_000_000
MAX_SITEMAP_URLS = 150
MAX_LINKS_PER_PAGE = 50
MAX_PAGES_PER_HOST_PER_BATCH = 5


def _plain(value):
    return value.to_py() if hasattr(value, "to_py") else value


async def _rows(db, sql, *params):
    stmt = db.prepare(sql)
    if params:
        stmt = stmt.bind(*params)
    result = _plain(await stmt.all())
    return [_plain(row) for row in result.get("results", [])]


async def _run(db, sql, *params):
    stmt = db.prepare(sql)
    if params:
        stmt = stmt.bind(*params)
    return _plain(await stmt.run())


def _safe_url(value, allow_images=False):
    value = urldefrag(str(value).strip())[0]
    try:
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        if parsed.port not in (None, 80, 443):
            return None
        path = parsed.path.lower()
        blocked_extensions = (".iso", ".zip", ".gz", ".tar", ".xz", ".7z", ".rar", ".exe", ".msi", ".deb", ".rpm", ".dmg", ".apk", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".mp3", ".mp4", ".webm", ".mov", ".woff", ".woff2", ".ttf", ".otf", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".css", ".js", ".mjs", ".map")
        if path.endswith(blocked_extensions if not allow_images else tuple(x for x in blocked_extensions if x not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico"))):
            return None
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".test")):
            return None
        if host.split(".")[0] in {"account", "accounts", "auth", "login", "signin", "sso", "dashboard", "dash", "checkout", "cart", "payments", "billing"}:
            return None
        try:
            ip = ipaddress.ip_address(host)
            if not ip.is_global:
                return None
            # Avoid raw IP hosts; crawl named public web origins only.
            return None
        except ValueError:
            pass
        return value
    except (ValueError, TypeError):
        return None


async def _queue(db, url, depth, parent=None):
    safe = _safe_url(url)
    if safe:
        await _run(
            db,
            "INSERT OR IGNORE INTO crawl_queue(url,depth,discovered_from) VALUES(?,?,?)",
            safe, int(depth), parent,
        )


async def _robots(client, origin):
    response = await client.get(origin + "/robots.txt")
    if response.status_code in (401, 403):
        return None, []
    if response.status_code >= 500:
        raise httpx.HTTPStatusError("robots.txt temporarily unavailable", request=response.request, response=response)
    lines = response.text.splitlines() if response.status_code == 200 else []
    parser = RobotFileParser()
    parser.set_url(origin + "/robots.txt")
    parser.parse(lines)
    sitemaps = []
    for line in lines:
        if line.lower().startswith("sitemap:"):
            sitemap = _safe_url(line.split(":", 1)[1].strip())
            if sitemap:
                sitemaps.append(sitemap)
    return parser, sitemaps


async def _discover_sitemap(client, db, sitemap_url, depth):
    try:
        response = await client.get(sitemap_url)
        response.raise_for_status()
        if len(response.content) > MAX_RESPONSE_BYTES:
            return 0
        root = ET.fromstring(response.content)
        count = 0
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] == "loc" and node.text:
                await _queue(db, node.text, depth, sitemap_url)
                count += 1
                if count >= MAX_SITEMAP_URLS:
                    break
        return count
    except Exception as exc:
        print(f"AmazingBot sitemap skipped {sitemap_url}: {exc}")
        return 0


async def _retry(db, url, error):
    # Exponential backoff: 1, 2, 4, 8, 16, then 32 minutes.
    await _run(
        db,
        """UPDATE crawl_queue
           SET attempts=attempts+1,
               last_error=?,
               next_attempt_at=datetime('now', printf('+%d minutes', min(32, (1 << min(attempts,5))))),
               processed_at=CASE WHEN attempts+1>=5 THEN CURRENT_TIMESTAMP ELSE NULL END
           WHERE url=?""",
        str(error)[:1000], url,
    )


async def crawl_batch(db, seed_urls, max_pages=20):
    for seed in seed_urls:
        await _queue(db, seed, 0)
    # Track successful link-graph scans, including pages with zero outgoing links.
    # This backfills pages indexed by older Worker versions without endless rescans.
    await _run(db, """CREATE TABLE IF NOT EXISTS search_link_scans (
        source_url TEXT PRIMARY KEY,
        scanned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    await _run(db, """UPDATE crawl_queue
        SET processed_at=NULL,next_attempt_at=NULL,last_error=NULL
        WHERE processed_at IS NOT NULL AND attempts<5
          AND EXISTS (SELECT 1 FROM search_pages p WHERE p.url=crawl_queue.url)
          AND NOT EXISTS (SELECT 1 FROM search_link_scans s WHERE s.source_url=crawl_queue.url)
    """)
    # Refresh successfully crawled pages every 30 days.
    await _run(db, """UPDATE crawl_queue SET processed_at=NULL,next_attempt_at=NULL,last_error=NULL
        WHERE processed_at < datetime('now','-30 days') AND attempts<5""")
    limit = max(1, min(int(max_pages), 20))
    candidates = await _rows(
        db,
        """SELECT url,depth,attempts FROM crawl_queue
           WHERE processed_at IS NULL AND attempts<5
             AND (next_attempt_at IS NULL OR next_attempt_at<=CURRENT_TIMESTAMP)
           ORDER BY depth ASC,queued_at ASC LIMIT 1000""",
    )
    pending = []
    host_counts = {}
    for candidate in candidates:
        host = (urlparse(candidate["url"]).hostname or "").lower()
        if host_counts.get(host, 0) >= MAX_PAGES_PER_HOST_PER_BATCH:
            continue
        host_counts[host] = host_counts.get(host, 0) + 1
        pending.append(candidate)
        if len(pending) >= limit:
            break
    robots_cache = {}
    indexed = skipped = retried = discovered = 0
    sitemap_requests = 0

    async with httpx.AsyncClient(
        headers={"User-Agent": BOT, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.1"},
        timeout=httpx.Timeout(15.0, connect=8.0),
        follow_redirects=True,
        max_redirects=5,
    ) as client:
        for item in pending:
            url = _safe_url(item["url"])
            if not url or int(item["depth"]) > MAX_DEPTH:
                await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='blocked_url_or_depth' WHERE url=?", item["url"])
                skipped += 1
                continue

            parsed = urlparse(url)
            origin = f"{parsed.scheme}://{parsed.netloc}"
            try:
                if origin not in robots_cache:
                    robots_cache[origin] = await _robots(client, origin)
                    parser, sitemaps = robots_cache[origin]
                    for sitemap in sitemaps[:2]:
                        if sitemap_requests >= 5:
                            break
                        discovered += await _discover_sitemap(client, db, sitemap, int(item["depth"]) + 1)
                        sitemap_requests += 1
                parser, _ = robots_cache[origin]
                if parser is None or not parser.can_fetch(BOT, url):
                    await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='blocked_by_robots' WHERE url=?", item["url"])
                    skipped += 1
                    continue

                response = await client.get(url)
                if response.status_code in (408, 425, 429) or response.status_code >= 500:
                    response.raise_for_status()
                if 400 <= response.status_code < 500:
                    await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error=? WHERE url=?",
                               "http_" + str(response.status_code), item["url"])
                    skipped += 1
                    await asyncio.sleep(0.25)
                    continue
                response.raise_for_status()
                final_url = _safe_url(str(response.url))
                content_type = response.headers.get("content-type", "").lower()
                if not final_url:
                    await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='unsafe_redirect' WHERE url=?", item["url"])
                    skipped += 1
                    continue
                if len(response.content) > MAX_RESPONSE_BYTES:
                    await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='response_too_large' WHERE url=?", item["url"])
                    skipped += 1
                    continue
                if "xml" in content_type or urlparse(final_url).path.lower().endswith(".xml"):
                    try:
                        root = ET.fromstring(response.content)
                        root_type = root.tag.rsplit("}", 1)[-1].lower()
                        if root_type in {"urlset", "sitemapindex"}:
                            for node in root.iter():
                                if node.tag.rsplit("}", 1)[-1].lower() == "loc" and node.text:
                                    await _queue(db, node.text, int(item["depth"]) + 1, final_url)
                                    discovered += 1
                                    if discovered >= MAX_SITEMAP_URLS:
                                        break
                            await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error=NULL WHERE url=?", item["url"])
                            indexed += 1
                        else:
                            await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='unsupported_xml' WHERE url=?", item["url"])
                            skipped += 1
                    except Exception as exc:
                        await _retry(db, item["url"], exc)
                        retried += 1
                    await asyncio.sleep(0.25)
                    continue
                if len(response.content) > MAX_RESPONSE_BYTES:
                    await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='response_too_large' WHERE url=?", item["url"])
                    skipped += 1
                    continue
                if "text/html" not in content_type:
                    await _run(db, "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error='not_html' WHERE url=?", item["url"])
                    skipped += 1
                    continue

                soup = BeautifulSoup(response.text, "html.parser")
                for node in soup(["script", "style", "noscript", "svg", "template"]):
                    node.decompose()
                title = soup.title.get_text(" ", strip=True) if soup.title else final_url
                # Index image metadata without copying publisher-owned binary files into D1.
                await _run(db, "DELETE FROM search_images WHERE page_url=?", final_url)
                image_candidates = []
                for meta_image in soup.find_all("meta"):
                    key = (meta_image.get("property") or meta_image.get("name") or "").lower()
                    if key in {"og:image", "og:image:url", "twitter:image", "twitter:image:src"} and meta_image.get("content"):
                        image_candidates.append((meta_image.get("content"), title, ""))
                for image_node in soup.find_all("img")[:100]:
                    image_src = image_node.get("src") or image_node.get("data-src") or image_node.get("data-original")
                    if not image_src:
                        srcset = image_node.get("srcset") or image_node.get("data-srcset") or ""
                        image_src = srcset.split(",")[0].strip().split(" ")[0] if srcset else ""
                    if image_src:
                        image_candidates.append((image_src, image_node.get("title") or title, image_node.get("alt") or ""))
                seen_images = set()
                for image_value, image_title, image_alt in image_candidates:
                    image_url = _safe_url(urljoin(final_url, image_value), allow_images=True)
                    if not image_url or image_url in seen_images:
                        continue
                    seen_images.add(image_url)
                    await _run(
                        db,
                        """INSERT INTO search_images(image_url,page_url,title,alt_text,page_title)
                           VALUES(?,?,?,?,?)
                           ON CONFLICT(image_url,page_url) DO UPDATE SET
                           title=excluded.title,alt_text=excluded.alt_text,page_title=excluded.page_title,
                           fetched_at=CURRENT_TIMESTAMP""",
                        image_url, final_url, str(image_title)[:1000], str(image_alt)[:2000], title[:1000],
                    )
                meta = soup.find("meta", attrs={"name": "description"})
                description = meta.get("content", "") if meta else ""
                body = " ".join(soup.get_text(" ", strip=True).split())[:100000]
                canonical = soup.find("link", rel="canonical")
                canonical_url = _safe_url(urljoin(final_url, canonical.get("href"))) if canonical and canonical.get("href") else final_url
                await _run(
                    db,
                    """INSERT INTO search_pages(url,canonical_url,title,description,content,status_code)
                       VALUES(?,?,?,?,?,?)
                       ON CONFLICT(url) DO UPDATE SET canonical_url=excluded.canonical_url,
                       title=excluded.title,description=excluded.description,content=excluded.content,
                       status_code=excluded.status_code,fetched_at=CURRENT_TIMESTAMP""",
                    final_url, canonical_url or final_url, title[:1000], description[:3000], body, response.status_code,
                )
                await _run(
                    db,
                    "UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP,last_error=NULL,next_attempt_at=NULL,attempts=0 WHERE url=?",
                    item["url"],
                )
                indexed += 1

                if int(item["depth"]) < MAX_DEPTH:
                    for anchor in soup.find_all("a", href=True)[:MAX_LINKS_PER_PAGE]:
                        target = _safe_url(urljoin(final_url, anchor["href"]))
                        if target:
                            anchor_text = " ".join(anchor.get_text(" ", strip=True).split())[:500]
                            if target != final_url:
                                await _run(db, """INSERT INTO search_links(source_url,target_url,anchor_text)
                                    VALUES(?,?,?) ON CONFLICT(source_url,target_url) DO UPDATE SET
                                    anchor_text=excluded.anchor_text,discovered_at=CURRENT_TIMESTAMP""",
                                    final_url, target, anchor_text)
                            await _queue(db, target, int(item["depth"]) + 1, final_url)
                            discovered += 1
                await _run(db,
                    """INSERT INTO search_link_scans(source_url) VALUES(?)
                       ON CONFLICT(source_url) DO UPDATE SET scanned_at=CURRENT_TIMESTAMP""",
                    item["url"],
                )
            except Exception as exc:
                await _retry(db, item["url"], exc)
                retried += 1
                print(f"AmazingBot retry {url}: {exc}")

            await asyncio.sleep(0.25)

    totals = await _rows(
        db,
        """SELECT COUNT(*) AS queued,
                  SUM(CASE WHEN processed_at IS NULL AND attempts<5 THEN 1 ELSE 0 END) AS pending,
                  SUM(CASE WHEN attempts>0 THEN 1 ELSE 0 END) AS retried
           FROM crawl_queue""",
    )
    return {
        "indexed": indexed,
        "skipped": skipped,
        "retried_this_batch": retried,
        "discovered": discovered,
        "processed": len(pending),
        "queue": totals[0] if totals else {},
    }
