#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
export BRIDGE_API_KEY=local-test-key-abc123
export DATA_DIR=/tmp/bridge-local
export BRIDGE_URL=http://127.0.0.1:8099
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8099 --log-level warning > /tmp/uv.log 2>&1 &
UV=$!
sleep 5
./.venv/bin/python bridge_client.py create --title "MCP 호출용 요청" --body "본문" > /dev/null
./.venv/bin/python tests/mcp_smoke.py
kill $UV 2>/dev/null
wait $UV 2>/dev/null
echo "== stopped"
