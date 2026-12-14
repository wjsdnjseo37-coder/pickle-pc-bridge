#!/usr/bin/env bash
# 최종 라이브 검증: 요청 생성 → 390px 폰 화면에서 답장 → 조회 확인 → MCP 도구 확인
set -u
cd "$(dirname "$0")/.."
export BRIDGE_URL="${BRIDGE_URL:-https://pickle-pc-bridge.onrender.com}"
PY=./.venv/bin/python
[ -x "$PY" ] || PY=python3

echo "== 1) 요청 생성"
$PY bridge_client.py create --title "최종 검증: 랜딩 문구 2안 확인" \
  --body "요청 생성 → 폰 답장 → 조회 왕복을 확인하는 마지막 테스트입니다." --ttl 1440 > /workspace/tmp/final_create.json
REPLY_URL=$($PY -c "import json;print(json.load(open('/workspace/tmp/final_create.json'))['reply_url'])")
REQ_ID=$($PY -c "import json;print(json.load(open('/workspace/tmp/final_create.json'))['id'])")
echo "id=$REQ_ID"
echo "url=$REPLY_URL"

echo "== 2) 390px 폰 화면에서 답장"
export LD_LIBRARY_PATH=/workspace/.libs/chromium-libs:/workspace/tmp/nbn-chrome-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.local/pvlibs:/workspace/.chromedeps/root/usr/lib/x86_64-linux-gnu:/workspace/tmp/syslibs/root/usr/lib/x86_64-linux-gnu:/workspace/tmp/pd/root/usr/lib/x86_64-linux-gnu
python3 tests/live_page_390.py "$REPLY_URL" /workspace/work/pickle-pc-bridge/docs

echo "== 3) 조회 확인"
$PY bridge_client.py get "$REQ_ID" | grep -E '"(status|reply_body|reply_by)"'

echo "== 4) MCP 도구로 inbox 확인 (노트북이 쓰는 경로)"
$PY tests/mcp_smoke.py 2>&1 | head -4
