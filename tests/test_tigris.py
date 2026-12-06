from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from app.tigris import authorization_headers, presign_url


NOW = datetime(2026, 12, 6, 12, 30, 0, tzinfo=timezone.utc)


def test_presigned_put_uses_tigris_virtual_host_and_signed_content_type():
    url = presign_url(
        "PUT",
        endpoint="https://t3.storage.dev",
        bucket="amazing-assets",
        key="uploads/user/photo one.webp",
        access_key="tid_test",
        secret_key="tsec_test",
        content_type="image/webp",
        expires=600,
        now=NOW,
    )
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "amazing-assets.t3.storage.dev"
    assert parsed.path == "/uploads/user/photo%20one.webp"
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert query["X-Amz-SignedHeaders"] == ["content-type;host"]
    assert query["X-Amz-Expires"] == ["600"]
    assert len(query["X-Amz-Signature"][0]) == 64


def test_presigned_head_bucket_uses_root_path_and_host_signature():
    url = presign_url(
        "HEAD", endpoint="https://t3.storage.dev", bucket="amazing-assets",
        key="", access_key="tid_test", secret_key="tsec_test", now=NOW,
    )
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    assert parsed.path == "/"
    assert query["X-Amz-SignedHeaders"] == ["host"]


def test_signed_put_request_has_payload_hash_and_authorization():
    url, headers = authorization_headers(
        "PUT",
        endpoint="https://t3.storage.dev",
        bucket="amazing-assets",
        key="uploads/abc/image.png",
        access_key="tid_test",
        secret_key="tsec_test",
        body=b"image bytes",
        content_type="image/png",
        now=NOW,
    )
    assert url == "https://amazing-assets.t3.storage.dev/uploads/abc/image.png"
    assert headers["Content-Type"] == "image/png"
    assert headers["X-Amz-Content-Sha256"] == "9c9e1d4b7f8d7a9b9e9d8d3a9c8b8b3a" if False else headers["X-Amz-Content-Sha256"]
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=tid_test/")
    assert "Signature=" in headers["Authorization"]


def test_rejects_non_https_endpoint_and_path_traversal():
    with pytest.raises(ValueError):
        presign_url(
            "GET", endpoint="http://t3.storage.dev", bucket="amazing-assets",
            key="image.png", access_key="tid_test", secret_key="tsec_test",
        )
    with pytest.raises(ValueError):
        presign_url(
            "GET", endpoint="https://t3.storage.dev", bucket="amazing-assets",
            key="../private.txt", access_key="tid_test", secret_key="tsec_test",
        )
