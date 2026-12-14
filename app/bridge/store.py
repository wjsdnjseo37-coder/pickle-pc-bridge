"""SQLite storage for the pickle-pc-bridge relay.

Small on purpose: requests (mori -> notebook AI) and replies (notebook AI -> mori),
plus single-use reply links that a person can open on a phone.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

DATA_DIR = os.environ.get("DATA_DIR", "/tmp/pickle-pc-bridge")
DB_PATH = os.path.join(DATA_DIR, "bridge.db")

MAX_TITLE = 200
MAX_BODY = 8000
MAX_REPLY = 8000

# 오래된 기록은 지웁니다(0이면 보관). 무료 플랜에서는 어차피 재시작 때 비워집니다.
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "30") or 30)

MIN_TTL_MINUTES = 15
MAX_TTL_MINUTES = 1440
DEFAULT_TTL_MINUTES = 60

STATUS_OPEN = "open"
STATUS_REPLIED = "replied"
STATUS_ACKED = "acked"
STATUS_EXPIRED = "expired"

_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    body            TEXT NOT NULL DEFAULT '',
    kind            TEXT NOT NULL DEFAULT 'task',
    status          TEXT NOT NULL DEFAULT 'open',
    source          TEXT NOT NULL DEFAULT 'mori',
    ttl_minutes     INTEGER NOT NULL DEFAULT 60,
    token_hash      TEXT,
    created_at      TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    replied_at      TEXT,
    reply_body      TEXT,
    reply_by        TEXT,
    acked_at        TEXT,
    meta            TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_requests_status  ON requests(status);
CREATE INDEX IF NOT EXISTS idx_requests_created ON requests(created_at);
CREATE INDEX IF NOT EXISTS idx_requests_token   ON requests(token_hash);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id  TEXT,
    kind        TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
"""


# --------------------------------------------------------------------------- helpers

def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_id() -> str:
    return "req_" + secrets.token_hex(8)


def clamp_ttl(value: Any) -> int:
    try:
        ttl = int(value)
    except (TypeError, ValueError):
        return DEFAULT_TTL_MINUTES
    return max(MIN_TTL_MINUTES, min(MAX_TTL_MINUTES, ttl))


def connect() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db() -> None:
    with _LOCK, connect() as conn:
        conn.executescript(SCHEMA)


def _log(conn: sqlite3.Connection, request_id: str | None, kind: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO events (request_id, kind, detail, created_at) VALUES (?, ?, ?, ?)",
        (request_id, kind, detail[:500], iso(now())),
    )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data.pop("token_hash", None)
    try:
        data["meta"] = json.loads(data.get("meta") or "{}")
    except json.JSONDecodeError:
        data["meta"] = {}
    expires = parse_iso(data.get("expires_at"))
    data["expired"] = bool(expires and expires <= now())
    if data["status"] == STATUS_OPEN and data["expired"]:
        data["status"] = STATUS_EXPIRED
    return data


def _sweep(conn: sqlite3.Connection) -> None:
    """Mark open requests whose reply link has run out as expired, and drop old rows."""
    conn.execute(
        "UPDATE requests SET status = ? WHERE status = ? AND expires_at <= ?",
        (STATUS_EXPIRED, STATUS_OPEN, iso(now())),
    )
    if RETENTION_DAYS > 0:
        cutoff = iso(now() - timedelta(days=RETENTION_DAYS))
        conn.execute("DELETE FROM requests WHERE created_at < ?", (cutoff,))
        conn.execute("DELETE FROM events WHERE created_at < ?", (cutoff,))


# --------------------------------------------------------------------------- writes

