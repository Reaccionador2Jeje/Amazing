CREATE TABLE IF NOT EXISTS search_pages (
 id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE, canonical_url TEXT,
 title TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '', content TEXT NOT NULL DEFAULT '',
 language TEXT NOT NULL DEFAULT 'unknown', status_code INTEGER NOT NULL DEFAULT 200,
 fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS search_pages_fetched_idx ON search_pages(fetched_at DESC);
CREATE VIRTUAL TABLE IF NOT EXISTS search_pages_fts USING fts5(title,description,content,content='search_pages',content_rowid='id');
CREATE TRIGGER IF NOT EXISTS search_pages_ai AFTER INSERT ON search_pages BEGIN
 INSERT INTO search_pages_fts(rowid,title,description,content) VALUES(new.id,new.title,new.description,new.content);
END;
CREATE TRIGGER IF NOT EXISTS search_pages_ad AFTER DELETE ON search_pages BEGIN
 INSERT INTO search_pages_fts(search_pages_fts,rowid,title,description,content) VALUES('delete',old.id,old.title,old.description,old.content);
END;
CREATE TRIGGER IF NOT EXISTS search_pages_au AFTER UPDATE ON search_pages BEGIN
 INSERT INTO search_pages_fts(search_pages_fts,rowid,title,description,content) VALUES('delete',old.id,old.title,old.description,old.content);
 INSERT INTO search_pages_fts(rowid,title,description,content) VALUES(new.id,new.title,new.description,new.content);
END;
CREATE TABLE IF NOT EXISTS crawl_queue (
 url TEXT PRIMARY KEY, depth INTEGER NOT NULL DEFAULT 0,
 queued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, processed_at TEXT,
 attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TEXT, last_error TEXT, discovered_from TEXT
);
CREATE INDEX IF NOT EXISTS crawl_queue_pending_idx ON crawl_queue(processed_at,next_attempt_at,queued_at);


-- Image metadata is indexed in D1; original image files remain at their publishers.
CREATE TABLE IF NOT EXISTS search_images (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 image_url TEXT NOT NULL,
 page_url TEXT NOT NULL,
 title TEXT NOT NULL DEFAULT '',
 alt_text TEXT NOT NULL DEFAULT '',
 page_title TEXT NOT NULL DEFAULT '',
 width INTEGER,
 height INTEGER,
 fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(image_url,page_url)
);
CREATE INDEX IF NOT EXISTS search_images_page_idx ON search_images(page_url);
CREATE VIRTUAL TABLE IF NOT EXISTS search_images_fts USING fts5(title,alt_text,page_title,content='search_images',content_rowid='id');
CREATE TRIGGER IF NOT EXISTS search_images_ai AFTER INSERT ON search_images BEGIN
 INSERT INTO search_images_fts(rowid,title,alt_text,page_title) VALUES(new.id,new.title,new.alt_text,new.page_title);
END;
CREATE TRIGGER IF NOT EXISTS search_images_ad AFTER DELETE ON search_images BEGIN
 INSERT INTO search_images_fts(search_images_fts,rowid,title,alt_text,page_title) VALUES('delete',old.id,old.title,old.alt_text,old.page_title);
END;
CREATE TRIGGER IF NOT EXISTS search_images_au AFTER UPDATE ON search_images BEGIN
 INSERT INTO search_images_fts(search_images_fts,rowid,title,alt_text,page_title) VALUES('delete',old.id,old.title,old.alt_text,old.page_title);
 INSERT INTO search_images_fts(rowid,title,alt_text,page_title) VALUES(new.id,new.title,new.alt_text,new.page_title);
END;

-- Aggregate search terms only; no account IDs, IP addresses, or full query strings.
CREATE TABLE IF NOT EXISTS search_terms (
 term TEXT PRIMARY KEY,
 search_count INTEGER NOT NULL DEFAULT 0,
 last_searched TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS search_terms_popular_idx ON search_terms(search_count DESC,last_searched DESC);


CREATE TABLE IF NOT EXISTS search_metrics (
 id INTEGER PRIMARY KEY CHECK(id=1),
 total_searches INTEGER NOT NULL DEFAULT 0,
 last_searched TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT OR IGNORE INTO search_metrics(id,total_searches) VALUES(1,0);


-- Internal link graph used by Amazing Rank for page authority.
CREATE TABLE IF NOT EXISTS search_links (
 source_url TEXT NOT NULL,
 target_url TEXT NOT NULL,
 anchor_text TEXT NOT NULL DEFAULT '',
 discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(source_url,target_url)
);
CREATE INDEX IF NOT EXISTS search_links_target_idx ON search_links(target_url);
CREATE INDEX IF NOT EXISTS search_links_source_idx ON search_links(source_url);


-- Records successful outgoing-link scans, including pages with no links.
CREATE TABLE IF NOT EXISTS search_link_scans (
 source_url TEXT PRIMARY KEY,
 scanned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
