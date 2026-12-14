# pickle-pc-bridge

모리(Pickle)와 **노트북의 AI(Claude Code · Codex)** 사이에서 요청과 답장을 나르는 작은 중계 서버입니다.
노트북에서 코드를 고치다가 막히면 그 자리에서 모리에게 요청을 보내고, 모리가 보낸 요청은 노트북 AI가
받아 처리한 뒤 답장을 돌려줍니다. 사람이 폰으로 답할 일은 **일회용 답장 링크**로 처리합니다.

```
   [노트북]  Claude Code / Codex  ──(bridge_client.py · MCP 도구)──┐
                                                                  ▼
   [모리]    Pickle  ────────────(REST API, Bearer 키)──────►  pickle-pc-bridge
                                                                  │
   [사장님 폰]  일회용 링크 /r/{token}  ◄──(15분~24시간 뒤 만료)────┘
```

- 서버: FastAPI + SQLite, 표준 라이브러리 외 의존성 3개
- 인증: 모든 `/api/*` 요청에 `Authorization: Bearer <BRIDGE_API_KEY>`
- 공개 페이지(`/`, `/r/{token}`)에는 키도, 다른 사람의 요청도 나오지 않습니다.

---

## 1. 준비물 두 가지

| 이름 | 값 | 어디서 |
| --- | --- | --- |
| `BRIDGE_URL` | 예: `https://pickle-pc-bridge.onrender.com` | Render 대시보드의 서비스 주소 |
| `BRIDGE_API_KEY` | 40자 안팎의 임의 문자열 | Render → 서비스 → Environment 탭. (모리 vault에도 같은 이름으로 저장되어 있음) |

키는 절대 저장소에 넣지 않습니다. `.env`도 `.gitignore`에 들어 있습니다.

> 서버는 두 가지 방식 중 하나로 키를 받습니다.
> - `BRIDGE_API_KEY` — 키 값 그대로. 가장 단순하고, 키를 바꿀 때 값만 고치면 됩니다.
> - `BRIDGE_API_KEY_SHA256` — 키의 SHA-256 해시(64자리 hex)만. 32바이트 난수 키의 해시는
>   비밀이 아니므로 공개 저장소나 공개 환경변수에 두어도 됩니다. 값 자체를 서버 설정에
>   넣고 싶지 않을 때 씁니다. (`printf '%s' "$BRIDGE_API_KEY" | sha256sum`으로 만듭니다.)
> 두 값이 모두 있으면 `BRIDGE_API_KEY`가 우선합니다. 지금 배포본은 해시 방식입니다.

---

## 2. 노트북 연결 — 세 가지 방법 중 하나

### 방법 A. Claude Code에 MCP 도구로 붙이기 (가장 편함)

1. 이 저장소를 노트북에 받습니다.

   ```bash
   git clone https://github.com/wjsdnjseo37-coder/pickle-pc-bridge.git
   cd pickle-pc-bridge
   ```

2. 프로젝트 폴더(또는 홈)에 `.mcp.json` 파일을 만듭니다. `command`는 `python3`(Windows는 `python`)이고
   `args`에는 이 저장소의 `mcp_bridge.py` 전체 경로를 넣습니다.

   ```json
   {
     "mcpServers": {
       "pickle-bridge": {
         "command": "python3",
         "args": ["/Users/내이름/pickle-pc-bridge/mcp_bridge.py"],
         "env": {
           "BRIDGE_URL": "https://pickle-pc-bridge.onrender.com",
           "BRIDGE_API_KEY": "여기에_키"
         }
       }
     }
   }
   ```

   Windows 예시는 `examples/mcp.windows.json` 참고.

