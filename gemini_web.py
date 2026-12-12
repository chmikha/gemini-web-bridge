#!/usr/bin/env python3
"""Gemini web bridge: a tiny local HTTP API backed by a real logged-in browser.

POST /ask  {"prompt": "..."}  ->  {"text": "..."}

Uses Playwright with a persistent browser profile so you log into Gemini once.
If Google shows a login or bot challenge, the browser window stays visible so
you can solve it by hand; the request then continues.
"""
import json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

PORT = int(os.environ.get("GEMINI_WEB_PORT", "49700"))
PROFILE = os.path.expanduser("~/.local/share/gemini-web-bridge/profile")
BRAVE = "/usr/bin/brave-browser"
LOCK = threading.Lock()
_state = {"pw": None, "ctx": None, "page": None}


def _ensure_browser():
    if _state["ctx"] is not None:
        return
    pw = sync_playwright().start()
    ctx = pw.chromium.launch_persistent_context(
        PROFILE,
        executable_path=BRAVE,
        headless=False,
        args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
        no_viewport=True,
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://gemini.google.com/app", wait_until="domcontentloaded", timeout=60000)
    _state.update(pw=pw, ctx=ctx, page=page)


def ask(prompt: str) -> str:
    with LOCK:
        _ensure_browser()
        page = _state["page"]
        page.bring_to_front()
        box = page.locator('div[contenteditable="true"]').first
        box.wait_for(timeout=60000)
        box.click()
        page.keyboard.press("Control+A")
        page.keyboard.press("Delete")
        page.keyboard.type(prompt)
        page.keyboard.press("Enter")
        # wait for a response block to appear and settle
        page.wait_for_selector("model-response", timeout=120000)
        page.wait_for_timeout(3000)
        blocks = page.locator("model-response")
        text = blocks.last.inner_text().strip()
        return text


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/ask":
            self._send(404, {"error": "not found"}); return
        try:
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n) or b"{}")
            text = ask(data.get("prompt", ""))
            self._send(200, {"text": text})
        except Exception as e:
            self._send(500, {"error": str(e)})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    os.makedirs(PROFILE, exist_ok=True)
    print(f"Gemini web bridge listening on http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
