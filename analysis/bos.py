"""Minimal MCP client for BrowserOS neo, so calls from execute_code are one-liners."""
import json
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:9010/mcp"
_SID = {"v": None}
_RID = {"v": 10}


def _rpc(method, params=None):
    _RID["v"] += 1
    body = {"jsonrpc": "2.0", "id": _RID["v"], "method": method}
    if params is not None:
        body["params"] = params
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if _SID["v"]:
        h["Mcp-Session-Id"] = _SID["v"]
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers=h)
    try:
        r = urllib.request.urlopen(req, timeout=180)
        _SID["v"] = _SID["v"] or r.headers.get("Mcp-Session-Id")
        return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.read().decode("utf-8", "replace")


def _parse(raw):
    if "data:" in raw:
        raw = "".join(l[5:].strip() for l in raw.splitlines() if l.startswith("data:"))
    return json.loads(raw)


def init():
    _parse(_rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "hermes", "version": "1"}}))
    return _SID["v"]


def call(tool, args=None):
    d = _parse(_rpc("tools/call", {"name": tool, "arguments": args or {}}))
    r = d.get("result") or {}
    c = r.get("content")
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c)
    if c is not None:
        return str(c)
    return json.dumps(d)[:4000]


def tabs():
    return call("tabs")


def new_tab(url, group=None):
    a = {"action": "new", "url": url}
    if group:
        a["groupId"] = group
    return call("tabs", a)


def read(page, fmt="markdown", viewport_only=False):
    return call("read", {"page": page, "format": fmt, "viewportOnly": viewport_only})


def snap(page, mode="compact"):
    return call("snapshot", {"page": page, "mode": mode})


def fill(page, ref, value):
    return call("act", {"page": page, "kind": "fill", "ref": ref, "value": value})


def press(page, key, ref=None):
    a = {"page": page, "kind": "press", "key": key}
    if ref:
        a["ref"] = ref
    return call("act", a)


def click(page, ref):
    return call("act", {"page": page, "kind": "click", "ref": ref})


def wait_text(page, text, timeout=120000):
    return call("wait", {"page": page, "for": "text", "value": text, "timeout": timeout})


def pause(page, ms=3000):
    return call("wait", {"page": page, "for": "time", "value": ms})


def js(page, code):
    return call("evaluate_in_page", {"page": page, "code": code, "timeout": 25000})
