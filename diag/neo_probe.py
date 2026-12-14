"""Find the handshake neo accepts: which protocol version, which Accept header, which path."""
import json
import urllib.error
import urllib.request

BASES = ["http://127.0.0.1:9010/mcp", "http://127.0.0.1:9010/", "http://127.0.0.1:9010/sse"]
VERSIONS = ["2026-07-28", "2025-06-18", "2025-03-26", "2024-11-05", ""]


def post(url, body, accept):
    h = {"Content-Type": "application/json", "Accept": accept}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.headers.get("mcp-session-id"), r.read().decode()[:300]
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("mcp-session-id"), e.read().decode()[:300]
    except Exception as e:
        return type(e).__name__, None, str(e)[:200]


for base in BASES:
    for ver in VERSIONS:
        p = {"capabilities": {}, "clientInfo": {"name": "buffy-probe", "version": "1"}}
        if ver:
            p["protocolVersion"] = ver
        st, sid, body = post(base, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                    "params": p}, "application/json, text/event-stream")
        print(f"{base:32s} v={ver or '-':12s} -> {st} sid={sid} {body[:160]!r}")
        if st == 200:
            raise SystemExit(0)
print("no handshake accepted")
