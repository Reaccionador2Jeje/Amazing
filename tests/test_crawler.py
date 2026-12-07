import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from crawler import _safe_url


def test_accepts_public_http_urls_and_removes_fragments():
    assert _safe_url("https://example.org/path#section") == "https://example.org/path"
    assert _safe_url("http://example.org/") == "http://example.org/"


def test_rejects_non_web_schemes_and_credentials():
    assert _safe_url("file:///etc/passwd") is None
    assert _safe_url("https://user:pass@example.org/") is None


def test_rejects_local_and_private_targets():
    assert _safe_url("http://localhost/") is None
    assert _safe_url("http://router.local/") is None
    assert _safe_url("http://127.0.0.1/") is None
    assert _safe_url("http://192.168.1.1/") is None
    assert _safe_url("https://example.org/releases/system.iso") is None
    assert _safe_url("https://example.org/assets/logo.png") is None


def test_rejects_unusual_ports_and_invalid_urls():
    assert _safe_url("https://example.org:8443/") is None
    assert _safe_url("not a URL") is None


def test_image_urls_allow_image_extensions_but_reject_private_hosts():
    assert _safe_url("https://cdn.example.org/photo.jpg", allow_images=True) == "https://cdn.example.org/photo.jpg"
    assert _safe_url("http://127.0.0.1/private.jpg", allow_images=True) is None
    assert _safe_url("https://cdn.example.org/archive.zip", allow_images=True) is None


def test_crawler_batch_limits_keep_fairness_and_use_full_batch():
    from crawler import MAX_PAGES_PER_HOST_PER_BATCH
    assert MAX_PAGES_PER_HOST_PER_BATCH == 5