3. Claude Code를 다시 열고 `/mcp` 로 `pickle-bridge`가 connected 인지 확인합니다.
   그러면 대화 중에 이 도구들을 그냥 말로 부를 수 있습니다.

   | 도구 | 하는 일 |
   | --- | --- |
   | `bridge_inbox` | 모리가 보낸, 아직 답장 안 한 요청 목록 |
   | `bridge_get` | 요청 하나 자세히 |
   | `bridge_create_request` | 노트북 → 모리 요청 보내기 |
   | `bridge_reply` | 요청에 답장 등록 |
   | `bridge_link` | 폰에서 열 일회용 답장 링크 발급 |
   | `bridge_stats` | 서버 상태 |

### 방법 B. 스크립트로 부르기 (Codex, 또는 MCP 없이)

`bridge_client.py`는 표준 라이브러리만 쓰므로 설치가 필요 없습니다.

```bash
export BRIDGE_URL="https://pickle-pc-bridge.onrender.com"
export BRIDGE_API_KEY="여기에_키"

python3 bridge_client.py inbox                 # 답장 기다리는 요청 보기
python3 bridge_client.py get req_ab12cd34      # 하나 자세히
python3 bridge_client.py create --title "배포 확인 부탁" --body "지금 main 브랜치 확인해줘"
python3 bridge_client.py reply req_ab12cd34 --body "확인했습니다. 정상입니다."
python3 bridge_client.py wait --timeout 600    # 새 요청이 올 때까지 기다렸다가 출력
```

Windows PowerShell은 `$env:BRIDGE_URL="..."` 형태로 넣습니다.

### 방법 C. Codex 설정 파일

`~/.codex/config.toml`에 MCP 서버를 같은 방식으로 등록합니다.

```toml
[mcp_servers.pickle-bridge]
command = "python3"
args = ["/Users/내이름/pickle-pc-bridge/mcp_bridge.py"]

[mcp_servers.pickle-bridge.env]
BRIDGE_URL = "https://pickle-pc-bridge.onrender.com"
BRIDGE_API_KEY = "여기에_키"
```

### 노트북 AI에게 줄 한 줄 지시문 (복사해서 쓰세요)

> 작업 시작할 때 `bridge_inbox`로 모리가 보낸 요청을 먼저 확인하고, 처리했으면 `bridge_reply`로
> 결과를 답장해. 네가 모리에게 물어볼 것이 생기면 `bridge_create_request`로 보내고, 답장은
> `bridge_get`으로 확인해.

---

## 3. API 레퍼런스

모든 요청에 `Authorization: Bearer <BRIDGE_API_KEY>` 가 필요합니다. (아래 `curl` 예시는 `$K`에 키를 넣었다고 가정)

| 메서드 · 경로 | 설명 |
| --- | --- |
| `POST /api/requests` | 요청 만들기. `{"title","body","kind":"task\|confirm\|notice","reply_ttl_minutes":15~1440,"source"}` → `{id, status, expires_at, reply_url}` |
| `GET /api/requests?status=&limit=&since=` | 요청 목록 (최신순) |
| `GET /api/requests/{id}` | 요청 상세 (답장 포함) |
| `POST /api/requests/{id}/reply` | 답장 등록. `{"body","by","overwrite":false}`. 이미 답장한 요청은 409 |
| `POST /api/requests/{id}/link` | 답장 링크 새로 발급 (`reply_ttl_minutes`) — 이전 링크는 즉시 무효 |
| `POST /api/requests/{id}/ack` | 요청 닫기 |
| `GET /api/inbox?limit=&since=` | **답장 기다리는 요청만** 오래된 순으로. 노트북 AI가 폴링하는 곳 |
| `GET /api/stats` | 전체 개수·상태별 개수 |
| `GET /healthz` | 살아있는지 확인 (인증 없음) |

