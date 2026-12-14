#!/usr/bin/env python3
"""mcp_bridge.py — pickle-pc-bridge 를 MCP 도구로 노출하는 stdio 서버.

Claude Code 는 프로젝트 폴더의 `.mcp.json` 에, Codex 는 `~/.codex/config.toml` 에
아래처럼 등록하면 대화 중에 바로 `bridge_inbox`, `bridge_reply` 도구를 씁니다.

    {
      "mcpServers": {
        "pickle-bridge": {
          "command": "python3",
          "args": ["/경로/pickle-pc-bridge/mcp_bridge.py"],
          "env": { "BRIDGE_URL": "https://....onrender.com", "BRIDGE_API_KEY": "..." }
        }
      }
    }

표준 라이브러리만 사용합니다. 프로토콜: MCP stdio (줄 단위 JSON-RPC 2.0).
"""

from __future__ import annotations

import json
import sys

from bridge_client import request

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "pickle-pc-bridge", "version": "1.0.0"}

TOOLS = [
    {
        "name": "bridge_inbox",
        "description": "모리(Pickle)가 이 노트북 AI에게 보낸 요청 중 아직 답장하지 않은 것을 가져옵니다. "
                       "session을 시작할 때 가장 먼저 호출하세요.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 100,
                                     "default": 20}},
        },
    },
    {
        "name": "bridge_get",
        "description": "요청 하나의 전체 내용과 상태(open/replied/expired)를 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "bridge_create_request",
        "description": "노트북에서 모리에게 요청을 보냅니다. (예: 배포 확인, 파일 전달, 결정 요청)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "한 줄 제목"},
                "body": {"type": "string", "description": "자세한 내용"},
                "kind": {"type": "string", "enum": ["task", "confirm", "notice"],
                         "default": "task"},
                "reply_ttl_minutes": {"type": "integer", "minimum": 15, "maximum": 1440,
                                      "default": 60},
            },
            "required": ["title"],
        },
    },
    {
        "name": "bridge_reply",
        "description": "모리의 요청에 답장을 등록합니다. 작업 결과를 모리에게 돌려줄 때 씁니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "body": {"type": "string", "description": "답장 내용"},
                "by": {"type": "string", "default": "notebook-claude"},
            },
            "required": ["id", "body"],
        },
    },
    {
        "name": "bridge_link",
        "description": "사람이 폰에서 열어 답장할 수 있는 일회용 링크를 새로 발급합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"},
                           "reply_ttl_minutes": {"type": "integer", "minimum": 15,
                                                 "maximum": 1440, "default": 60}},
            "required": ["id"],
        },
    },
    {
        "name": "bridge_stats",
        "description": "중계 서버 상태와 요청 개수를 확인합니다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _call_tool(name: str, args: dict) -> dict:
    import os
    url = os.environ.get("BRIDGE_URL", "").strip().rstrip("/")
    key = os.environ.get("BRIDGE_API_KEY", "").strip()
    if not url or not key:
        return {"isError": True,
                "content": [{"type": "text",
                             "text": "BRIDGE_URL / BRIDGE_API_KEY 환경변수가 없습니다."}]}
    if name == "bridge_inbox":
        code, data = request(url, key, "GET", f"/api/inbox?limit={int(args.get('limit', 20))}")
    elif name == "bridge_get":
        code, data = request(url, key, "GET", f"/api/requests/{args['id']}")
    elif name == "bridge_create_request":
        payload = {
            "title": args.get("title", ""),
            "body": args.get("body", ""),
            "kind": args.get("kind", "task"),
            "reply_ttl_minutes": args.get("reply_ttl_minutes", 60),
            "source": "notebook",
        }
        code, data = request(url, key, "POST", "/api/requests", payload)
    elif name == "bridge_reply":
        payload = {"body": args.get("body", ""), "by": args.get("by", "notebook-claude")}
        code, data = request(url, key, "POST", f"/api/requests/{args['id']}/reply", payload)
    elif name == "bridge_link":
        payload = {"reply_ttl_minutes": args.get("reply_ttl_minutes", 60)}
        code, data = request(url, key, "POST", f"/api/requests/{args['id']}/link", payload)
    elif name == "bridge_stats":
        code, data = request(url, key, "GET", "/api/stats")
    else:
        return {"isError": True,
                "content": [{"type": "text", "text": f"알 수 없는 도구: {name}"}]}
    text = json.dumps(data, ensure_ascii=False, indent=2)
    return {"isError": bool(code == 0 or code >= 400), "content": [{"type": "text", "text": text}]}


def handle(message: dict) -> dict | None:
    method = message.get("method")
    msg_id = message.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        }}
    if method in {"notifications/initialized", "notifications/cancelled"}:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        result = _call_tool(params.get("name", ""), params.get("arguments") or {})
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if msg_id is None:
        return None
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            sys.stderr.write("invalid JSON line\n")
            continue
        reply = handle(message if isinstance(message, dict) else {})
        if reply is not None:
            try:
                sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except BrokenPipeError:
                return


if __name__ == "__main__":
    main()
