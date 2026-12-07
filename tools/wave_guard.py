#!/usr/bin/env python3
"""Fail a dispatch wave BEFORE it is sent, if the routes cannot support it.

`delegation.max_concurrent_children` is a Hermes ceiling on how many children you may ask for. It knows
nothing about whether the fleet can serve them: ten model names on one relay key is one key, and a wave
that over-subscribes writes one cooldown row per model on that key when the key answers 402.

Measured 2026-12-07: a naive 10-child wave wrote 891 rows (key126 333, key117 145, key137 136, key125 135,
key109 88) even with the 10-minute ceiling in place, because the ceiling shortens duration, not breadth.
A 2-child wave sized to the pacer's assign list wrote 1.

Usage:  python tools/wave_guard.py --routes paid,fr-luna,fr-nv --need 3
Exit 0 = safe to dispatch exactly these routes. Exit 1 = refuse, with the reason.
"""
from __future__ import annotations
import argparse, json, subprocess, sys, os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--routes", required=True)
    ap.add_argument("--need", type=int, default=0,
                    help="how many children you intend to spawn (default: the number of routes given)")
    ap.add_argument("--force", action="store_true",
                    help="probe routes with recent out_of_credits/forbidden attempts (forwarded to the pacer)")
    ap.add_argument("--no-probe", action="store_true",
                    help="plan from cooldown/attempt history only; never touches the router")
    ap.add_argument("--max-concurrent", type=int, default=6,
                    help="wave ceiling passed through to the pacer; set to delegation.max_concurrent_children")
    ap.add_argument("--allow-dropped", action="store_true",
                    help="permit dispatching a subset of the routes given")
    a = ap.parse_args()
    py = sys.executable
    out = subprocess.run([py, os.path.join(REPO, "tools", "dispatch_pacer.py"),
                          "--routes", a.routes, "--need", str(a.need or 0),
                          "--max-concurrent", str(a.max_concurrent)]
                         + (["--no-probe"] if a.no_probe else [])
                         + (["--force"] if a.force else []),
                         capture_output=True, text=True, timeout=900)
    blob = out.stdout[out.stdout.rfind("\n{"):].strip() or out.stdout[out.stdout.find("{"):]
    try:
        plan = json.loads(blob)
    except ValueError:
        print("wave_guard: pacer produced no plan; refusing\n" + out.stdout[-400:] + out.stderr[-400:])
        return 1
    requested = [r.strip() for r in a.routes.split(",") if r.strip()]
    if not isinstance(plan.get("assign"), list):
        print("wave_guard: plan has no assign list; refusing")
        return 1
    approved = [x["route"] for x in plan["assign"]]
    dropped = [r for r in requested if r not in approved]
    need = a.need or len(requested)
    print("requested %d | approved %d | domains %d | wave_size %d"
          % (len(requested), len(approved), plan["distinct_quota_domains"], plan["wave_size"]))
    if dropped:
        print("NOT APPROVED: " + ", ".join(dropped))
    if plan.get("shared_quota_domains"):
        print("shared quota domains: " + json.dumps(plan["shared_quota_domains"]))
    if not approved:
        print("REFUSE: no assignable backend - do not dispatch")
        return 1
    if len(approved) < need:
        print("REFUSE: only %d backends can serve %d tasks - stage the wave" % (len(approved), need))
        return 1
    if dropped and not a.allow_dropped:
        print("REFUSE: %d requested route(s) not approved; pass --allow-dropped to dispatch the subset"
              % len(dropped))
        return 1
    print("OK: dispatch exactly: " + ",".join(approved))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
