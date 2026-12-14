"""Drive BrowserOS neo (MCP on 127.0.0.1:9010) for research, from stdlib only.

Rules this follows (learned from the neo skill):
  * `initialize` returns `mcp-session-id` in a RESPONSE HEADER; echo it on every later call.
  * Bodies are SSE lines (`data: {...}`), not plain JSON.
  * Most tools need a `page` id from tabs {"action":"list"}.

    python diag/neo_research.py --list
    python diag/neo_research.py --go "https://example.com" --read
    python diag/neo_research.py --go "<url>" --save cl2_f.json      # POST the body to diag/sink.py
    python diag/neo_research.py --page 7 --js "return document.body.innerText.length"

Nothing here writes to a remote site. Read-only by design.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:9010/mcp"


_ID = [0]


def rpc(method, params=None, sid=None, timeout=180, notify=False):
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:                      # a request needs an id; a notification must not have one
        _ID[0] += 1
        body["id"] = _ID[0]
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        h["mcp-session-id"] = sid
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode()
            new_sid = r.headers.get("mcp-session-id")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} -> HTTP {e.code}: {e.read().decode()[:300]}") from None
    msgs = [json.loads(line[5:]) for line in raw.splitlines()
            if line.startswith("data:") and line[5:].strip()]
    return msgs, new_sid


class Neo:
    def __init__(self):
        self.sid = None
        msgs, sid = rpc("initialize", {"protocolVersion": "2026-07-28", "capabilities": {},
                                       "clientInfo": {"name": "buffy-research", "version": "1"}})
        self.sid = sid
        rpc("notifications/initialized", {}, sid, notify=True)

    def call(self, tool, args=None):
        msgs, _ = rpc("tools/call", {"name": tool, "arguments": args or {}}, self.sid)
        for m in msgs:
            if "error" in m:
                raise RuntimeError(f"{tool}: {m['error']}")
            if "result" in m:
                res = m["result"]
                return res.get("structuredContent") or res
        return None

    def pages(self):
        return self.call("tabs", {"action": "list"})

    def new(self, url=None):
        args = {"action": "new"}
        if url:
            args["url"] = url
        return self.call("tabs", args)

    def read(self, page):
        return self.call("read", {"page": page})

    def js(self, page, code):
        return self.call("evaluate_in_page", {"page": page, "code": code})


def _text(obj) -> str:
    if obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        for k in ("text", "content", "markdown", "result"):
            if k in obj:
                v = obj[k]
                return v if isinstance(v, str) else _text(v)
        return json.dumps(obj)[:4000]
    if isinstance(obj, list):
        return "\n".join(_text(x) for x in obj)
    return str(obj)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--go")
    ap.add_argument("--page", type=int)
    ap.add_argument("--read", action="store_true")
    ap.add_argument("--js")
    ap.add_argument("--save", help="POST the body of the page to diag/sink.py under this name")
    ap.add_argument("--chars", type=int, default=2500)
    a = ap.parse_args()

    n = Neo()
    if a.list:
        print(json.dumps(n.pages(), indent=1)[:3000])
        return 0

    page = a.page
    if a.go:
        res = n.new(a.go)
        print("open:", json.dumps(res)[:220] if not isinstance(res, str) else res[:220])
        if isinstance(res, dict) and res.get("page"):
            page = int(res["page"])
        if page is None:                      # never scan the text: contentLength steals the number
            pages = n.pages() or {}
            pgs = pages.get("pages") if isinstance(pages, dict) else None
            if pgs:
                page = max(p["page"] for p in pgs)
    if page is None:
        print("no page id; use --list")
        return 2

    if a.js:
        print(_text(n.js(page, a.js)))
    if a.read:
        print(_text(n.read(page))[:a.chars])
    if a.save:
        code = ("const b = document.body.innerText; "
                "const r = await fetch('http://127.0.0.1:9077/save?name=%s', "
                "{method:'POST', body: b}); return JSON.stringify({status: r.status, n: b.length});"
                % a.save)
        print("save:", _text(n.js(page, code)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
