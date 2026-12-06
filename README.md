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
- **Object storage:** Tigris, a hosted S3-compatible object store, is the
  selected provider. Setup is documented in [docs/TIGRIS.md](docs/TIGRIS.md).
  RustFS remains optional for self-hosted testing; Amazing does not depend on
  an always-on home computer or Cloudflare R2.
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

## Tigris object storage

Tigris is the default hosted object-storage provider. Its currently published
free tier includes 5 GB of Standard storage, 10,000 Class A requests and
100,000 Class B requests per month, with no egress fees. Quotas and pricing can
change; check [official pricing](https://www.tigrisdata.com/pricing/).

See [docs/TIGRIS.md](docs/TIGRIS.md) for bucket creation, credentials, API
endpoints and upload limits. The storage API requires AtDev Accounts
authentication. Credentials are Worker secrets and are never exposed to the
frontend.

RustFS remains available as an optional self-hosted experiment under
`deploy/rustfs/`; it is not required for production and does not need to run
on the ThinkPad.

D1 continues to hold the search index and image metadata. Amazing does not
automatically copy third-party image binaries without permission or an
applicable licence. Tigris stores AtDev-owned uploads or images with permission
or a suitable licence.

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
- Tigris connection status: `/api/storage/status`
- Upload an authorized image (AtDev Accounts bearer token required): `POST /api/storage/upload`
- Create a temporary private download URL: `/api/storage/download-url?key=...`
- Worker health: `/healthz`
