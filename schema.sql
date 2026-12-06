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
