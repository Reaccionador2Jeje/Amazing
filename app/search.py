"""Query normalization and result-merging helpers for Amazing Search."""

import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

STOP_WORDS = {
    "a", "al", "algo", "como", "con", "cual", "cuando", "de", "del", "desde",
    "donde", "el", "ella", "en", "es", "esta", "este", "la", "las", "lo",
    "los", "mas", "mi", "o", "para", "por", "que", "se", "sin", "su", "un",
    "una", "uno", "y", "the", "and", "for", "with", "from", "that", "this",
    "what", "where", "when", "how", "are", "was", "is", "of", "to", "in",
}

def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))

def normalize_terms(query: str) -> list[str]:
    """Return unique, accent-insensitive terms suitable for FTS5."""
    folded = _fold(query)
    tokens = re.findall(r"[a-z0-9_]+", folded, flags=re.UNICODE)
    return [token[:64] for token in tokens[:12] if len(token) > 1 and token not in STOP_WORDS]

def build_fts_query(terms: list[str], operator: str = "AND") -> str:
    """Quote every token so user input cannot become FTS5 syntax."""
    joiner = " OR " if operator.upper() == "OR" else " AND "
    return joiner.join(chr(34) + term.replace(chr(34), chr(34)*2) + chr(34) + "*" for term in terms)

def build_anchor_patterns(terms: list[str]) -> list[str]:
    """Build bound LIKE patterns from normalized terms for anchor relevance."""
    return ["%{}%".format(term.replace("%", "\\%").replace("_", "\\_")) for term in terms[:12] if term]

def _url_key(value: str) -> str:
    try:
        parts = urlsplit(value.strip())
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            return value.strip()
        host = parts.hostname.lower()
        port = parts.port
        netloc = host if port is None or (parts.scheme.lower(), port) in {("http", 80), ("https", 443)} else "{}:{}".format(host, port)
        path = parts.path or "/"
        if path != "/":
            path = path.rstrip("/")
        return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))
    except ValueError:
        return value.strip()

def merge_results(local: list[dict], external: list[dict]) -> list[dict]:
    """Prefer Amazing own index and append unique metasearch results."""
    merged = []
    seen = set()
    for item in [*local, *external]:
        url = str(item.get("url") or "").strip()
        key = _url_key(url)
        if not url or key in seen:
            continue
        seen.add(key)
        merged.append(item)
    return merged