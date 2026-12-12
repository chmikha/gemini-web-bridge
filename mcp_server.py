#!/usr/bin/env python3
"""Minimal MCP stdio server exposing gemini_web_ask, backed by gemini_web.py."""
import json, os, subprocess, sys, time, urllib.error, urllib.request

ENDPOINT = "http://127.0.0.1:49700/ask"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
BRIDGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gemini_web.py")
_bridge_proc = None


def _bridge_up():
    try:
        _OPENER.open("http://127.0.0.1:49700/", timeout=1)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def ensure_bridge():
    global _bridge_proc
    if _bridge_up():
        return
    _bridge_proc = subprocess.Popen([sys.executable, BRIDGE],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(20):
        if _bridge_up():
            return
        time.sleep(0.3)


def call_gemini(prompt):
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps({"prompt": prompt}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _OPENER.open(req, timeout=300) as r:
        return json.loads(r.read()).get("text", "")


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main():
    try:
        ensure_bridge()
    except Exception:
        pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        mid = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "gemini", "version": "0.1"},
            }})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [{
                "name": "gemini_ask",
                "description": "Ask Gemini through the logged-in web app.",
                "inputSchema": {"type": "object", "properties": {
                    "prompt": {"type": "string"}}, "required": ["prompt"]},
            }]}})
        elif method == "tools/call":
            params = msg.get("params", {})
            if params.get("name") != "gemini_ask":
                send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": "unknown tool"}], "isError": True}})
                continue
            prompt = (params.get("arguments") or {}).get("prompt", "")
            try:
                text = call_gemini(prompt)
                send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}]}})
            except Exception as e:
                send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}})
        elif mid is not None:
            send({"jsonrpc": "2.0", "id": mid, "result": {}})


if __name__ == "__main__":
    main()
