#!/usr/bin/env python3
"""Send a bounded prompt into an EXISTING Hermes chat via ACP, with a HARD deadline.

Verified 2026-12-07: `hermes acp` + session/resume + session/prompt appends a real turn
to the target session. The HTTP route (X-Hermes-Session-Id) returns 409 permission_denied.

A blocked readline() ignores a wall-clock deadline, so the reader runs in its own thread
and the main thread enforces the timeout - otherwise a long agent turn hangs the caller
forever (observed: 240 s inner "deadline" still blocked past 300 s).

Usage:
    python tools/acp_checkin.py --session <full-id> --prompt "..." [--timeout 180] [--json]
Exit 0 end_turn, 2 timeout, 1 protocol/other error.
"""
import argparse, json, queue, subprocess, sys, threading, time


def _reader(proc, q):
    try:
        for line in proc.stdout:
            q.put(line.strip())
    finally:
        q.put(None)


def call(proc, q, obj, want_id, deadline):
    proc.stdin.write(json.dumps(obj) + "\n")
    proc.stdin.flush()
    events = []
    while time.time() < deadline:
        remaining = max(0.1, deadline - time.time())
        try:
            line = q.get(timeout=remaining)
        except queue.Empty:
            return False, events
        if line is None:
            return False, events
        events.append(line)
        try:
            o = json.loads(line)
        except Exception:
            continue
        if o.get("id") == want_id:
            return True, events
    return False, events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--cwd", default=r"C:\Users\zerou")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    import os as _os
    env = dict(_os.environ)
    env.pop("PYTHONPATH", None); env.pop("PYTHONHOME", None)
    proc = subprocess.Popen(["hermes", "acp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, bufsize=1, env=env)
    q = queue.Queue()
    threading.Thread(target=_reader, args=(proc, q), daemon=True).start()
    try:
        ok, _ = call(proc, q, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": 1}}, 1, time.time() + 60)
        if not ok:
            print("ERROR: no initialize response"); return 1
        ok, ev = call(proc, q, {"jsonrpc": "2.0", "id": 2, "method": "session/resume",
                                "params": {"sessionId": a.session, "cwd": a.cwd, "mcpServers": []}},
                      2, time.time() + 60)
        if not ok:
            print("ERROR: session/resume: " + (ev[-1][:300] if ev else "no response")); return 1
        if ev and '"error"' in ev[-1]:
            print("ERROR: session/resume: " + ev[-1][:300]); return 1

        ok, ev = call(proc, q, {"jsonrpc": "2.0", "id": 3, "method": "session/prompt",
                                "params": {"sessionId": a.session,
                                           "prompt": [{"type": "text", "text": a.prompt}]}},
                      3, time.time() + a.timeout)
        texts = []
        for line in ev:
            try:
                o = json.loads(line)
            except Exception:
                continue
            upd = (o.get("params") or {}).get("update") or {}
            c = upd.get("content")
            # content can be a single part dict OR a list of parts (multi-block replies
            # crash a naive c.get() - observed AttributeError on a real check-in)
            parts = c if isinstance(c, list) else ([c] if isinstance(c, dict) else [])
            for part in parts:
                if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                    texts.append(part["text"])
            if o.get("id") == 3 and o.get("result"):
                res = o["result"]
                out = {"session": a.session, "stop_reason": res.get("stopReason"),
                       "usage": res.get("usage"), "reply": "".join(texts)[:800],
                       "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                print(json.dumps(out, indent=1) if a.json else (out["reply"] or "(no text)"))
                return 0 if res.get("stopReason") == "end_turn" else 1
        print(json.dumps({"session": a.session, "error": "timeout", "events": len(ev),
                          "partial": "".join(texts)[:400],
                          "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=1) if a.json
              else "TIMEOUT after %ds (%d events)" % (a.timeout, len(ev)))
        return 2
    finally:
        try:
            proc.kill()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
