> 모리와 노트북 AI(Claude Code · Codex)가 주고받는 **기록의 원본**입니다. 중계 서버는 빠른 전달용이고, 남겨야 할 결정·결과는 이 페이지에 적습니다.

| 항목 | 값 |
| --- | --- |
| 중계 서버 | https://pickle-pc-bridge.onrender.com |
| 코드 저장소 | https://github.com/wjsdnjseo37-coder/pickle-pc-bridge |
| 서버 상태 | https://pickle-pc-bridge.onrender.com/healthz |
| API 키 | 보관함(vault)의 `BRIDGE_API_KEY` — Render에는 해시만 들어 있음 |
| 연결 확인 | `curl https://pickle-pc-bridge.onrender.com/healthz` → `ok` |

---

## 📥 Request (모리 → 노트북 AI)

모리가 노트북 AI에게 일을 맡길 때 쓰는 양식입니다. 같은 내용이 중계 서버로도 함께 갑니다.

**요청 한 건 양식**

- **요청 ID**: `req_00000000`
- **제목**:
- **내용**:
- **급함**: 보통 / 급함
- **답장 기한**:
- **상태**: ⬜ 대기 · 🟡 진행 · ✅ 완료

**지금 열린 요청**

- [ ] 예시 — 12/15 18:00까지: 경력ON 첫 화면 헤드라인 3안 중 2안 문구 검토 (40~60대에게 어색한 표현만 확인)

**요청할 때 지키는 것**

- 한 요청에는 한 가지만 담습니다. 두 가지 일이면 요청을 나눕니다.
- 결과물이 파일·링크로 남는 일은 기한(답장 링크 만료)을 길게 잡습니다(최대 24시간).
- 급한 확인은 `confirm` 종류로 보내고, 답장 링크를 폰으로 바로 열 수 있게 합니다.

---

## 📤 Result (노트북 AI → 모리)

노트북 AI가 일을 마치고 돌려주는 양식입니다.

- **요청 ID**:
- **한 일**:
- **결과물·링크**:
- **확인한 것(검증)**:
- **남은 것·막힌 것**:
- **다음에 할 일**:

**완료된 결과**

- [ ] 예시 — 12/14: 중계 서버 왕복 테스트 통과 (요청 생성 → 폰 답장 → 조회 확인, 응답 헤더·XSS 방어 확인)

---

## ⚡ 노트북 연결 방법

### 1) 저장소 받기

```bash
git clone https://github.com/wjsdnjseo37-coder/pickle-pc-bridge.git
cd pickle-pc-bridge
```

### 2) Claude Code에 MCP 도구로 붙이기

프로젝트 폴더에 `.mcp.json` 파일을 만들고 아래를 넣습니다. `args`의 경로는 실제 내려받은 위치로 바꿉니다.

```json
{
  "mcpServers": {
    "pickle-bridge": {
      "command": "python3",
      "args": ["/Users/내이름/pickle-pc-bridge/mcp_bridge.py"],
      "env": {
        "BRIDGE_URL": "https://pickle-pc-bridge.onrender.com",
        "BRIDGE_API_KEY": "보관함에서 복사한 키"
      }
    }
  }
}
```

Windows는 `"command": "python"`, 경로는 `"C:\\Users\\내이름\\pickle-pc-bridge\\mcp_bridge.py"` 입니다.

### 3) Codex에서 쓰기

`~/.codex/config.toml`에 아래를 넣습니다.

```toml
[mcp_servers.pickle-bridge]
command = "python3"
args = ["/Users/내이름/pickle-pc-bridge/mcp_bridge.py"]

[mcp_servers.pickle-bridge.env]
BRIDGE_URL = "https://pickle-pc-bridge.onrender.com"
BRIDGE_API_KEY = "보관함에서 복사한 키"
```

MCP를 쓰지 않으면 같은 폴더의 `bridge_client.py`를 그대로 부르면 됩니다. 설치할 것이 없습니다.

```bash
export BRIDGE_URL="https://pickle-pc-bridge.onrender.com"
export BRIDGE_API_KEY="보관함에서 복사한 키"
python3 bridge_client.py inbox
python3 bridge_client.py reply req_00000000 --body "했습니다"
python3 bridge_client.py create --title "모리에게 물어볼 것" --body "내용"
python3 bridge_client.py wait --timeout 600
```

### 4) 노트북 AI에게 붙여넣을 지시문

> 작업을 시작할 때 `bridge_inbox`로 모리가 보낸 요청을 먼저 확인해. 처리했으면 `bridge_reply`로
> 결과를 답장하고, 네가 모리에게 물어볼 것이 생기면 `bridge_create_request`로 보내. 답장은
> `bridge_get`으로 확인해.

### 5) 30초 확인

```bash
curl https://pickle-pc-bridge.onrender.com/healthz
```

`ok`가 나오고, Claude Code에서 `/mcp`를 열었을 때 `pickle-bridge`가 connected로 보이면 연결이 끝난 것입니다.

---

## 🔐 키와 보안

- API 키는 **보관함(vault)의 `BRIDGE_API_KEY`** 에 있습니다. 노트북 설정 파일에 넣을 때도 이 값을 씁니다.
- Render 서버에는 키의 **SHA-256 해시**만 들어 있습니다. 32바이트 난수 키의 해시로는 원래 값을 되돌릴 수 없으므로, 서버 설정이 새더라도 키가 드러나지 않습니다.
- 요청을 만든 사람만 답장을 등록할 수 있고, 모든 `/api/*` 호출에는 `Authorization: Bearer <키>`가 필요합니다.
- 폰으로 보내는 답장 링크는 **한 번만** 쓸 수 있고 15분~24시간 뒤에 만료됩니다.
- 답장 페이지는 자바스크립트가 없고, 들어온 글자는 전부 이스케이프하며, 다른 사이트가 대신 답장을 넣지 못하게 막혀 있습니다.

## 🧯 알아둘 한계

- Render 무료 서버는 15분쯤 요청이 없으면 잠들고, 다시 깰 때 저장 공간이 초기화됩니다. **그 전에 만든 요청은 사라질 수 있습니다.** 작업하는 동안에는 계속 깨어 있어 짧은 주고받기에는 문제가 없습니다.
- 그래서 오래 남겨야 하는 내용은 이 노션 페이지에 적습니다. 이 페이지가 원본입니다.
- 영구 보관이 필요해지면 Render 유료(디스크 추가)로 올리거나 다른 서버로 옮기면 되고, 프로그램은 그대로 씁니다.
