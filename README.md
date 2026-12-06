# Amazing — by AtDev

Amazing is AtDev's independent web search engine. It builds and searches its own index instead of forwarding user queries to Google, Bing, Yahoo, or another search provider.

## Cloudflare architecture

- **Runtime:** Python Workers + FastAPI (ASGI).
- **Database:** dedicated Cloudflare D1 database, with SQLite FTS5 ranking.
- **Frontend:** Workers Static Assets served by the same Worker.
- **Crawler:** scheduled Worker Cron Trigger; it respects robots.txt and only follows links on configured seed hosts.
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

The Worker uses D1 binding `DB` and static-assets binding `ASSETS`. The hourly crawl trigger is configured in the Worker manifest.

## Crawler settings

- `SEED_URLS`: comma-separated seed URLs. The crawler stays on those seed hostnames.
- `MAX_PAGES`: maximum pages per scheduled batch (12 by default; hard-capped at 20).
- The crawler checks robots.txt, uses the AmazingBot user agent, and limits HTML response size and crawl depth.

## AtDev Accounts

Set `OIDC_CLIENT_ID` to the public OAuth client registered in AtDev Accounts and retain the exact callback URI in `OIDC_REDIRECT_URI`. Register the callback URL:

`https://amazing.cristopheriguaran-7.workers.dev/`

Allow that exact origin in AtDev Accounts CORS. Scopes requested are `openid profile email`. Do not put a client secret in browser code.

Until OAuth client registration is completed, search itself remains available, but sign-in will display a configuration message.

## Current limitations

Amazing now has a Cloudflare Worker entrypoint, a dedicated D1 database, an FTS5 index schema, static asset routing, and an hourly crawler handler. The Worker still needs its first deployment and the public OAuth client registration. Search results will remain empty until the scheduled crawler indexes pages. Ranking, abuse controls, richer language handling, and a larger crawl pipeline remain future work.
