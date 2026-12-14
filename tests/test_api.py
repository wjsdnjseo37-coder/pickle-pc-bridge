import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.bridge import security, store
from app.main import app

KEY = "test-key-0123456789abcdef"
AUTH = {"Authorization": f"Bearer {KEY}"}


@pytest.fixture(autouse=True)
def clean_state():
    store.init_db()
    with store.connect() as conn:
        conn.execute("DELETE FROM requests")
        conn.execute("DELETE FROM events")
    security._fails.clear()
    security._posts.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def make_request(client, **kwargs):
    payload = {"title": "테스트 요청", "body": "본문입니다"}
    payload.update(kwargs)
    return client.post("/api/requests", json=payload, headers=AUTH)


# --------------------------------------------------------------------------- basics

def test_healthz_without_auth(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.text == "ok"


def test_landing_page_exposes_no_secret(client):
    r = client.get("/")
    assert r.status_code == 200
    assert KEY not in r.text
    assert "pickle-pc-bridge" in r.text


def test_api_requires_key(client):
    assert client.get("/api/inbox").status_code == 401
    assert client.get("/api/inbox", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/inbox", headers={"X-Bridge-Key": KEY}).status_code == 200


def test_create_requires_auth(client):
    r = client.post("/api/requests", json={"title": "x"})
    assert r.status_code == 401


# --------------------------------------------------------------------------- queue

def test_create_list_detail(client):
    r = make_request(client, body="40자 남짓 본문", kind="confirm", reply_ttl_minutes=30)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["status"] == "open"
    assert data["id"].startswith("req_")
    assert "/r/" in data["reply_url"]
    assert "token_hash" not in data and "reply_token" not in data

    listing = client.get("/api/requests", headers=AUTH).json()
    assert listing["count"] == 1
    assert listing["items"][0]["id"] == data["id"]

    detail = client.get(f"/api/requests/{data['id']}", headers=AUTH).json()
    assert detail["request"]["kind"] == "confirm"
    assert detail["request"]["ttl_minutes"] == 30


def test_inbox_only_open(client):
    first = make_request(client, title="하나").json()
    make_request(client, title="둘")
    assert client.get("/api/inbox", headers=AUTH).json()["count"] == 2
    client.post(f"/api/requests/{first['id']}/reply", json={"body": "완료"}, headers=AUTH)
    inbox = client.get("/api/inbox", headers=AUTH).json()
    assert inbox["count"] == 1
    assert inbox["items"][0]["title"] == "둘"


def test_ttl_clamped(client):
    low = make_request(client, reply_ttl_minutes=1).json()
    high = make_request(client, reply_ttl_minutes=99999).json()
    assert low["ttl_minutes"] == 15
    assert high["ttl_minutes"] == 1440


def test_title_required_and_truncated(client):
    assert client.post("/api/requests", json={"title": "   "}, headers=AUTH).status_code == 422
    r = make_request(client, title="가" * 500)
    assert r.status_code == 201
    assert len(r.json()["title"]) == 200


def test_reply_and_conflict(client):
    rid = make_request(client).json()["id"]
    ok = client.post(f"/api/requests/{rid}/reply", json={"body": "했습니다"}, headers=AUTH)
    assert ok.status_code == 200
    assert ok.json()["request"]["status"] == "replied"
    assert ok.json()["request"]["reply_body"] == "했습니다"

    again = client.post(f"/api/requests/{rid}/reply", json={"body": "또"}, headers=AUTH)
    assert again.status_code == 409
    assert client.post("/api/requests/req_missing/reply", json={"body": "x"},
                       headers=AUTH).status_code == 404
    assert client.post(f"/api/requests/{rid}/reply", json={"body": "  "},
                       headers=AUTH).status_code == 422  # empty reply body


def test_ack(client):
    rid = make_request(client).json()["id"]
    r = client.post(f"/api/requests/{rid}/ack", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["request"]["status"] == "acked"
    assert client.get("/api/inbox", headers=AUTH).json()["count"] == 0


def test_link_reissue_replaces_old_link(client):
    created = make_request(client).json()
    old_url = created["reply_url"]
    old_token = old_url.split("/r/")[1]

    new = client.post(f"/api/requests/{created['id']}/link",
                      json={"reply_ttl_minutes": 120}, headers=AUTH).json()
    assert new["ok"] is True and new["reply_url"] != old_url
    assert client.get(f"/r/{old_token}").status_code == 404
    assert client.get(new["reply_url"].split("testserver")[1]).status_code == 200


def test_link_on_answered_request_is_refused(client):
    rid = make_request(client).json()["id"]
    client.post(f"/api/requests/{rid}/reply", json={"body": "끝"}, headers=AUTH)
    assert client.post(f"/api/requests/{rid}/link", json={}, headers=AUTH).status_code == 409


def test_stats(client):
    make_request(client)
    data = client.get("/api/stats", headers=AUTH).json()
    assert data["total"] == 1
    assert data["by_status"]["open"] == 1


# --------------------------------------------------------------------------- reply page

def test_reply_page_escapes_user_text(client):
    xss = '<script>alert(1)</script><img src=x onerror="alert(2)">'
    created = make_request(client, title=xss, body=xss).json()
    path = created["reply_url"].split("testserver")[1]
    page = client.get(path)
    assert page.status_code == 200
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    assert "<img src=x" not in page.text
    # no JavaScript on the page at all, and the CSP forbids it
    assert "<script" not in page.text.lower() or "&lt;script" in page.text.lower()
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert page.headers["x-frame-options"] == "DENY"
    assert "no-store" in page.headers["cache-control"]


def test_reply_page_rejects_post_without_cookie(client):
    created = make_request(client).json()
    path = created["reply_url"].split("testserver")[1]
    fresh = TestClient(app, base_url="https://testserver")  # no cookie from GET
    r = fresh.post(path, data={"message": "몰래 쓴 답장"})
    assert r.status_code == 403
    assert store.get_request(created["id"])["status"] == "open"


def test_reply_page_full_roundtrip_and_single_use(client):
    created = make_request(client, title="배포 확인 부탁").json()
    path = created["reply_url"].split("testserver")[1]
    assert client.get(path).status_code == 200

    sent = client.post(path, data={"message": "배포 완료했습니다."})
    assert sent.status_code == 200
    assert "답장을 보냈습니다" in sent.text

    stored = client.get(f"/api/requests/{created['id']}", headers=AUTH).json()["request"]
    assert stored["status"] == "replied"
    assert stored["reply_body"] == "배포 완료했습니다."
    assert stored["reply_by"] == "web"

    again = client.get(path)
    assert again.status_code == 200
    assert "이미 답장이 등록되었습니다" in again.text


def test_unknown_token_404(client):
    r = client.get("/r/not-a-real-token-000000")
    assert r.status_code == 404
    assert "찾을 수 없습니다" in r.text


def test_expired_link_shows_expired(client):
    created = make_request(client).json()
    past = store.iso(store.now() - timedelta(minutes=5))
    with store.connect() as conn:
        conn.execute("UPDATE requests SET expires_at = ? WHERE id = ?", (past, created["id"]))
    path = created["reply_url"].split("testserver")[1]
    page = client.get(path)
    assert page.status_code == 200
    assert "만료" in page.text
    assert client.get("/api/inbox", headers=AUTH).json()["count"] == 0


def test_sha256_key_mode(client, monkeypatch):
    import hashlib
    secret = "hash-mode-secret-key"
    digest = hashlib.sha256(secret.encode()).hexdigest()
    monkeypatch.setattr(security, "API_KEY", "")
    monkeypatch.setattr(security, "API_KEY_SHA256", digest)
    monkeypatch.setattr(security, "CONFIGURED", True)
    monkeypatch.setattr(security, "SIGNING_KEY", digest)
    assert client.get("/api/inbox",
                      headers={"Authorization": f"Bearer {secret}"}).status_code == 200
    assert client.get("/api/inbox",
                      headers={"Authorization": "Bearer nope"}).status_code == 401


def test_ip_uses_last_forwarded_entry():
    from starlette.requests import Request as SRequest
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"1.2.3.4, 9.9.9.9")],
             "client": ("127.0.0.1", 1234)}
    assert security._client_ip(SRequest(scope)) == "9.9.9.9"


def test_oversized_body_is_refused(client):
    big = "가" * 40000  # ~120KB in UTF-8
    r = client.post("/api/requests", json={"title": "big", "body": big}, headers=AUTH)
    assert r.status_code == 413


def test_old_rows_are_dropped(client):
    rid = make_request(client).json()["id"]
    old = store.iso(store.now() - timedelta(days=40))
    with store.connect() as conn:
        conn.execute("UPDATE requests SET created_at = ?, expires_at = ? WHERE id = ?",
                     (old, old, rid))
    assert client.get("/api/requests", headers=AUTH).json()["count"] == 0
    assert store.get_request(rid) is None


def test_reply_page_post_is_rate_limited(client):
    created = make_request(client).json()
    path = created["reply_url"].split("testserver")[1]
    client.get(path)
    codes = []
    for _ in range(14):
        codes.append(client.post(path, data={"message": "반복"}).status_code)
    assert 429 in codes
