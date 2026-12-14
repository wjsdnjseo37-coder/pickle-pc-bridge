"""pickle-pc-bridge — a tiny relay between 모리 (Pickle) and the AI tools on the
user's notebook (Claude Code / Codex).

Endpoints
---------
GET  /healthz                     liveness (no auth)
GET  /                            human landing page (no secrets)
POST /api/requests                create a request            (auth)
GET  /api/requests                list requests               (auth)
GET  /api/requests/{id}           request detail              (auth)
POST /api/requests/{id}/reply     register a reply            (auth)
POST /api/requests/{id}/link      issue a fresh reply link    (auth)
POST /api/requests/{id}/ack       close a request             (auth)
GET  /api/inbox                   requests still waiting      (auth)
GET  /api/stats                   counters                    (auth)
GET  /r/{token}                   one-time reply page         (public, expiring)
POST /r/{token}                   submit that reply           (public, expiring)
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.middleware.gzip import GZipMiddleware

from app.bridge import pages, security, store

VERSION = "1.0.0"
STARTED = time.time()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("bridge")


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_db()
    if not security.CONFIGURED:
        log.error("no bridge key configured (BRIDGE_API_KEY or BRIDGE_API_KEY_SHA256): "
                  "every /api call will be refused")
    if not store.DATA_DIR.startswith("/var/"):
        log.warning(
            "DATA_DIR=%s is not a persistent disk. On Render's free plan the "
            "queue is emptied when the service restarts or wakes from sleep.",
            store.DATA_DIR,
        )
    log.info("pickle-pc-bridge %s ready (data: %s)", VERSION, store.DB_PATH)
    yield


app = FastAPI(
    title="pickle-pc-bridge",
    version=VERSION,
    description="모리 ↔ 노트북 AI (Claude Code · Codex) 양방향 중계 서버",
    docs_url="/api/docs",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(GZipMiddleware, minimum_size=1024)

MAX_BODY_BYTES = 64 * 1024


@app.middleware("http")
async def limit_body(request: Request, call_next):
    """Refuse oversized bodies before they are read into memory (512MB free instance)."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"ok": False, "error": "body too large"}, status_code=413)
    return await call_next(request)