```bash
# 요청 만들기
curl -s -X POST "$BRIDGE_URL/api/requests" \
  -H "Authorization: Bearer $K" -H 'Content-Type: application/json' \
  -d '{"title":"보고서 초안 검토","body":"3장 숫자 맞는지 봐줘","kind":"confirm","reply_ttl_minutes":120}'

# 노트북 쪽 폴링
curl -s "$BRIDGE_URL/api/inbox" -H "Authorization: Bearer $K"

# 답장 등록
curl -s -X POST "$BRIDGE_URL/api/requests/req_ab12cd34/reply" \
  -H "Authorization: Bearer $K" -H 'Content-Type: application/json' \
  -d '{"body":"검토 완료. 3장 2번째 표만 고치면 됩니다.","by":"claude-code"}'
```

### 일회용 답장 링크 `/r/{token}`

- 요청을 만들 때 함께 발급됩니다. `reply_url`을 사장님께 그대로 보내면 폰에서 열어 답장을 씁니다.
- 유효 시간 15분 ~ 24시간(요청마다 지정). **한 번 답장하면 끝**이고, 만료되면 안내 화면이 뜹니다.
- 390px 폰 화면에 맞춘 한 페이지, 자바스크립트 0줄, 모든 입력은 이스케이프(XSS 방어),
  CSP `default-src 'none'`, `X-Frame-Options: DENY`.
- 링크를 연 브라우저에만 답장 권한이 생깁니다(쿠키 바인딩) — 링크 주소를 아는 다른 사이트가
  대신 답장을 넣을 수 없습니다.

---

## 4. 보안

- `BRIDGE_API_KEY`의 실제 값은 Render 환경변수(`BRIDGE_API_KEY`)나 vault에만 있습니다.
  해시 방식(`BRIDGE_API_KEY_SHA256`)으로 돌 때 Render가 아는 것은 64자리 해시뿐이고,
  이 해시로는 키를 되돌릴 수 없습니다(256비트 난수). 코드·공개 페이지에는 키가 없습니다.
- 토큰은 해시(SHA-256)만 저장하고, 답장 링크 토큰은 32바이트 난수입니다.
- 실패한 인증은 IP당 5분에 20회까지, 답장 제출은 IP당 1분에 12회까지로 제한합니다.
- 로그에는 `Authorization` 헤더와 `/r/{token}`의 토큰을 남기지 않습니다(`/r/***`로 기록).
- 응답 헤더: `no-store`, `nosniff`, `no-referrer`, `frame-ancestors 'none'`.

## 5. 저장과 한계

- 무료 Render 웹 서비스는 15분간 요청이 없으면 잠들고, 다시 깰 때 파일이 초기화됩니다.
  그래서 **잠들었다 깨면 그 전에 만든 요청은 사라집니다.** 작업하는 동안에는 계속 깨어 있으므로
  짧게 주고받는 용도(요청 → 답장)에는 문제가 없습니다.
- 오래 보관해야 하는 내용은 이 서버가 아니라 **노션 작업판**에 적습니다. 그쪽이 원본입니다.
- 진짜 영구 보관이 필요하면 Render 유료(Starter, 디스크 추가)로 올리거나 `DATA_DIR`을
  영구 디스크 경로로 바꾸면 됩니다. 코드는 그대로 씁니다.

## 6. 내 컴퓨터에서 실행 · 테스트

```bash
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
export BRIDGE_API_KEY=local-test-key
export DATA_DIR=/tmp/bridge-local
./.venv/bin/uvicorn app.main:app --port 8099

./.venv/bin/pip install pytest httpx
./.venv/bin/python -m pytest            # 19개 테스트
bash tests/run_mcp_smoke.sh             # MCP stdio 핸드셰이크 확인
```

## 7. 배포 (Render)

`render.yaml`이 들어 있어서 **New → Blueprint** 로 이 저장소를 고르면 그대로 만들어집니다.
대시보드에서 손으로 만들 때는:

- Runtime: Python 3 · Plan: Free · Region: Singapore
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment: `BRIDGE_API_KEY`(값 직접 입력), `DATA_DIR=/tmp/pickle-pc-bridge`, `PYTHON_VERSION=3.12.6`
