# SearXNG web search

Amazing uses a SearXNG instance as its live web-search and URL-discovery provider.
It does not require an API key or account.

## Configuration

Set `SEARXNG_URL` to the base URL of a SearXNG instance (without a trailing
`/search`). The current default is:

`https://search.utilibre.org`

The Worker requests:

`/search?q=...&format=json&pageno=...`

SearXNG's JSON response format must be enabled by the instance operator. Some
public instances disable JSON, rate-limit automated requests, or block traffic.
If the configured instance refuses the JSON request, Amazing safely falls back
to results from its own D1 index. Change `SEARXNG_URL` to another instance
that explicitly permits JSON API use if needed.

## How URLs flow through Amazing

1. A visitor searches Amazing.
2. Amazing merges local D1 matches with live SearXNG results.
3. Each valid external result URL is inserted into `crawl_queue`.
4. The existing scheduled Amazing crawler fetches eligible pages and indexes
   their titles, descriptions, text, and image metadata in D1.
5. Later searches can return those pages directly from Amazing's own index.

SearXNG is a discovery/search provider, not the database. D1 remains the
persistent URL queue and search index. The ThinkPad does not need to stay on.

## Privacy and reliability

The search query is sent to the configured SearXNG operator. Public instances
are independently operated and can change availability, API policy, or rate
limits without notice. Avoid sending sensitive personal information in search
queries. The provider timeout is bounded and provider failures do not break
Amazing's own indexed search.

SearXNG API reference: https://docs.searxng.org/dev/search_api.html
