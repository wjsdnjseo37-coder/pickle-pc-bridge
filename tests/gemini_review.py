import json
import os
import sys
import urllib.request

BASE = os.environ.get("GEMINI_BASE", "https://gemini-relay-7y90.onrender.com/v1beta")
KEY = os.environ["GEMINI_API_KEY"]
MODEL = sys.argv[1] if len(sys.argv) > 1 else "gemini-2.5-pro"

files = ["app/bridge/security.py", "app/bridge/pages.py", "app/main.py", "app/bridge/store.py"]
code = ""
for f in files:
    code += f"\n\n===== {f} =====\n" + open(f, encoding="utf-8").read()

prompt = (
    "다음은 모리(Pickle)와 노트북의 Claude Code/Codex 사이를 잇는 작은 중계 서버(pickle-pc-bridge)의 "
    "전체 서버 코드다. FastAPI 기반이고, Render 무료 플랜에 공개 배포되어 있다. 인증은 Bearer 공유키"
    "(BRIDGE_API_KEY 또는 그 SHA-256만 서버에 둠), 사람용 일회용 답장 페이지 /r/{token}이 있고 "
    "토큰은 DB에 SHA-256 해시로만 저장, 쿠키 바인딩으로 CSRF를 막는다.\n\n"
    "보안 검토자로서 다음을 확인해 달라: 1) 인증 우회 가능성, 2) XSS/HTML 주입, "
    "3) 토큰·키 노출(응답·로그·에러 메시지), 4) CSRF·재사용(일회용 링크), 5) 레이트리밋 우회, "
    "6) SQL 인젝션, 7) 무제한 입력/DoS, 8) 그 밖에 실제 악용 가능한 결함.\n"
    "확인된 문제만 심각도(높음/중간/낮음)와 함께 짧게 나열하고, 각 항목에 고칠 코드 위치와 방법을 한 줄로 적어라. "
    "문제가 없으면 '없음'이라고 하고, 추측은 '추정'이라고 표시하라. 한국어로 답하라.\n\n" + code
)

body = {"contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 3000}}
url = f"{BASE}/models/{MODEL}:generateContent?key={KEY}"
req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json",
                                      "x-aica-relay": os.environ.get("AICA_RELAY_TOKEN", "")})
try:
    with urllib.request.urlopen(req, timeout=240) as resp:
        data = json.load(resp)
except urllib.error.HTTPError as exc:
    print("HTTP", exc.code, exc.read().decode()[:800])
    raise SystemExit(1)
text = ""
for cand in data.get("candidates", []):
    for part in cand.get("content", {}).get("parts", []):
        text += part.get("text", "")
print(f"# model={MODEL}\n{text}")
