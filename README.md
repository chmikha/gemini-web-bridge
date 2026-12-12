# Gemini Web Bridge

A tiny local API + MCP server that queries Gemini through a **real logged-in browser** — no API key.

## How it works

- `gemini_web.py` runs a local HTTP server and drives a persistent Brave/Chromium profile with Playwright.
- Log into Gemini once; the session is saved in `~/.local/share/gemini-web-bridge/profile`.
- If Google shows a login or bot challenge, the browser window stays visible so you can solve it manually.
- `mcp_server.py` exposes `gemini_web_ask` to OpenCode and auto-starts the bridge.

## Install

```bash
pip install playwright
python3 gemini_web.py        # first run: log into Gemini in the window
```

## OpenCode

Add to `~/.config/opencode/opencode.jsonc`:

```json
"gemini-web": {
  "type": "local",
  "command": ["python3", "/path/to/gemini-web-bridge/mcp_server.py"],
  "enabled": true
}
```

Then OpenCode can call the `gemini_web_ask` tool.

## Notes

- Uses your own account session; keep the window available for challenges.
- Headful (not headless) on purpose: it avoids most bot checks.
- Rate-limit your requests; this is not an official API.