@app.middleware("http")
async def access_log(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    took_ms = (time.perf_counter() - started) * 1000
    # Path is logged with reply tokens masked.
    log.info("%s %s -> %s %.0fms", request.method,
             security.mask_token_in_path(request.url.path), response.status_code, took_ms)
    for key, value in pages.SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


def _json(payload: dict[str, Any], status_code: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status_code)


def _base_url(request: Request) -> str:
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


def _reply_url(base: str, token: str) -> str:
    return f"{base}/r/{token}"


# --------------------------------------------------------------------------- meta

@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    return "ok"


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return HTMLResponse(pages.landing(_base_url(request)))


# --------------------------------------------------------------------------- requests

@app.post("/api/requests", dependencies=[Depends(security.require_auth)])
async def create_request(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        return _json({"ok": False, "error": "body must be a JSON object"}, 400)
    try:
        record = store.create_request(
            title=payload.get("title", ""),
            body=payload.get("body", ""),
            kind=payload.get("kind", "task"),
            source=payload.get("source", "mori"),
            ttl_minutes=payload.get("reply_ttl_minutes", store.DEFAULT_TTL_MINUTES),
            meta=payload.get("meta") if isinstance(payload.get("meta"), dict) else None,
        )
    except ValueError as exc:
        return _json({"ok": False, "error": str(exc)}, 422)
    base = _base_url(request)
    out = {k: v for k, v in record.items() if k != "reply_token"}
    out.update({
        "ok": True,
        "reply_url": _reply_url(base, record["reply_token"]),
        "api_url": f"{base}/api/requests/{record['id']}",
    })
    return _json(out, 201)


@app.get("/api/requests", dependencies=[Depends(security.require_auth)])
def list_requests(status: str | None = None, limit: int = 50, since: str | None = None):
    items = store.list_requests(status=status, limit=limit, since=since)
    return {"ok": True, "count": len(items), "items": items}


@app.get("/api/inbox", dependencies=[Depends(security.require_auth)])
def get_inbox(limit: int = 20, since: str | None = None):
    data = store.inbox(limit=limit, since=since)
    data["ok"] = True
    return data


@app.get("/api/stats", dependencies=[Depends(security.require_auth)])
def get_stats():
    data = store.stats()
    data["ok"] = True
    data["version"] = VERSION
    data["uptime_seconds"] = int(time.time() - STARTED)
    return data


@app.get("/api/requests/{request_id}", dependencies=[Depends(security.require_auth)])
def get_request(request_id: str):
    record = store.get_request(request_id)
    if record is None:
        return _json({"ok": False, "error": "request not found"}, 404)
    return {"ok": True, "request": record}


@app.post("/api/requests/{request_id}/reply", dependencies=[Depends(security.require_auth)])
async def reply(request_id: str, request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        return _json({"ok": False, "error": "body must be a JSON object"}, 400)
    outcome, record = store.save_reply(
        request_id,
        payload.get("body", payload.get("reply", "")),
        by=payload.get("by", "notebook"),
        overwrite=bool(payload.get("overwrite", False)),
    )
    if outcome == "ok":
        return {"ok": True, "request": record}
    messages = {
        "not_found": ("request not found", 404),
        "closed": ("request already answered or closed", 409),
        "expired": ("request is no longer open", 409),
        "empty": ("reply body is required", 422),
        "bad_token": ("reply token does not match", 403),
    }
    message, code = messages.get(outcome, ("unexpected state", 400))
    return _json({"ok": False, "error": message, "outcome": outcome, "request": record}, code)


@app.post("/api/requests/{request_id}/link", dependencies=[Depends(security.require_auth)])
async def make_link(request_id: str, request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    result = store.issue_link(request_id, payload.get("reply_ttl_minutes",
                                                      store.DEFAULT_TTL_MINUTES))
    if result is None:
        return _json({"ok": False, "error": "request not found"}, 404)
    if not result.get("reissued"):
        return _json({"ok": False, "error": "request is not open", "status": result["status"]}, 409)
    result["ok"] = True
    result["reply_url"] = _reply_url(_base_url(request), result.pop("reply_token"))
    return result


@app.post("/api/requests/{request_id}/ack", dependencies=[Depends(security.require_auth)])
def ack(request_id: str):
    record = store.ack(request_id)
    if record is None:
        return _json({"ok": False, "error": "request not found"}, 404)
    return {"ok": True, "request": record}


# --------------------------------------------------------------------------- public reply page

def _no_store(html_text: str, status_code: int = 200) -> HTMLResponse:
    response = HTMLResponse(html_text, status_code=status_code)
    for key, value in pages.SECURITY_HEADERS.items():
        response.headers[key] = value
    return response


@app.get("/r/{token}", response_class=HTMLResponse)
def reply_page(token: str, request: Request):
    record = store.get_by_token(token)
    if record is None:
        return _no_store(pages.simple(
            "링크 없음", "링크를 찾을 수 없습니다",
            "주소가 만료되었거나 잘못 입력되었습니다. 모리에게 새 답장 링크를 요청해 주세요.",
            badge="만료",
        ), 404)
    html_text = pages.reply_page(record, token)
    response = _no_store(html_text)
    security.set_reply_cookie(response, token)
    return response


@app.post("/r/{token}", response_class=HTMLResponse)
async def submit_reply(token: str, request: Request):
    if not security.reply_post_allowed(request):
        return _no_store(pages.simple(
            "잠시 후", "잠시 후 다시 시도해 주세요",
            "짧은 시간에 너무 많이 제출되었습니다. 1분 뒤에 다시 눌러 주세요.", badge="대기",
        ), 429)
    record = store.get_by_token(token)
    if record is None:
        return _no_store(pages.simple(
            "링크 없음", "링크를 찾을 수 없습니다",
            "주소가 만료되었거나 잘못 입력되었습니다. 모리에게 새 답장 링크를 요청해 주세요.",
            badge="만료",
        ), 404)
    if not security.cookie_matches(request, token):
        return _no_store(pages.reply_page(
            record, token, cookie_ok=False,
        ), 403)

    form = await request.form()
    message = str(form.get("message", ""))
    outcome, updated = store.save_reply(
        record["id"], message, by="web", expected_token=token,
    )
    if outcome == "ok" and updated is not None:
        return _no_store(pages.reply_done(updated))
    if outcome == "empty":
        return _no_store(pages.reply_page(record, token, error="답장 내용을 적어 주세요."), 422)
    if outcome == "closed" and updated is not None:
        return _no_store(pages.reply_page(updated, token))
    if outcome == "expired":
        return _no_store(pages.simple(
            "링크 만료", "링크가 만료되었습니다",
            "모리에게 새 답장 링크를 요청해 주세요.", badge="만료",
        ), 409)
    return _no_store(pages.reply_page(record, token, error="답장을 저장하지 못했습니다. 다시 시도해 주세요."),
                     400)
