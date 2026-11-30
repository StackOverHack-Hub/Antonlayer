"""Signed, short-lived requests for the local compute connector."""

import base64
import hashlib
import hmac
import json
import re
import time
from urllib.parse import unquote, urlsplit

PROTOCOL = "antonlayer-bridge-v1"
LIFETIME = 90
MAX_BODY = 1_048_576


def tunnel_origin(value):
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not re.fullmatch(r"[a-z0-9-]+\.trycloudflare\.com", parsed.netloc)
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Expected a Cloudflare Quick Tunnel HTTPS origin")
    return value


def allowed_path(path):
    decoded = unquote(path)
    return (
        (decoded.startswith(("/v1/", "/docs/")) or decoded in {"/docs", "/openapi.json", "/redoc"})
        and "\\" not in decoded
        and ".." not in decoded.split("/")
        and "?" not in decoded
        and "#" not in decoded
        and not any(ord(c) < 32 for c in decoded)
    )


def encode_request(value, key):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    token = base64.urlsafe_b64encode(data).decode().rstrip("=")
    signature = hmac.new(key.encode(), token.encode(), hashlib.sha256).hexdigest()
    return token, signature


def decode_request(token, signature, key):
    expected = hmac.new(key.encode(), token.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("Invalid connector signature")
    value = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    if (
        value.get("protocol") != PROTOCOL
        or not isinstance(value.get("issued_at"), int)
        or not 0 <= time.time() - value["issued_at"] < LIFETIME
        or not allowed_path(value.get("path", ""))
        or value.get("method") not in {"GET", "HEAD", "POST"}
        or not re.fullmatch(r"[a-f0-9]{32}", value.get("nonce", ""))
        or len(value.get("query", "")) > 4096
        or any(c in value.get("query", "") for c in "\r\n#")
    ):
        raise ValueError("Invalid or expired connector request")
    return value
