#!/usr/bin/env python3
"""Gemini web bridge: a tiny local HTTP API backed by a real logged-in browser.

POST /ask  {"prompt": "..."}  ->  {"text": "..."}

Uses Playwright with a persistent browser profile so you log into Gemini once.
If Google shows a login or bot challenge, the browser window stays visible so
you can solve it by hand; the request then continues.
"""
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

PORT = int(os.environ.get("GEMINI_WEB_PORT", "49700"))
BASE = os.path.expanduser("~/.local/share/gemini-web-bridge")
PROFILE = os.path.join(BASE, "profile")
MARKER = os.path.join(BASE, ".logged_in")
BRAVE = "/usr/bin/brave-browser"
LOCK = threading.Lock()
_state = {"pw": None, "ctx": None, "page": None}


def _reset_browser():
    try:
        if _state["ctx"] is not None:
            _state["ctx"].close()
    except Exception:
        pass
    try:
        if _state["pw"] is not None:
            _state["pw"].stop()
    except Exception:
        pass
    _state.update(pw=None, ctx=None, page=None)


def _ensure_browser(headless=None):
    if _state["ctx"] is not None:
        return
    if headless is None:
        headless = os.path.exists(MARKER)
    pw = sync_playwright().start()
    args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-translate",
        "--disable-default-apps",
        "--no-first-run",
        "--no-default-browser-check",
        "--mute-audio",
        "--blink-settings=imagesEnabled=false",
        "--renderer-process-limit=1",
        "--js-flags=--max-old-space-size=256",
    ]
    if headless:
        args += ["--headless=new", "--single-process", "--no-zygote"]
    ctx = pw.chromium.launch_persistent_context(
        PROFILE,
        headless=headless,
        args=args,
        no_viewport=headless,
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://gemini.google.com/app", wait_until="domcontentloaded", timeout=60000)
    _state.update(pw=pw, ctx=ctx, page=page)


def ask(prompt: str) -> str:
    with LOCK:
        try:
            text = _ask_once(prompt)
        except Exception:
            _reset_browser()
            if os.environ.get("GEMINI_WEB_FALLBACK_VISIBLE") == "1":
                os.remove(MARKER) if os.path.exists(MARKER) else None
                text = _ask_once(prompt, visible=True)
            else:
                raise
        os.makedirs(BASE, exist_ok=True)
        open(MARKER, "w").close()
        return text


def _ask_once(prompt: str, visible: bool = False) -> str:
    _ensure_browser(headless=False if visible else None)
    page = _state["page"]
    if visible:
        page.bring_to_front()
    box = page.locator('div[contenteditable="true"]').first
    box.wait_for(timeout=60000)
    box.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    page.keyboard.type(prompt)
    page.keyboard.press("Enter")
    page.wait_for_selector("model-response", timeout=120000)
    blocks = page.locator("model-response")
    last = ""
    stable = 0
    deadline = time.time() + 180
    while time.time() < deadline:
        page.wait_for_timeout(1000)
        try:
            cur = blocks.last.inner_text().strip()
        except Exception:
            continue
        busy = ("recherche sur le web" in cur.lower()
                or "searching the web" in cur.lower()
                or "thinking" in cur.lower() and len(cur) < 80)
        if cur and cur == last and not busy:
            stable += 1
            if stable >= 2:
                return cur
        else:
            stable = 0
        last = cur
    return last


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(200, {"ok": True})

    def do_POST(self):
        if self.path != "/ask":
            self._send(404, {"error": "not found"}); return
        try:
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n) or b"{}")
            text = ask(data.get("prompt", ""))
            self._send(200, {"text": text})
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._send(500, {"error": str(e)})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    os.makedirs(PROFILE, exist_ok=True)
    print(f"Gemini web bridge listening on http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