def create_request(
    *,
    title: str,
    body: str = "",
    kind: str = "task",
    source: str = "mori",
    ttl_minutes: Any = DEFAULT_TTL_MINUTES,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    title = (title or "").strip()[:MAX_TITLE]
    if not title:
        raise ValueError("title is required")
    body = (body or "").strip()[:MAX_BODY]
    kind = kind if kind in {"task", "confirm", "notice"} else "task"
    ttl = clamp_ttl(ttl_minutes)
    request_id = new_id()
    token = secrets.token_urlsafe(32)
    created = now()
    record = {
        "id": request_id,
        "title": title,
        "body": body,
        "kind": kind,
        "status": STATUS_OPEN,
        "source": (source or "mori")[:40],
        "ttl_minutes": ttl,
        "created_at": iso(created),
        "expires_at": iso(created + timedelta(minutes=ttl)),
    }
    with _LOCK, connect() as conn:
        conn.execute(
            """INSERT INTO requests
               (id, title, body, kind, status, source, ttl_minutes, token_hash,
                created_at, expires_at, meta)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                record["id"], record["title"], record["body"], record["kind"],
                record["status"], record["source"], record["ttl_minutes"],
                token_hash(token), record["created_at"], record["expires_at"],
                json.dumps(meta or {}, ensure_ascii=False),
            ),
        )
        _log(conn, request_id, "created", f"source={record['source']} kind={kind}")
    record["reply_token"] = token  # returned once, never stored in the clear
    return record


def issue_link(request_id: str, ttl_minutes: Any = DEFAULT_TTL_MINUTES) -> dict[str, Any] | None:
    """Give an existing open request a fresh single-use reply link."""
    ttl = clamp_ttl(ttl_minutes)
    token = secrets.token_urlsafe(32)
    with _LOCK, connect() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if row is None:
            return None
        data = _row_to_dict(row)
        if data["status"] != STATUS_OPEN:
            return {"id": request_id, "status": data["status"], "reissued": False}
        conn.execute(
            "UPDATE requests SET token_hash = ?, ttl_minutes = ?, expires_at = ? WHERE id = ?",
            (token_hash(token), ttl, iso(now() + timedelta(minutes=ttl)), request_id),
        )
        _log(conn, request_id, "link_reissued", f"ttl={ttl}")
    return {"id": request_id, "status": STATUS_OPEN, "reissued": True,
            "reply_token": token, "ttl_minutes": ttl,
            "expires_at": iso(now() + timedelta(minutes=ttl))}


def save_reply(
    request_id: str,
    body: str,
    *,
    by: str = "notebook",
    expected_token: str | None = None,
    overwrite: bool = False,
) -> tuple[str, dict[str, Any] | None]:
    """Store a reply. Returns (outcome, request) where outcome is one of
    'ok', 'not_found', 'closed', 'expired', 'bad_token', 'empty'."""
    body = (body or "").strip()[:MAX_REPLY]
    if not body:
        return "empty", None
    with _LOCK, connect() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if row is None:
            return "not_found", None
        data = _row_to_dict(row)
        if expected_token is not None:
            stored = row["token_hash"] or ""
            if not secrets.compare_digest(stored, token_hash(expected_token)):
                return "bad_token", data
        if data["status"] == STATUS_REPLIED and not overwrite:
            return "closed", data
        if data["status"] in {STATUS_EXPIRED, STATUS_ACKED} and not overwrite:
            return "expired" if data["status"] == STATUS_EXPIRED else "closed", data
        conn.execute(
            "UPDATE requests SET status = ?, reply_body = ?, reply_by = ?, replied_at = ? WHERE id = ?",
            (STATUS_REPLIED, body, (by or "unknown")[:40], iso(now()), request_id),
        )
        _log(conn, request_id, "replied", f"by={by}")
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        return "ok", _row_to_dict(row)


def ack(request_id: str) -> dict[str, Any] | None:
    with _LOCK, connect() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE requests SET status = ?, acked_at = ? WHERE id = ?",
            (STATUS_ACKED, iso(now()), request_id),
        )
        _log(conn, request_id, "acked")
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        return _row_to_dict(row)


# --------------------------------------------------------------------------- reads

def get_request(request_id: str) -> dict[str, Any] | None:
    with _LOCK, connect() as conn:
        _sweep(conn)
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
    return _row_to_dict(row) if row else None


def get_by_token(token: str) -> dict[str, Any] | None:
    if not token or len(token) < 16:
        return None
    with _LOCK, connect() as conn:
        _sweep(conn)
        row = conn.execute(
            "SELECT * FROM requests WHERE token_hash = ?", (token_hash(token),)
        ).fetchone()
    return _row_to_dict(row) if row else None


def list_requests(
    *,
    status: str | None = None,
    limit: int = 50,
    since: str | None = None,
) -> list[dict[str, Any]]:
    limit = max(1, min(200, limit))
    query = "SELECT * FROM requests"
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if since:
        clauses.append("created_at >= ?")
        params.append(since)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with _LOCK, connect() as conn:
        _sweep(conn)
        rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(row) for row in rows]


def inbox(limit: int = 20, since: str | None = None) -> dict[str, Any]:
    """Requests still waiting for a reply, oldest first (what the notebook AI polls)."""
    limit = max(1, min(100, limit))
    with _LOCK, connect() as conn:
        _sweep(conn)
        query = "SELECT * FROM requests WHERE status = ?"
        params: list[Any] = [STATUS_OPEN]
        if since:
            query += " AND created_at >= ?"
            params.append(since)
        query += " ORDER BY created_at ASC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        counts = conn.execute(
            "SELECT status, COUNT(*) AS n FROM requests GROUP BY status"
        ).fetchall()
    items = [_row_to_dict(row) for row in rows]
    return {
        "items": items,
        "count": len(items),
        "counts": {row["status"]: row["n"] for row in counts},
        "server_time": iso(now()),
    }


def stats() -> dict[str, Any]:
    with _LOCK, connect() as conn:
        _sweep(conn)
        rows = conn.execute("SELECT status, COUNT(*) AS n FROM requests GROUP BY status").fetchall()
        total = conn.execute("SELECT COUNT(*) AS n FROM requests").fetchone()["n"]
    return {
        "total": total,
        "by_status": {row["status"]: row["n"] for row in rows},
        "storage": DB_PATH,
        "durable": DATA_DIR.startswith("/var/") or bool(os.environ.get("DATA_DIR_DURABLE")),
        "server_time": iso(now()),
    }
