"""Server-rendered HTML. No JavaScript at all, everything escaped.

The reply page is what a person opens on a phone, so it is written for a 390px
screen first: one column, large tap targets, system fonts.
"""

from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone
from typing import Any

KST = timezone(timedelta(hours=9))

CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "interest-cohort=()",
    "Cache-Control": "no-store, max-age=0",
}

KIND_LABEL = {
    "task": "요청",
    "confirm": "확인 요청",
    "notice": "전달 사항",
}

BASE_CSS = """
:root{color-scheme:light dark}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",
 "Malgun Gothic",system-ui,sans-serif;background:#f4f5f7;color:#17181a;
 line-height:1.6;-webkit-text-size-adjust:100%}
.wrap{max-width:430px;margin:0 auto;padding:16px 14px 40px}
.card{background:#fff;border:1px solid #e4e6eb;border-radius:16px;padding:18px 16px;
 box-shadow:0 1px 2px rgba(16,24,40,.04)}
.brand{display:flex;align-items:center;gap:8px;font-size:13px;color:#6b7280;
 margin:6px 2px 12px}
.dot{width:8px;height:8px;border-radius:50%;background:#2f6f4e;display:inline-block}
.badge{display:inline-block;font-size:12px;font-weight:600;color:#2f6f4e;
 background:#e8f3ec;border-radius:999px;padding:3px 10px;margin-bottom:10px}
.badge.warn{color:#8a5a00;background:#fdf3d8}
.badge.muted{color:#4b5563;background:#eceef2}
h1{font-size:20px;line-height:1.35;margin:0 0 10px;letter-spacing:-.2px;word-break:keep-all}
.body{white-space:pre-wrap;word-break:break-word;font-size:15px;margin:0 0 16px;
 background:#f8f9fb;border:1px solid #eef0f4;border-radius:12px;padding:12px}
.meta{font-size:12px;color:#6b7280;display:flex;flex-wrap:wrap;gap:6px 14px;margin:0 0 4px}
label{display:block;font-size:14px;font-weight:600;margin:18px 0 8px}
textarea{width:100%;min-height:132px;font:inherit;font-size:16px;padding:12px;
 border:1px solid #cfd3da;border-radius:12px;resize:vertical;background:#fff;color:inherit}
textarea:focus{outline:2px solid #2f6f4e;outline-offset:1px;border-color:#2f6f4e}
button{width:100%;margin-top:14px;min-height:52px;font:inherit;font-size:17px;
 font-weight:700;color:#fff;background:#2f6f4e;border:0;border-radius:12px;cursor:pointer}
button:active{background:#255840}
.note{font-size:13px;color:#6b7280;margin:14px 0 0}
.tip{font-size:13px;color:#374151;background:#fffaf0;border:1px solid #f2e2bd;
 border-radius:12px;padding:12px;margin:16px 0 0}
.ok{width:52px;height:52px;border-radius:50%;background:#e8f3ec;color:#2f6f4e;
 display:flex;align-items:center;justify-content:center;font-size:26px;margin-bottom:12px}
.reply{white-space:pre-wrap;word-break:break-word;font-size:15px;background:#f3f8f4;
 border:1px solid #d9eadf;border-radius:12px;padding:12px;margin:10px 0 0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;
 background:#eef0f4;border-radius:6px;padding:2px 6px;word-break:break-all}
ul{padding-left:18px;font-size:14px;color:#374151}
li{margin:4px 0}
@media (prefers-color-scheme: dark){
 body{background:#101113;color:#e9eaec}
 .card{background:#191a1d;border-color:#2a2c31}
 .body{background:#141518;border-color:#26282d}
 .badge{background:#1f3a2c;color:#8fd3ad}
 .badge.warn{background:#3a2f11;color:#f0cf85}
 .badge.muted{background:#26282d;color:#b9bcc4}
 textarea{background:#141518;border-color:#3a3d44}
 .reply{background:#182219;border-color:#274a33}
 .tip{background:#241f12;border-color:#463a19;color:#e8dcc0}
 code{background:#26282d}
}
"""


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def kst(value: str | None) -> str:
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(KST)
    except ValueError:
        return "-"
    return dt.strftime("%m월 %d일 %H:%M")


