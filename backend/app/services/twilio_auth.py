from __future__ import annotations

import base64
import hashlib
import hmac
from typing import Any
from urllib.parse import urlparse

from fastapi import Request

from ..config import get_settings


def _candidate_urls(request: Request) -> list[str]:
    urls = [str(request.url)]
    forwarded_proto = request.headers.get("x-forwarded-proto")
    forwarded_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if forwarded_host:
        proto = forwarded_proto or urlparse(str(request.url)).scheme
        urls.append(f"{proto}://{forwarded_host}{request.url.path}")
        if request.url.query:
            urls[-1] = f"{urls[-1]}?{request.url.query}"
    # Preserve order, drop duplicates.
    seen: set[str] = set()
    unique = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


def compute_signature(url: str, params: dict[str, Any], token: str) -> str:
    pieces = [url]
    for key in sorted(params):
        pieces.append(key)
        pieces.append("" if params[key] is None else str(params[key]))
    digest = hmac.new(token.encode("utf-8"), "".join(pieces).encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def validate_twilio_request(request: Request, params: dict[str, Any]) -> bool:
    settings = get_settings()
    signature = (request.headers.get("X-Twilio-Signature") or "").strip()
    if not settings.twilio_auth_token or not signature:
        return True
    expected_values = [
        compute_signature(url, params, settings.twilio_auth_token) for url in _candidate_urls(request)
    ]
    return any(hmac.compare_digest(signature, expected) for expected in expected_values)
