CREATE TABLE IF NOT EXISTS search_pages (
 id BIGSERIAL PRIMARY KEY,
 url TEXT NOT NULL UNIQUE,
 canonical_url TEXT,
 title TEXT NOT NULL DEFAULT '',
 description TEXT NOT NULL DEFAULT '',
 content TEXT NOT NULL DEFAULT '',
 language TEXT NOT NULL DEFAULT 'unknown',
 status_code INTEGER NOT NULL DEFAULT 200,
 fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(description,'') || ' ' || coalesce(content,''))) STORED
);
CREATE INDEX IF NOT EXISTS search_pages_vector_idx ON search_pages USING GIN(search_vector);
CREATE INDEX IF NOT EXISTS search_pages_fetched_idx ON search_pages(fetched_at DESC);
CREATE TABLE IF NOT EXISTS crawl_queue (
 url TEXT PRIMARY KEY,
 depth INTEGER NOT NULL DEFAULT 0,
 queued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 processed_at TIMESTAMPTZ
);
