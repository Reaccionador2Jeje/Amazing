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
