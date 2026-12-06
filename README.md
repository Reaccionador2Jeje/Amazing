# Amazing — by AtDev

Amazing is AtDev's independent web search engine. It combines its own D1 index
with optional SearXNG metasearch results, then feeds discovered URLs into Amazing's crawler.

The Search Core normalizes Spanish and English queries, removes common stopwords,
tries strict all-term matching before a broader fallback, weights title matches
above descriptions and body text, and deduplicates local and external URLs.
Amazing Rank combines title matches, query-relevant anchor text, unique inbound
links, canonical-duplicate suppression, FTS relevance, and crawl freshness. These
are incremental ranking signals, not a claim of full PageRank or Google parity.
Amazing's own indexed pages always appear before metasearch additions.

## Architecture

- **Runtime:** Python Workers + FastAPI (ASGI).
- **Search provider:** SearXNG JSON API (no API key); local D1 results are merged with live metasearch results.
- **Search database:** Cloudflare D1 with SQLite FTS5 and an internal link graph; discovered external URLs enter the local crawl queue.
- **Frontend:** Workers Static Assets served by the same Worker.
- **Crawler:** scheduled Worker Cron Trigger; it respects robots.txt, discovers
  pages and sitemaps, and extracts image metadata from HTML pages.
- **Image search:** image URLs, alt text, titles and source pages are indexed in
  D1. Results currently load images from their original publishers.
- **Image hosting:** Cloudinary unsigned uploads for public AtDev images; no private API key or Worker secret is required. Setup is documented in [docs/CLOUDINARY.md](docs/CLOUDINARY.md).
- **Search analytics:** aggregate term counters only; no account IDs, IP
  addresses or full search phrases are stored.
- **Identity:** AtDev Accounts OIDC using Authorization Code + PKCE in the
  browser.

The dedicated D1 database is `amazing-search-db`. Its schema is in
`schema.sql`.

## Develop and deploy

Requires Python 3.13+, Node.js, and uv.

```bash
uv sync --group dev
uv run pywrangler dev
uv run pywrangler deploy
```

Cloudflare configuration is in `wrangler.jsonc`. The production Worker URL is:

`https://amazing.cristopheriguaran-7.workers.dev`

The Worker uses D1 binding `DB` and static-assets binding `ASSETS`. The crawler
runs every five minutes through the Worker Cron Trigger. SearXNG setup and URL
discovery are documented in [docs/SEARXNG.md](docs/SEARXNG.md).

## Crawler settings

- `SEED_URLS`: comma-separated starting URLs. The crawler discovers eligible
  public pages across hosts through links and sitemaps, subject to robots.txt
  and URL safety checks.
- `MAX_PAGES`: maximum pages per scheduled batch (12 by default; hard-capped
  at 20).
- HTML response size and crawl depth are bounded.
- Per-host batch limits prevent one domain from monopolizing a crawl cycle.
- Transient failures use exponential retry delays (1–32 minutes); permanent HTTP 4xx responses are not retried.
- Successfully indexed URLs become eligible for refresh after 30 days, and successful retries reset their failure counter.
- Link destinations and anchor text are recorded in `search_links` to inform Amazing Rank; this is an early link-authority signal, not full PageRank.

## Cloudinary image hosting

Cloudinary stores and delivers public AtDev images through its CDN. Amazing
uses an unsigned upload preset, so it needs only two public settings:
`CLOUDINARY_CLOUD_NAME` and `CLOUDINARY_UPLOAD_PRESET`. No private API key,
API secret, or Worker secret is required.

Unsigned presets are public. Restrict allowed formats and the upload folder,
disable overwriting, and upload only public images. The browser's 8 MiB limit
is a convenience check, not a server-enforced quota. See
[docs/CLOUDINARY.md](docs/CLOUDINARY.md).

D1 continues to hold the search index and image metadata. Amazing does not
automatically copy third-party image binaries without permission or an
applicable licence.

## AtDev Accounts

Set `OIDC_CLIENT_ID` to the public OAuth client registered in AtDev Accounts
and retain the exact callback URI in `OIDC_REDIRECT_URI`. Register the callback:

`https://amazing.cristopheriguaran-7.workers.dev/`

Allow that exact origin in AtDev Accounts CORS. Scopes requested are
`openid profile email`. Do not put a client secret in browser code.

Until OAuth client registration is completed, search itself remains available,
but sign-in will display a configuration message.

## API

- Web results: `/api/search?q=...` (SearXNG + local D1 index)
- SearXNG instance: `SEARXNG_URL` in `wrangler.jsonc` (public base URL; no secret required)
- Image results: `/api/images?q=...`
- Aggregate popular terms (minimum five searches): `/api/trending`
- Index counters: `/api/stats`
- Cloudinary configuration status: `/api/storage/status`
- Worker health: `/healthz`
