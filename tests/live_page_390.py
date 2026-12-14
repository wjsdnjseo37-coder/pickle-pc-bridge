"""Live 390px check: open the reply page like a phone, screenshot, reply, screenshot."""
import json
import os
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else "/workspace/work/pickle-pc-bridge/docs"
os.makedirs(OUT, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True)
    page = ctx.new_page()
    page.goto(URL, wait_until="load")
    page.screenshot(path=os.path.join(OUT, "live-reply-page-390.png"), full_page=True)
    print("title:", page.title())
    print("width ok:", page.evaluate("window.innerWidth"))

    page.fill("textarea#message", "문구 2안 좋습니다. 다만 '경력'이라는 단어를 두 번 반복하지 말고 "
                                  "두 번째는 '실무 경험'으로 바꾸면 40~60대에게 더 자연스럽습니다.")
    page.click("button[type=submit]")
    page.wait_for_load_state("load")
    page.screenshot(path=os.path.join(OUT, "live-reply-done-390.png"), full_page=True)
    print("after submit:", page.url)
    print("heading:", page.inner_text("h1"))
    browser.close()
