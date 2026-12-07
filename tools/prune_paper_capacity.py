#!/usr/bin/env python3
"""Prune enabled model rows that provably cannot serve (paper capacity).

An enabled row that answers 402/404/400-"model not available" on every call is
not capacity: it costs an upstream attempt, a cooldown write and latency on
every dispatch that walks it. This tool tests each enabled row on the given
platforms and leaves exactly one canary enabled per dead platform, so a funded
key is still detected the moment it starts serving, while the rest of the
doomed attempts disappear.

Safety rules, in order:
  * a row that serves is never touched;
  * a row that times out or returns 429/5xx is left alone (transient, not proof);
  * only 402 / 404 / 410 / 400-"model not available"/401 are prunable;
  * an APINex check-in 402 is excluded — it is a 15-minute wait, not a dead row;
  * one canary per platform always stays enabled;
  * the cheapest row (lowest id) is the canary, so re-enabling is predictable;
  * --apply is required for any PATCH; the default is a read-only dry run.

Usage:
    python tools/prune_paper_capacity.py                       # dry run, default platforms
    python tools/prune_paper_capacity.py --platforms nara,onomeo --apply
    python tools/prune_paper_capacity.py --include apinex --report docs/prune.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
DB = r"file:C:\Users\zerou\AppData\Roaming\FreeLLMAPI\freeapi.db?mode=ro"
DEFAULT_PLATFORMS = "apinex,nara,onomeo,cerebras,ollama,experiential"
PRUNABLE = ("out_of_credits", "not_found", "model_missing", "invalid_key")
NOT_PRUNABLE = ("checkin",)  # waiting state; pruning it would hide a recoverable account


def call(path: str, payload=None, token: str | None = None, method: str | None = None, timeout: int = 90):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(ROUTER + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(4000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(400)
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200].encode()


def classify(error: str) -> str:
    low = (error or "").lower()
    # APINex's dashboard check-in is a 402 whose text still says 402, but it is a
    # 15-minute waiting state (cooldown source='checkin'), never a dead row.
    if "check-in required" in low or "checkin required" in low:
        return "checkin"
    if "402" in low or "payment required" in low or "credit" in low or "balance" in low:
        return "out_of_credits"
    if "410" in low or "gone" in low:
        return "not_found"
    if "404" in low or "does not exist" in low or "not found" in low:
        return "not_found"
    if "not available" in low or "unavailable" in low or "no site models" in low:
        return "model_missing"
    if "401" in low or "invalid api key" in low or "invalid_api_key" in low:
        return "invalid_key"
    return "other"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platforms", default=DEFAULT_PLATFORMS)
    ap.add_argument("--apply", action="store_true", help="actually disable prunable rows")
    ap.add_argument("--canary", type=int, default=1, help="enabled rows to keep per dead platform")
    ap.add_argument("--report")
    args = ap.parse_args()

    status, body = call("/api/auth/desktop-session", {})
    if status != 200:
        raise SystemExit(f"router session failed: HTTP {status}")
    token = json.loads(body)["token"]

    con = sqlite3.connect(DB, uri=True)
    summary = {}

    for platform in [p.strip() for p in args.platforms.split(",") if p.strip()]:
        rows = con.execute(
            "select id, model_id from models where platform=? and enabled=1 order by id",
            (platform,),
        ).fetchall()
        if not rows:
            print(f"\n{platform}: no enabled rows")
            summary[platform] = {"enabled": 0, "serving": 0, "pruned": 0, "kept": 0}
            continue

        print(f"\n{platform}: {len(rows)} enabled row(s)")
        serving, prunable, transient = [], [], []
        for mid, model in rows:
            st, payload = call(f"/api/models/{mid}/test", {}, token, "POST")
            try:
                d = json.loads(payload)
            except Exception:  # noqa: BLE001
                d = {}
            ok = bool(d.get("success"))
            err = str(d.get("error") or "")
            kind = classify(err)
            tag = "SERVES" if ok else kind
            print(f"  {mid:5d} {model:36s} {tag:15s} {str(d.get('latencyMs')):>6s}ms {err[:48]}")
            if ok:
                serving.append((mid, model))
            elif kind in PRUNABLE and kind not in NOT_PRUNABLE:
                prunable.append((mid, model, kind))
            else:
                transient.append((mid, model, kind))

        keep = {mid for mid, _ in serving}
        for mid, _model, _kind in prunable[: args.canary]:
            keep.add(mid)
        disable = [(mid, model, kind) for mid, model, kind in prunable if mid not in keep]

        if not prunable:
            print(f"  -> nothing prunable ({len(transient)} transient, left enabled)")
        else:
            note = "would disable" if not args.apply else "disabling"
            print(f"  -> {note} {len(disable)} row(s), keep {len(keep & {m for m, _ in rows})} enabled")
            for mid, model, kind in disable:
                if args.apply:
                    st, _ = call(f"/api/models/{mid}", {"enabled": False}, token, "PATCH")
                    print(f"     {mid} {model} ({kind}) PATCH {st} -> disabled")
                else:
                    print(f"     {mid} {model} ({kind}) [dry run]")

        summary[platform] = {
            "enabled": len(rows),
            "serving": len(serving),
            "kept_as_canary": len(keep),
            "pruned": len(disable),
            "transient_left_enabled": len(transient),
            "disabled_ids": [[mid, model, kind] for mid, model, kind in disable],
        }

    total = sum(v["pruned"] for v in summary.values())
    print(f"\n{'APPLIED' if args.apply else 'DRY RUN'}: {total} row(s) {'disabled' if args.apply else 'prunable'}")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "schema": "paper-capacity-prune/v1",
                    "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "applied": args.apply,
                    "summary": summary,
                },
                f,
                indent=1,
            )
        print(f"report -> {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