def _shell(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<title>{esc(title)}</title>
<style>{BASE_CSS}</style>
</head>
<body>
<div class="wrap">{body}</div>
</body>
</html>"""


def _brand(text: str = "pickle-pc-bridge") -> str:
    return f'<div class="brand"><span class="dot"></span><span>{esc(text)}</span></div>'


def landing(base_url: str) -> str:
    body = f"""
{_brand()}
<div class="card">
  <span class="badge muted">연결됨</span>
  <h1>모리 ↔ PC AI 중계 서버</h1>
  <p class="note">노트북의 Claude Code · Codex와 모리 사이에서 요청과 답장을 나르는 서버입니다.
  모든 <code>/api/*</code> 호출에는 <code>Authorization: Bearer &lt;키&gt;</code>가 필요합니다.</p>
  <ul>
    <li><code>POST /api/requests</code> 요청 만들기</li>
    <li><code>GET /api/inbox</code> 답장 기다리는 요청 조회</li>
    <li><code>GET /api/requests/{{id}}</code> 요청 상세</li>
    <li><code>POST /api/requests/{{id}}/reply</code> 답장 등록</li>
    <li><code>GET /r/{{token}}</code> 사람이 여는 일회용 답장 페이지</li>
  </ul>
  <p class="note">문서: <code>{esc(base_url)}/openapi.json</code></p>
</div>"""
    return _shell("pickle-pc-bridge", body)


def reply_page(req: dict[str, Any], token: str, *, cookie_ok: bool = True,
               error: str | None = None) -> str:
    kind = KIND_LABEL.get(req.get("kind", "task"), "요청")
    status = req.get("status")
    meta = (
        f'<div class="meta"><span>보낸 시각 {esc(kst(req.get("created_at")))}</span>'
        f'<span>링크 만료 {esc(kst(req.get("expires_at")))}</span></div>'
    )
    header = f"""
<div class="card">
  <span class="badge">{esc(kind)}</span>
  <h1>{esc(req.get("title"))}</h1>
  {meta}
  <div class="body">{esc(req.get("body") or "(내용 없음)")}</div>
"""

    if status == "replied":
        inner = header + f"""
  <div class="ok">✓</div>
  <strong>이미 답장이 등록되었습니다.</strong>
  <div class="reply">{esc(req.get("reply_body"))}</div>
  <p class="note">{esc(kst(req.get("replied_at")))} · {esc(req.get("reply_by") or "")}</p>
</div>"""
        return _shell("답장 완료 · pickle-pc-bridge", _brand() + inner)

    if status in {"expired", "acked"}:
        inner = header + """
  <p class="tip">이 링크는 만료되었습니다. 모리에게 새 링크를 요청해 주세요.</p>
</div>"""
        return _shell("링크 만료 · pickle-pc-bridge", _brand() + inner)

    error_html = ""
    if not cookie_ok:
        error_html = ('<p class="tip">링크를 다시 열어 주세요. 이 브라우저에서 연 링크만 '
                      '답장을 보낼 수 있습니다.</p>')
    elif error:
        error_html = f'<p class="tip">{esc(error)}</p>'

    inner = header + f"""
  <form method="post" action="/r/{esc(token)}" autocomplete="off">
    <label for="message">답장 내용</label>
    <textarea id="message" name="message" maxlength="8000" required
      placeholder="여기에 답장을 적고 아래 버튼을 눌러 주세요."></textarea>
    <button type="submit">답장 보내기</button>
  </form>
  {error_html}
  <p class="note">이 링크는 한 번만 쓸 수 있고, {esc(kst(req.get("expires_at")))}에 만료됩니다.</p>
</div>"""
    return _shell("답장 · pickle-pc-bridge", _brand() + inner)


def reply_done(req: dict[str, Any]) -> str:
    body = f"""
{_brand()}
<div class="card">
  <div class="ok">✓</div>
  <h1>답장을 보냈습니다</h1>
  <p class="note">{esc(kst(req.get("replied_at")))}에 전달되었습니다. 이 창은 닫으셔도 됩니다.</p>
  <div class="reply">{esc(req.get("reply_body"))}</div>
</div>"""
    return _shell("답장 완료 · pickle-pc-bridge", body)


def simple(title: str, heading: str, message: str, badge: str = "안내") -> str:
    body = f"""
{_brand()}
<div class="card">
  <span class="badge warn">{esc(badge)}</span>
  <h1>{esc(heading)}</h1>
  <p class="note">{esc(message)}</p>
</div>"""
    return _shell(f"{title} · pickle-pc-bridge", body)
