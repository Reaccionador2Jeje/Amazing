# Amazing — by AtDev

Independent web search engine. Amazing maintains its own PostgreSQL full-text index; it does not send queries to Google, Bing, Yahoo, or another search provider.

## Components

- `app/main.py`: FastAPI search API and static web client.
- `crawler.py`: polite HTML crawler. It checks robots.txt, identifies itself as AmazingBot, follows HTTP(S) links, and applies a configurable delay and page limit.
- `schema.sql`: PostgreSQL full-text search index.
- `web/`: responsive search interface.

## Run locally

1. Create a PostgreSQL database and set `DATABASE_URL`.
2. Install dependencies: `pip install -r requirements.txt`.
3. Start the API: `uvicorn app.main:app --host 0.0.0.0 --port 8080`.
4. In another process, seed the index: `SEED_URLS="https://example.org,https://www.iana.org" MAX_PAGES=100 python crawler.py`.
5. Open `http://localhost:8080`.

The crawler defaults to a small page limit and delay. Increase limits only after reviewing hosting capacity, robots.txt, and the target sites' terms. Search results are limited to pages actually indexed by Amazing.

## Configuration

- `DATABASE_URL` — PostgreSQL connection string (required).
- `SEED_URLS` — comma-separated starting URLs.
- `MAX_PAGES` — crawl limit (default 100).
- `CRAWL_DELAY` — seconds between requests (default 2).
- `ACCOUNTS_ISSUER` — AtDev Accounts OIDC issuer.
- `ALLOWED_ORIGINS` — comma-separated browser origins.

## AtDev Accounts

The API has a userinfo validation helper for bearer access tokens. The browser now implements Authorization Code + PKCE (S256). Configure `OIDC_CLIENT_ID` and `OIDC_REDIRECT_URI` in the service environment. Register that exact redirect URI on a **public** AtDev Accounts OAuth client with scopes `openid profile email`, and add the deployed Amazing origin to AtDev Accounts `ALLOWED_ORIGINS` so the browser can reach the token endpoint. No client secret belongs in browser code. The API validates bearer tokens through `/oauth/userinfo`.

## Current milestone

Search UI, API, PostgreSQL schema, health check, and a robots-aware seed crawler are implemented. Production deployment, a durable scheduled crawl queue, deduplication/canonical policy, abuse controls, ranking improvements, and OAuth client registration, production deployment, a durable scheduled crawl queue, canonical/deduplication policy, abuse controls, and ranking improvements remain to be completed.
