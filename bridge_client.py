#!/usr/bin/env python3
"""bridge_client.py — 노트북(Windows/Mac)에서 Claude Code · Codex가 바로 쓰는 클라이언트.

표준 라이브러리만 쓰므로 `pip install` 없이 실행됩니다. (Python 3.9+)

준비 (한 번만)
    export BRIDGE_URL="https://<서비스>.onrender.com"     # Windows: set BRIDGE_URL=...
    export BRIDGE_API_KEY="..."                           # 모리에게 받은 키

쓰는 법
    python bridge_client.py inbox                     # 답장 기다리는 요청 목록
    python bridge_client.py get req_ab12cd34          # 요청 하나 자세히
    python bridge_client.py create --title "제목" --body "내용"   # 노트북 → 모리 요청
    python bridge_client.py reply req_ab12cd34 --body "했습니다"
    python bridge_client.py link req_ab12cd34 --ttl 60           # 새 답장 링크
    python bridge_client.py ack req_ab12cd34                     # 요청 닫기
    python bridge_client.py wait --timeout 300 --interval 10     # 새 요청 올 때까지 대기
    python bridge_client.py stats

모든 명령은 JSON 한 덩어리를 표준출력으로 냅니다. 실패하면 종료코드 1.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_TIMEOUT = 20


def _cfg(args) -> tuple[str, str]:
    url = (getattr(args, "url", None) or os.environ.get("BRIDGE_URL", "")).strip().rstrip("/")
    key = (getattr(args, "key", None) or os.environ.get("BRIDGE_API_KEY", "")).strip()
    if not url:
        sys.exit("BRIDGE_URL 환경변수(또는 --url)에 중계 서버 주소를 넣어 주세요.")
    if not key:
        sys.exit("BRIDGE_API_KEY 환경변수(또는 --key)에 중계 서버 키를 넣어 주세요.")
    return url, key


def request(url: str, key: str, method: str, path: str, payload: dict | None = None,
            timeout: int = DEFAULT_TIMEOUT) -> tuple[int, dict]:
    data = None
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(body or "{}")
            except json.JSONDecodeError:
                return resp.status, {"raw": body}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body or "{}")
        except json.JSONDecodeError:
            return exc.code, {"raw": body}
    except urllib.error.URLError as exc:
        return 0, {"ok": False, "error": f"연결 실패: {exc.reason}"}


def out(code: int, data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))
    if code == 0 or code >= 400:
        sys.exit(1)


# --------------------------------------------------------------------------- commands

def cmd_inbox(args) -> None:
    url, key = _cfg(args)
    code, data = request(url, key, "GET", f"/api/inbox?limit={args.limit}")
    out(code, data)


def cmd_get(args) -> None:
    url, key = _cfg(args)
    code, data = request(url, key, "GET", f"/api/requests/{args.id}")
    out(code, data)


def cmd_create(args) -> None:
    url, key = _cfg(args)
    payload = {
        "title": args.title,
        "body": args.body or "",
        "kind": args.kind,
        "reply_ttl_minutes": args.ttl,
        "source": "notebook",
    }
    code, data = request(url, key, "POST", "/api/requests", payload)
    out(code, data)


def cmd_reply(args) -> None:
    url, key = _cfg(args)
    payload = {"body": args.body, "by": args.by, "overwrite": args.overwrite}
    code, data = request(url, key, "POST", f"/api/requests/{args.id}/reply", payload)
    out(code, data)


def cmd_link(args) -> None:
    url, key = _cfg(args)
    code, data = request(url, key, "POST", f"/api/requests/{args.id}/link",
                         {"reply_ttl_minutes": args.ttl})
    out(code, data)


def cmd_ack(args) -> None:
    url, key = _cfg(args)
    code, data = request(url, key, "POST", f"/api/requests/{args.id}/ack")
    out(code, data)


def cmd_stats(args) -> None:
    url, key = _cfg(args)
    code, data = request(url, key, "GET", "/api/stats")
    out(code, data)


def cmd_wait(args) -> None:
    """새 요청이 들어올 때까지 폴링. 하나라도 나오면 그 요청을 출력하고 끝냅니다."""
    url, key = _cfg(args)
    deadline = time.time() + args.timeout
    while True:
        code, data = request(url, key, "GET", "/api/inbox?limit=5")
        if code == 200 and data.get("items"):
            out(code, data)
            return
        if time.time() >= deadline:
            out(code, {"ok": True, "items": [], "note": f"{args.timeout}초 동안 새 요청 없음"})
            return
        time.sleep(args.interval)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="pickle-pc-bridge 클라이언트")
    parser.add_argument("--url", help="중계 서버 주소 (기본: BRIDGE_URL)")
    parser.add_argument("--key", help="API 키 (기본: BRIDGE_API_KEY)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("inbox", help="답장 기다리는 요청 목록")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_inbox)

    p = sub.add_parser("get", help="요청 하나 조회")
    p.add_argument("id")
    p.set_defaults(func=cmd_get)

    p = sub.add_parser("create", help="요청 만들기 (노트북 → 모리)")
    p.add_argument("--title", required=True)
    p.add_argument("--body", default="")
    p.add_argument("--kind", default="task", choices=["task", "confirm", "notice"])
    p.add_argument("--ttl", type=int, default=60, help="답장 링크 유효 시간(분, 15~1440)")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("reply", help="요청에 답장 등록")
    p.add_argument("id")
    p.add_argument("--body", required=True)
    p.add_argument("--by", default="notebook")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_reply)

    p = sub.add_parser("link", help="새 일회용 답장 링크 발급")
    p.add_argument("id")
    p.add_argument("--ttl", type=int, default=60)
    p.set_defaults(func=cmd_link)

    p = sub.add_parser("ack", help="요청 닫기")
    p.add_argument("id")
    p.set_defaults(func=cmd_ack)

    p = sub.add_parser("wait", help="새 요청이 올 때까지 기다리기")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--interval", type=int, default=10)
    p.set_defaults(func=cmd_wait)

    p = sub.add_parser("stats", help="서버 상태")
    p.set_defaults(func=cmd_stats)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
