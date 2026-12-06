"""Small AWS Signature V4 helper for Tigris' S3-compatible API.

Uses only Python's standard library so it works in the Python Workers runtime.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import re
from urllib.parse import quote, urlsplit


_BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret_key: str, date_stamp: str) -> bytes:
    date_key = _hmac(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    region_key = _hmac(date_key, "auto")
    service_key = _hmac(region_key, "s3")
    return _hmac(service_key, "aws4_request")


def _endpoint_host(endpoint: str, bucket: str) -> str:
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Tigris endpoint must be an HTTPS URL without credentials")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("Tigris endpoint must not include a path, query, or fragment")
    if not _BUCKET_RE.fullmatch(bucket):
        raise ValueError("Invalid S3 bucket name")
    return f"{bucket}.{parsed.netloc}"


def _object_path(key: str) -> str:
    if not key:
        return "/"
    if key.startswith("/") or any(part in ("", ".", "..") for part in key.split("/")):
        raise ValueError("Invalid object key")
    return "/" + quote(key, safe="/-_.~")


def presign_url(
    method: str,
    *,
    endpoint: str,
    bucket: str,
    key: str,
    access_key: str,
    secret_key: str,
    expires: int = 600,
    content_type: str | None = None,
    now: datetime | None = None,
) -> str:
    """Create a short-lived S3 presigned URL (GET, HEAD, or PUT)."""
    method = method.upper()
    if method not in {"GET", "HEAD", "PUT"}:
        raise ValueError("Unsupported S3 method")
    if not access_key or not secret_key:
        raise ValueError("Missing Tigris credentials")
    if not 1 <= expires <= 604800:
        raise ValueError("Presigned URL expiry must be between 1 and 604800 seconds")

    host = _endpoint_host(endpoint, bucket)
    canonical_uri = _object_path(key)
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    amz_date = moment.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = moment.strftime("%Y%m%d")
    scope = f"{date_stamp}/auto/s3/aws4_request"

    params = [
        ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
        ("X-Amz-Credential", f"{access_key}/{scope}"),
        ("X-Amz-Date", amz_date),
        ("X-Amz-Expires", str(expires)),
        ("X-Amz-SignedHeaders", "content-type;host" if content_type else "host"),
    ]
    canonical_query = "&".join(
        f"{quote(name, safe='-_.~')}={quote(value, safe='-_.~')}"
        for name, value in sorted(params)
    )
    if content_type:
        canonical_headers = f"content-type:{content_type.strip()}\nhost:{host}\n"
        signed_headers = "content-type;host"
    else:
        canonical_headers = f"host:{host}\n"
        signed_headers = "host"

    canonical_request = "\n".join(
        [method, canonical_uri, canonical_query, canonical_headers, signed_headers, "UNSIGNED-PAYLOAD"]
    )
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    signature = hmac.new(
        _signing_key(secret_key, date_stamp),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"https://{host}{canonical_uri}?{canonical_query}&X-Amz-Signature={signature}"


def authorization_headers(
    method: str,
    *,
    endpoint: str,
    bucket: str,
    key: str,
    access_key: str,
    secret_key: str,
    body: bytes,
    content_type: str,
    now: datetime | None = None,
) -> tuple[str, dict[str, str]]:
    """Return the object URL and SigV4 headers for a signed S3 request."""
    method = method.upper()
    if method not in {"PUT", "GET", "HEAD", "DELETE"}:
        raise ValueError("Unsupported S3 method")
    host = _endpoint_host(endpoint, bucket)
    canonical_uri = _object_path(key)
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    amz_date = moment.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = moment.strftime("%Y%m%d")
    scope = f"{date_stamp}/auto/s3/aws4_request"
    payload_hash = hashlib.sha256(body).hexdigest()
    canonical_headers = (
        f"content-type:{content_type.strip()}\n"
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = "content-type;host;x-amz-content-sha256;x-amz-date"
    canonical_request = "\n".join(
        [method, canonical_uri, "", canonical_headers, signed_headers, payload_hash]
    )
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    signature = hmac.new(
        _signing_key(secret_key, date_stamp),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    authorization = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    url = f"https://{host}{canonical_uri}"
    headers = {
        "Authorization": authorization,
        "Content-Type": content_type,
        "Host": host,
        "X-Amz-Content-Sha256": payload_hash,
        "X-Amz-Date": amz_date,
    }
    return url, headers
