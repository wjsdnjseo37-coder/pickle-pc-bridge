#!/usr/bin/env bash
set -u
cd /workspace/work/pickle-pc-bridge
export BRIDGE_URL=https://pickle-pc-bridge.onrender.com
PY=./.venv/bin/python
[ -x "$PY" ] || PY=python3

echo "== 1) 요청 생성 (모리 → 노트북 AI)"
$PY bridge_client.py create --title "경력ON 랜딩 페이지 문구 검토 부탁드립니다" \
  --body "첫 화면 헤드라인 3안 중 2안으로 가려고 합니다. 40~60대에게 어색한 표현이 있는지만 봐 주세요. 수정안은 답장에 적어 주세요." \
  --kind task --ttl 1440 > /tmp/live_create.json
cat /tmp/live_create.json

echo "== 2) XSS 문구가 든 요청"
$PY bridge_client.py create --title '<script>alert(1)</script> 제목' \
  --body '본문 <img src=x onerror=alert(2)> 끝' --kind notice --ttl 60 > /tmp/live_xss.json
$PY - <<'EOF'
import json
d = json.load(open('/tmp/live_xss.json'))
print("xss request:", d['id'], d['reply_url'])
open('/tmp/live_xss_url','w').write(d['reply_url'])
EOF
