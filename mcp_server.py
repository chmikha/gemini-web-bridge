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


def _extract_code(text):
    import re
    blocks = re.findall(r"```[^\n]*\n(.*?)```", text, re.S)
    code = max(blocks, key=len).strip() if blocks else text.strip()
    lines = code.splitlines()
    # Drop ChatUI chrome that survives inner_text scraping.
    while lines and re.match(r"^(Gemini (a dit|said)|Python|JavaScript|TypeScript|Bash|Shell|HTML|CSS|JSON)$", lines[0].strip()):
        lines.pop(0)
    for i, ln in enumerate(lines):
        if re.match(r"^(Want me to|Would you like|Should I|Oui$|Yes$|Non$|Souhaitez-vous)", ln.strip()):
            lines = lines[:i]
            break
    return "\n".join(lines).strip() + "\n"


def write_code(prompt, folder, filename):
    import re
    if not folder or not filename:
        raise ValueError("folder and filename are required")
    os.makedirs(folder, exist_ok=True)
    target = os.path.realpath(os.path.join(folder, filename))
    root = os.path.realpath(folder)
    if not target.startswith(root + os.sep):
        raise ValueError("filename escapes folder")
    instruction = ("Return only the complete file contents for `" + filename +
                   "` inside a single fenced code block. No explanation.\n\n" + prompt)
    text = call_gemini(instruction)
    code = _extract_code(text)
    with open(target, "w") as fh:
        fh.write(code)
    return f"Wrote {len(code)} bytes to {target}\n\n{code[:2000]}"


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
            }, {
                "name": "gemini_code",
                "description": "Ask Gemini for code and write the result to a file.",
                "inputSchema": {"type": "object", "properties": {
                    "prompt": {"type": "string"},
                    "folder": {"type": "string"},
                    "filename": {"type": "string"}},
                    "required": ["prompt", "folder", "filename"]},
            }]}})
        elif method == "tools/call":
            params = msg.get("params", {})
            name = params.get("name")
            args = params.get("arguments") or {}
            if name == "gemini_ask":
                try:
                    text = call_gemini(args.get("prompt", ""))
                    send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}]}})
                except Exception as e:
                    send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}})
            elif name == "gemini_code":
                try:
                    text = write_code(args.get("prompt", ""), args.get("folder", ""), args.get("filename", ""))
                    send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}]}})
                except Exception as e:
                    send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}})
            else:
                send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": "unknown tool"}], "isError": True}})
        elif mid is not None:
            send({"jsonrpc": "2.0", "id": mid, "result": {}})


if __name__ == "__main__":
    main()
