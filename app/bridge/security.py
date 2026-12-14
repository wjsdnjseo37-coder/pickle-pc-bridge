"""Auth, reply-link signing and a small in-memory rate limiter."""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

API_KEY = os.environ.get("BRIDGE_API_KEY", "").strip()
COOKIE_NAME = "bridge_reply"
RATE_LIMIT_MAX_FAILS = 20          # failed auth attempts per IP per window
RATE_LIMIT_WINDOW = 300.0          # seconds
REPLY_POST_MAX = 12                # reply submissions per IP per window
REPLY_POST_WINDOW = 60.0

_fails: dict[str, deque[float]] = defaultdict(deque)
_posts: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    # Render terminates TLS in front of the app; the first entry is the caller.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def _hit(bucket: dict[str, deque[float]], key: str, window: float, limit: int) -> bool:
    """Return True when the caller is within the limit, recording the hit."""
    now = time.monotonic()
    with _lock:
        q = bucket[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        if len(bucket) > 5000:  # keep the maps from growing without bound
            for k in list(bucket.keys())[:1000]:
                if not bucket[k]:
                    del bucket[k]
    return True


def _extract_key(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("x-bridge-key", "").strip()


def require_auth(request: Request) -> None:
    """FastAPI dependency: every /api/* call needs the shared key."""
    if not API_KEY:
        raise HTTPException(status_code=503, detail="server is missing BRIDGE_API_KEY")
    key = _extract_key(request)
    if key and hmac.compare_digest(key, API_KEY):
        return
    ip = _client_ip(request)
    if not _hit(_fails, ip, RATE_LIMIT_WINDOW, RATE_LIMIT_MAX_FAILS):
        raise HTTPException(status_code=429, detail="too many failed attempts")
    raise HTTPException(
        status_code=401,
        detail="missing or invalid API key",
        headers={"WWW-Authenticate": "Bearer"},
    )


def reply_post_allowed(request: Request) -> bool:
    return _hit(_posts, _client_ip(request), REPLY_POST_WINDOW, REPLY_POST_MAX)


# --------------------------------------------------------------------------- reply link cookie
# The link itself is the capability. The cookie binds a submission to the browser
# that opened the page, so another site cannot post a reply to a forwarded link.

def _cookie_value(token: str) -> str:
    return hmac.new(API_KEY.encode("utf-8"), ("reply:" + token).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def set_reply_cookie(response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        _cookie_value(token),
        max_age=24 * 3600,
        httponly=True,
        samesite="lax",
        secure=True,
        path="/r",
    )


def cookie_matches(request: Request, token: str) -> bool:
    sent = request.cookies.get(COOKIE_NAME, "")
    if not sent:
        return False
    return hmac.compare_digest(sent, _cookie_value(token))


def mask_token_in_path(path: str) -> str:
    """Keep tokens out of logs: /r/<token> -> /r/***"""
    parts = path.split("/")
    if len(parts) >= 3 and parts[1] == "r":
        parts[2] = "***"
    return "/".join(parts)
