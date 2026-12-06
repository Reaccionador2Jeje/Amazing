import asyncio
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser
import httpx
from bs4 import BeautifulSoup

def _plain(value):
    return value.to_py() if hasattr(value, "to_py") else value

async def _rows(db, sql, *params):
    stmt = db.prepare(sql)
    if params: stmt = stmt.bind(*params)
    result = _plain(await stmt.all())
    return [_plain(row) for row in result.get("results", [])]

async def _run(db, sql, *params):
    stmt = db.prepare(sql)
    if params: stmt = stmt.bind(*params)
    return _plain(await stmt.run())

async def crawl_batch(db, seed_urls, max_pages=12):
    seeds = [u.strip() for u in seed_urls if u.strip()]
    allowed_hosts = {urlparse(u).hostname for u in seeds if urlparse(u).scheme in ("http", "https")}
    for seed in seeds:
        await _run(db, "INSERT OR IGNORE INTO crawl_queue(url,depth) VALUES(?,0)", seed)
    pending = await _rows(db, "SELECT url,depth FROM crawl_queue WHERE processed_at IS NULL ORDER BY queued_at LIMIT ?", max(1,min(int(max_pages),20)))
    robots, indexed, skipped = {}, 0, 0
    async with httpx.AsyncClient(headers={"User-Agent":"AmazingBot/0.2 (+https://github.com/Reaccionador2Jeje/Amazing)"}, timeout=15, follow_redirects=True) as client:
        for item in pending:
            url = urldefrag(item["url"])[0]
            parsed = urlparse(url)
            if parsed.scheme not in ("http","https") or parsed.hostname not in allowed_hosts or int(item["depth"]) > 2:
                await _run(db,"UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP WHERE url=?",item["url"]); skipped += 1; continue
            origin = f"{parsed.scheme}://{parsed.netloc}"
            if origin not in robots:
                try:
                    rr = await client.get(origin + "/robots.txt")
                    rp = RobotFileParser(); rp.set_url(origin + "/robots.txt")
                    rp.parse(rr.text.splitlines() if rr.status_code == 200 else [])
                    robots[origin] = rp
                except Exception:
                    robots[origin] = None
            if robots[origin] is None or not robots[origin].can_fetch("AmazingBot/0.2",url):
                await _run(db,"UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP WHERE url=?",item["url"]); skipped += 1; continue
            try:
                response = await client.get(url); response.raise_for_status()
                final_url = str(response.url)
                if urlparse(final_url).hostname not in allowed_hosts or "text/html" not in response.headers.get("content-type","").lower() or len(response.content)>2_000_000:
                    skipped += 1
                else:
                    soup=BeautifulSoup(response.text,"html.parser")
                    for node in soup(["script","style","noscript","svg"]): node.decompose()
                    title=soup.title.get_text(" ",strip=True) if soup.title else final_url
                    meta=soup.find("meta",attrs={"name":"description"})
                    description=meta.get("content","") if meta else ""
                    body=" ".join(soup.get_text(" ",strip=True).split())[:100000]
                    canonical=soup.find("link",rel="canonical")
                    canonical_url=urljoin(final_url,canonical.get("href")) if canonical and canonical.get("href") else final_url
                    await _run(db, """INSERT INTO search_pages(url,canonical_url,title,description,content,status_code)
                      VALUES(?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET canonical_url=excluded.canonical_url,
                      title=excluded.title,description=excluded.description,content=excluded.content,
                      status_code=excluded.status_code,fetched_at=CURRENT_TIMESTAMP""",
                      final_url,canonical_url,title[:1000],description[:3000],body,response.status_code)
                    indexed += 1
                    if int(item["depth"]) < 2:
                        for anchor in soup.find_all("a",href=True):
                            target=urldefrag(urljoin(final_url,anchor["href"]))[0]
                            parsed_target=urlparse(target)
                            if parsed_target.scheme in ("http","https") and parsed_target.hostname in allowed_hosts:
                                await _run(db,"INSERT OR IGNORE INTO crawl_queue(url,depth) VALUES(?,?)",target,int(item["depth"])+1)
            except Exception as exc:
                print(f"AmazingBot skipped {url}: {exc}"); skipped += 1
            finally:
                await _run(db,"UPDATE crawl_queue SET processed_at=CURRENT_TIMESTAMP WHERE url=?",item["url"])
            await asyncio.sleep(1)
    return {"indexed":indexed,"skipped":skipped,"processed":len(pending)}
