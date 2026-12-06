# Amazing — by AtDev

Amazing is AtDev's independent web search engine. It builds and searches its own index instead of forwarding user queries to Google, Bing, Yahoo, or another search provider.

## Cloudflare architecture

- **Runtime:** Python Workers + FastAPI (ASGI).
- **Database:** dedicated Cloudflare D1 database, with SQLite FTS5 ranking.
- **Frontend:** Workers Static Assets served by the same Worker.
- **Crawler:** scheduled Worker Cron Trigger; it respects robots.txt, discovers pages and extracts image metadata from HTML pages.
- **Image search:** image URLs, alt text, titles and source pages are indexed in D1; image binaries remain hosted by their original publishers until an R2 bucket is enabled.
- **Search analytics:** aggregate term counters only; no account IDs, IP addresses or full search phrases are stored.
- **Identity:** AtDev Accounts OIDC using Authorization Code + PKCE in the browser.

The dedicated D1 database is `amazing-search-db`. Its schema is in `schema.sql`.

## Develop and deploy

Requires Python 3.13+, Node.js, and uv.

```bash
uv sync --group dev
uv run pywrangler dev
uv run pywrangler deploy
```

Cloudflare configuration is in `wrangler.jsonc`. The production Worker URL is expected to be:

`https://amazing.cristopheriguaran-7.workers.dev`

The Worker uses D1 binding `DB` and static-assets binding `ASSETS`. The crawler runs every five minutes through the Worker Cron Trigger.

## Crawler settings

- `SEED_URLS`: comma-separated starting URLs. The crawler discovers eligible public pages across hosts through links and sitemaps, subject to robots.txt and URL safety checks.
- `MAX_PAGES`: maximum pages per scheduled batch (12 by default; hard-capped at 20).
- The crawler checks robots.txt, uses the AmazingBot user agent, and limits HTML response size and crawl depth.

## AtDev Accounts

Set `OIDC_CLIENT_ID` to the public OAuth client registered in AtDev Accounts and retain the exact callback URI in `OIDC_REDIRECT_URI`. Register the callback URL:

`https://amazing.cristopheriguaran-7.workers.dev/`

Allow that exact origin in AtDev Accounts CORS. Scopes requested are `openid profile email`. Do not put a client secret in browser code.

Until OAuth client registration is completed, search itself remains available, but sign-in will display a configuration message.

## Index types

- Web results: `/api/search?q=...`
- Image results: `/api/images?q=...`
- Aggregate popular terms (minimum five searches): `/api/trending`
- Index counters: `/api/stats`

## Current limitations

Amazing now has a Cloudflare Worker entrypoint, a dedicated D1 database, an FTS5 index schema, static asset routing, and an hourly crawler handler. Image search currently indexes publisher-hosted image URLs and metadata; it does not copy image files into AtDev storage. Cloudflare R2 must be enabled before Amazing can retain its own image copies. Search analytics store aggregate individual terms only, with a minimum count threshold for public trends.
