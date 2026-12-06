# Amazing — by AtDev

Amazing is AtDev's independent web search engine. It builds and searches its own
index instead of forwarding user queries to Google, Bing, Yahoo, or another
search provider.

## Architecture

- **Runtime:** Python Workers + FastAPI (ASGI).
- **Search database:** Cloudflare D1 with SQLite FTS5.
- **Frontend:** Workers Static Assets served by the same Worker.
- **Crawler:** scheduled Worker Cron Trigger; it respects robots.txt, discovers
  pages and sitemaps, and extracts image metadata from HTML pages.
- **Image search:** image URLs, alt text, titles and source pages are indexed in
  D1. Results currently load images from their original publishers.
- **Object storage:** RustFS, self-hosted and S3-compatible, is the selected
  AtDev storage backend. Deployment files are in `deploy/rustfs/`; setup and
  Worker configuration are in [docs/RUSTFS.md](docs/RUSTFS.md). No Cloudflare R2
  account or bucket is required.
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
runs every five minutes through the Worker Cron Trigger.

## Crawler settings

- `SEED_URLS`: comma-separated starting URLs. The crawler discovers eligible
  public pages across hosts through links and sitemaps, subject to robots.txt
  and URL safety checks.
- `MAX_PAGES`: maximum pages per scheduled batch (12 by default; hard-capped
  at 20).
- HTML response size and crawl depth are bounded.

## RustFS object storage

RustFS is the chosen self-hosted object-storage service; it is not a free
hosted-storage provider. It needs a separate machine or hosting environment
with persistent disk, network access, backups and maintenance.

See [docs/RUSTFS.md](docs/RUSTFS.md) for Docker Compose deployment, secure
credentials, HTTPS endpoint setup, and Cloudflare Worker variables. The
`/api/storage/status` endpoint checks whether the configured RustFS health
endpoint is reachable without exposing credentials.

D1 continues to hold the search index and image metadata. Amazing does not
automatically copy third-party image binaries without permission or an
applicable licence. The RustFS integration is configured separately from the
metadata crawler.

## AtDev Accounts

Set `OIDC_CLIENT_ID` to the public OAuth client registered in AtDev Accounts
and retain the exact callback URI in `OIDC_REDIRECT_URI`. Register the callback:

`https://amazing.cristopheriguaran-7.workers.dev/`

Allow that exact origin in AtDev Accounts CORS. Scopes requested are
`openid profile email`. Do not put a client secret in browser code.

Until OAuth client registration is completed, search itself remains available,
but sign-in will display a configuration message.

## API

- Web results: `/api/search?q=...`
- Image results: `/api/images?q=...`
- Aggregate popular terms (minimum five searches): `/api/trending`
- Index counters: `/api/stats`
- RustFS connection status: `/api/storage/status`
- Worker health: `/healthz`
