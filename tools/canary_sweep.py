#!/usr/bin/env python3
"""Canary sweep: does any pruned platform's key start serving again?

After a paper-capacity prune, each dead platform keeps exactly one enabled row.
This sweep re-tests those canaries and alerts when one flips to serving, because
that flip is the only cheap signal that an account was funded, credited or
un-suspended.

State lives in a JSON file so the sweep can tell a *change* from a steady state:
the first run records a baseline, later runs only alert on a transition. Alerts
go to stdout, to the state file, and optionally to COMS (retained note plus a
short pointer), using the project's verified publisher.

Usage:
    python tools/canary_sweep.py                        # baseline or delta, one pass
    python tools/canary_sweep.py --coms                 # also publish on change
    python tools/canary_sweep.py --platforms nara,onomeo --state diag/canary_state.json
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
DB = r"file:C:\Users\zerou\AppData\Roaming\FreeLLMAPI\freeapi.db?mode=ro"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_STATE = os.path.join(ROOT, "diag", "canary_state.json")
DEFAULT_PLATFORMS = "apinex,nara,onomeo,cerebras,ollama,experiential"


def call(path: str, payload=None, token: str | None = None, method: str | None = None, timeout: int = 90):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(ROUTER + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(8000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(600)
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200].encode()


def load_state(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001 - absent or corrupt both mean "no baseline"
        return {"schema": "canary-state/v1", "platforms": {}}


def publish_comms(lines: str) -> str:
    """Publish through the verified publisher; never raise on COMS trouble."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    note = os.path.join(ROOT, "diag", f"coms_canary_alert_{stamp}.txt")
    with open(note, "w", encoding="utf-8") as f:
        f.write(lines)
    topic = f"notes/2026-12-07/buffy-canary-alert-{stamp}"
    pub = os.path.join(ROOT, "diag", "coms_pub_note.py")
    try:
        out = subprocess.run(
            [sys.executable, pub, "--topic", topic, "--file", note, "--ptr", "buffy-canary"],
            capture_output=True, text=True, timeout=180, cwd=ROOT,
        )
        tail = (out.stdout or "").strip().splitlines()[-1:] or ["(no output)"]
        return f"{topic} :: {tail[0]}"
    except Exception as e:  # noqa: BLE001
        return f"publish failed: {type(e).__name__}: {e}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platforms", default=DEFAULT_PLATFORMS)
    ap.add_argument("--state", default=DEFAULT_STATE)
    ap.add_argument("--coms", action="store_true", help="publish a COMS note when a canary flips")
    ap.add_argument("--report", help="write the sweep result here")
    args = ap.parse_args()

    status, body = call("/api/auth/desktop-session", {})
    if status != 200:
        print(f"router session failed: HTTP {status}", file=sys.stderr)
        return 2
    token = json.loads(body)["token"]

    con = sqlite3.connect(DB, uri=True)
    state = load_state(args.state)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    transitions, sweep = [], {}

    for platform in [p.strip() for p in args.platforms.split(",") if p.strip()]:
        row = con.execute(
            "select id, model_id from models where platform=? and enabled=1 order by id limit 1",
            (platform,),
        ).fetchone()
        if not row:
            sweep[platform] = {"canary": None, "note": "no enabled row to canary"}
            print(f"{platform:13s} (no enabled row)")
            continue
        mid, model = row
        st, payload = call(f"/api/models/{mid}/test", {}, token, "POST")
        try:
            d = json.loads(payload)
        except Exception:  # noqa: BLE001
            d = {}
        serving = bool(d.get("success"))
        err = str(d.get("error") or "")[:90]
        prev = state["platforms"].get(platform, {})
        prev_serving = prev.get("serving")
        sweep[platform] = {
            "canary": [mid, model],
            "serving": serving,
            "latency_ms": d.get("latencyMs"),
            "error": err,
            "checked_at": now,
        }
        flip = prev_serving is False and serving
        print(
            f"{platform:13s} {mid:5d} {model:34s} {'SERVES' if serving else 'fails':6s} "
            f"{str(d.get('latencyMs')):>6s}ms {err[:44]}"
            + ("   <== TRANSITION: was failing" if flip else "")
        )
        if flip:
            transitions.append((platform, mid, model, d.get("latencyMs"), err))
        state["platforms"][platform] = {
            "canary": [mid, model],
            "serving": serving,
            "checked_at": now,
            "latency_ms": d.get("latencyMs"),
        }

    changed = [k for k, v in state["platforms"].items() if v.get("serving")]
    state["last_sweep_at"] = now

    if transitions:
        lines = [f"CANARY ALERT — {len(transitions)} pruned platform(s) started serving", ""]
        for platform, mid, model, latency, err in transitions:
            lines.append(f"  {platform}: row {mid} {model} now 200 in {latency} ms")
        lines += [
            "",
            "Meaning: the account behind that platform was funded, credited or un-suspended since the",
            "prune. Re-enable rows one at a time with tools/prune_paper_capacity.py's inverse (PATCH",
            '{"enabled": true}) and verify each with POST /api/models/{id}/test before trusting it.',
            "",
            f"sweep at {now}; this is automation, not a human reading it — verify before acting.",
        ]
        text = "\n".join(lines)
        print("\n" + text)
        if args.coms:
            print("\nCOMS:", publish_comms(text))
        state["alerts"] = state.get("alerts", [])[-19:] + [
            {"at": now, "platforms": [t[0] for t in transitions]}
        ]

    with open(args.state, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)

    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump({"schema": "canary-sweep/v1", "at": now, "sweep": sweep, "transitions": transitions}, f, indent=1)

    print(f"\n{sum(1 for v in sweep.values() if v.get('serving'))}/{len(sweep)} canaries serving; "
          f"{len(transitions)} transition(s); state -> {args.state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
