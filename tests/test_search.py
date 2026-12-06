import sqlite3
from pathlib import Path


def test_single_character_prefix_search_matches_indexed_pages():
    db = sqlite3.connect(":memory:")
    schema = Path(__file__).resolve().parents[1] / "schema.sql"
    db.executescript(schema.read_text(encoding="utf-8"))
    db.execute(
        "INSERT INTO search_pages(url,title,description,content) VALUES(?,?,?,?)",
        ("https://example.org/", "Amazing Search", "AtDev web search", "Independent search index"),
    )
    matches = db.execute(
        """SELECT p.url FROM search_pages_fts
           JOIN search_pages p ON p.id=search_pages_fts.rowid
           WHERE search_pages_fts MATCH ?""",
        ('"a"*',),
    ).fetchall()
    assert matches == [("https://example.org/",)]


def test_image_metadata_fts_and_aggregate_search_terms():
    db = sqlite3.connect(":memory:")
    schema = Path(__file__).resolve().parents[1] / "schema.sql"
    db.executescript(schema.read_text(encoding="utf-8"))
    db.execute(
        """INSERT INTO search_images(image_url,page_url,title,alt_text,page_title)
           VALUES(?,?,?,?,?)""",
        ("https://cdn.example.org/cat.jpg", "https://example.org/cats", "Cat photo", "orange cat sleeping", "Cats"),
    )
    match = db.execute(
        """SELECT i.image_url FROM search_images_fts
           JOIN search_images i ON i.id=search_images_fts.rowid
           WHERE search_images_fts MATCH ?""",
        ('"orange"*',),
    ).fetchall()
    assert match == [("https://cdn.example.org/cat.jpg",)]
    db.execute("INSERT INTO search_terms(term,search_count) VALUES('cats',5)")
    assert db.execute("SELECT term FROM search_terms WHERE search_count>=5").fetchone() == ("cats",)


def test_search_query_normalizes_unicode_and_removes_common_stopwords():
    from app.search import normalize_terms
    assert normalize_terms("¿Cómo BUSCAR páginas en Chile?") == ["buscar", "paginas", "chile"]

def test_search_query_builds_safe_and_or_fts_expressions():
    from app.search import build_fts_query
    assert build_fts_query(["c", "debian"], "AND") == '"c"* AND "debian"*'
    assert build_fts_query(["c", "debian"], "OR") == '"c"* OR "debian"*'

def test_result_merge_keeps_local_first_and_deduplicates_urls():
    from app.search import merge_results
    local = [{"url": "https://example.org/a", "title": "Local"}]
    external = [{"url": "https://example.org/a/", "title": "Duplicate"},
                {"url": "https://other.org/", "title": "External"}]
    merged = merge_results(local, external)
    assert [item["title"] for item in merged] == ["Local", "External"]

def test_link_graph_schema_tracks_inbound_authority():
    db = sqlite3.connect(":memory:")
    schema = Path(__file__).resolve().parents[1] / "schema.sql"
    db.executescript(schema.read_text(encoding="utf-8"))
    db.execute("INSERT INTO search_pages(url,title) VALUES(?,?)", ("https://example.org/", "Example"))
    db.execute("INSERT INTO search_links(source_url,target_url,anchor_text) VALUES(?,?,?)",
               ("https://source.org/", "https://example.org/", "Example site"))
    inbound = db.execute("SELECT count(*) FROM search_links WHERE target_url=?",
                         ("https://example.org/",)).fetchone()[0]
    assert inbound == 1


def test_anchor_patterns_are_safe_and_normalized():
    from app.search import build_anchor_patterns
    assert build_anchor_patterns(["debian", "buscar%_"]) == ["%debian%", "%buscar\\%\\_%"]

def test_rank_signals_prioritize_relevant_anchors_and_fresh_pages():
    db = sqlite3.connect(":memory:")
    schema = Path(__file__).resolve().parents[1] / "schema.sql"
    db.executescript(schema.read_text(encoding="utf-8"))
    db.execute("INSERT INTO search_pages(url,canonical_url,title,content,fetched_at) VALUES(?,?,?,?,?)",
               ("https://a.example/", "https://a.example/", "Docs", "debian install", "2026-12-05 00:00:00"))
    db.execute("INSERT INTO search_pages(url,canonical_url,title,content,fetched_at) VALUES(?,?,?,?,?)",
               ("https://b.example/", "https://b.example/", "Docs", "debian install", "2025-01-01 00:00:00"))
    db.execute("INSERT INTO search_links(source_url,target_url,anchor_text) VALUES(?,?,?)",
               ("https://source.example/", "https://b.example/", "debian install guide"))
    ranked = db.execute("""SELECT p.url,
        (SELECT COUNT(DISTINCT l.source_url) FROM search_links l
          WHERE l.target_url=p.url AND lower(l.anchor_text) LIKE ?) AS anchor_relevance,
        CAST(julianday('now')-julianday(p.fetched_at) AS INTEGER) AS freshness_days
        FROM search_pages p ORDER BY anchor_relevance DESC,freshness_days ASC""",
        ("%debian%",)).fetchall()
    assert ranked[0][0] == "https://b.example/"
    assert ranked[0][1] == 1

    
def test_canonical_url_is_preferred_over_duplicate_variant():
    db = sqlite3.connect(":memory:")
    schema = Path(__file__).resolve().parents[1] / "schema.sql"
    db.executescript(schema.read_text(encoding="utf-8"))
    db.execute("INSERT INTO search_pages(url,canonical_url,title,content) VALUES(?,?,?,?)",
               ("https://example.org/copy", "https://example.org/original", "Docs", "debian"))
    db.execute("INSERT INTO search_pages(url,canonical_url,title,content) VALUES(?,?,?,?)",
               ("https://example.org/original", "https://example.org/original", "Docs", "debian"))
    preferred = db.execute("""SELECT url,
        CASE WHEN canonical_url IS NULL OR canonical_url=url THEN 0 ELSE 1 END AS canonical_preferred
        FROM search_pages ORDER BY canonical_preferred ASC""").fetchall()
    assert preferred[0][0] == "https://example.org/original"
