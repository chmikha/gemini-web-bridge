#!/usr/bin/env python3
"""Open a visible browser to log into Gemini, then save the session.

Just log in; the script detects the signed-in state, saves the profile and
closes the browser automatically.
"""
import os, time
from playwright.sync_api import sync_playwright

BASE = os.path.expanduser("~/.local/share/gemini-web-bridge")
PROFILE = os.path.join(BASE, "profile")
MARKER = os.path.join(BASE, ".logged_in")


def signed_in(page):
    try:
        body = page.inner_text("body").lower()
    except Exception:
        return False
    # Signed-in pages no longer show a "Sign in" call to action.
    return "sign in" not in body and ("new chat" in body or "gemini" in body)


if __name__ == "__main__":
    os.makedirs(BASE, exist_ok=True)
    pw = sync_playwright().start()
    ctx = pw.chromium.launch_persistent_context(
        PROFILE,
        headless=False,
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
        user_agent=("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/160.0.0.0 Safari/537.36"),
    )
    ctx.add_init_script(
        "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
        "Object.defineProperty(navigator,'languages',{get:()=>['en-US','en']});"
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://gemini.google.com/app", wait_until="domcontentloaded", timeout=60000)
    print("Log into Gemini. This window closes itself once you're signed in.")
    deadline = time.time() + 600
    ok = False
    while time.time() < deadline:
        time.sleep(2)
        if page.is_closed():
            break
        if signed_in(page):
            page.wait_for_timeout(4000)
            ok = True
            break
    try:
        ctx.close()
    except Exception:
        pass
    try:
        pw.stop()
    except Exception:
        pass
    if ok:
        open(MARKER, "w").close()
        print("Session saved.")
    else:
        print("Not signed in; no session saved.")
