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
