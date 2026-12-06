import os, time, hashlib
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser
import httpx
import psycopg
from bs4 import BeautifulSoup

DB=os.environ['DATABASE_URL']
SEEDS=[x.strip() for x in os.getenv('SEED_URLS','https://example.com').split(',') if x.strip()]
MAX_PAGES=int(os.getenv('MAX_PAGES','100'))
DELAY=float(os.getenv('CRAWL_DELAY','2'))
AGENT='AmazingBot/0.1 (+https://github.com/Reaccionador2Jeje/Amazing)'

def allowed(url, cache):
    p=urlparse(url); origin=f'{p.scheme}://{p.netloc}'
    if origin not in cache:
        rp=RobotFileParser(); rp.set_url(origin+'/robots.txt')
        try: rp.read()
        except Exception: return False
        cache[origin]=rp
    return cache[origin].can_fetch(AGENT,url)

def main():
    queue=deque((u,0) for u in SEEDS); seen=set(); robots={}; count=0
    with psycopg.connect(DB) as conn, httpx.Client(headers={'User-Agent':AGENT}, timeout=15, follow_redirects=True) as client:
        while queue and count<MAX_PAGES:
            url,depth=queue.popleft(); url=urldefrag(url)[0]
            if url in seen or depth>2: continue
            seen.add(url)
            if urlparse(url).scheme not in ('http','https') or not allowed(url,robots): continue
            try:
                res=client.get(url); res.raise_for_status()
                if 'text/html' not in res.headers.get('content-type','').lower(): continue
                soup=BeautifulSoup(res.text,'html.parser')
                for node in soup(['script','style','noscript','svg']): node.decompose()
                title=soup.title.get_text(' ',strip=True) if soup.title else url
                desc=soup.find('meta',attrs={'name':'description'})
                description=desc.get('content','') if desc else ''
                body=' '.join(soup.get_text(' ',strip=True).split())[:100000]
                canonical=soup.find('link',rel='canonical')
                canonical_url=urljoin(url,canonical.get('href')) if canonical and canonical.get('href') else url
                conn.execute("""INSERT INTO search_pages(url,canonical_url,title,description,content,status_code)
                    VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(url) DO UPDATE SET canonical_url=excluded.canonical_url,title=excluded.title,description=excluded.description,content=excluded.content,status_code=excluded.status_code,fetched_at=now()""",
                    (str(res.url),canonical_url,title[:1000],description[:3000],body,res.status_code))
                count+=1
                for a in soup.find_all('a',href=True):
                    target=urljoin(str(res.url),a['href']); parsed=urlparse(target)
                    if parsed.scheme in ('http','https') and target not in seen: queue.append((target,depth+1))
                print(f'[{count}/{MAX_PAGES}] {res.url}')
            except Exception as exc: print(f'SKIP {url}: {exc}')
            time.sleep(DELAY)
        conn.commit()
    print(f'Indexed {count} pages')

if __name__=='__main__': main()
