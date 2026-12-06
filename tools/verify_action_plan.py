#!/usr/bin/env python3
"""Verify the 14-task action plan against artifacts on disk.

Each check answers one question with the artifact it names; nothing is inferred.
Exit 0 = report only; --strict exits 1 if any check FAILs (MANUAL never fails).
    python tools/verify_action_plan.py [--strict]
"""
from __future__ import annotations
import argparse, datetime, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
EDGE = os.path.join(os.path.dirname(ROOT), "diag", "edge")

def jload(rel):
    p = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None

def text(rel):
    p = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8", errors="ignore") as fh:
        return fh.read()

def check_T1():
    d = jload("docs/forward_progress.json")
    if not d:
        return False, "docs/forward_progress.json missing"
    gen = d.get("generated_at") or ""
    fresh = False
    try:
        ts = datetime.datetime.fromisoformat(gen.replace("Z", "+00:00"))
        fresh = (datetime.datetime.now(datetime.timezone.utc) - ts).total_seconds() < 86400
    except Exception:
        pass
    closed = sum(1 for t in d.get("tests", []) if (t.get("realized") or {}).get("n"))
    return (fresh and closed > 0), f"fresh={fresh} closed_tests={closed}"

def check_T2():
    p = os.path.join(EDGE, "round_runner.py")
    if not os.path.exists(p):
        return None, "round_runner.py not found at %s" % p
    t = open(p, encoding="utf-8", errors="ignore").read()
    bad = "out[:MAX_VARIANTS]" in t
    return (not bad), "truncation_present=%s" % bad

def check_T3():
    d = jload("docs/ledger_reconciliation.json")
    if not d:
        return False, "docs/ledger_reconciliation.json missing"
    r = d.get("rows", {})
    ok = r.get("undated") == 0 and r.get("duplicates") == 0
    return ok, "undated=%s duplicates=%s" % (r.get("undated"), r.get("duplicates"))

def check_T4():
    d = jload("docs/ledger_reconciliation.json")
    if not d:
        return False, "missing reconciliation"
    w = (d.get("price_reconciliation") or {}).get("within_pct")
    return (w or 0) >= 80, "within_25bps_pct=%s" % w

def check_T5():
    p = os.path.join(DOCS, "trial_registry.jsonl")
    if not os.path.exists(p):
        return False, "docs/trial_registry.jsonl missing"
    rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    prev = ""
    for r in rows:
        if r.get("prev_hash") != prev:
            return False, "hash chain broken at %s" % r.get("id")
        prev = r.get("hash", "")
    return len(rows) > 0, "rows=%d chain=ok" % len(rows)

def check_T6():
    d = jload("docs/dsr_sensitivity.json")
    if not d:
        return False, "docs/dsr_sensitivity.json missing"
    ns = d.get("n_values") or d.get("N_values")
    return bool(ns), "n_values=%s" % (ns if ns else "none")

def check_T7():
    d = jload("docs/strategies.json") or {}
    rows = d.get("rows") or []
    if not rows:
        return False, "no rows"
    has = "n_nonoverlap" in rows[0]
    return has, "first_row_has_n_nonoverlap=%s" % has

def check_T8():
    return os.path.exists(os.path.join(DOCS, "regime_table.json")), "docs/regime_table.json present=%s" % os.path.exists(os.path.join(DOCS, "regime_table.json"))

def check_T9():
    hits = []
    for p in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
        if ".git" in p or os.path.basename(p) == "verify_action_plan.py":
            continue
        try:
            if "OVERFIT_DISQUALIFIED" in open(p, encoding="utf-8", errors="ignore").read():
                hits.append(os.path.relpath(p, ROOT))
        except OSError:
            pass
    return bool(hits), "files=%s" % (hits[:3] or "none")

def check_T10():
    hits = []
    for p in glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")):
        t = open(p, encoding="utf-8", errors="ignore").read()
        if "ledger_reconcile" in t and "--strict" in t:
            hits.append(os.path.basename(p))
    return bool(hits), "workflows=%s" % (hits or "none")

def check_T11():
    a = os.path.exists(os.path.join(DOCS, "readiness.json"))
    b = os.path.exists(os.path.join(DOCS, "quality_picks.json")) or os.path.exists(os.path.join(DOCS, "scorecards_final.json"))
    return (a and b), "readiness_json=%s quality_json=%s" % (a, b)

def check_T12():
    return None, "manual: hub status must derive from registry (no derivation artifact yet)"

def check_T13():
    d = os.path.join(DOCS, "universe_snapshots")
    n = len(os.listdir(d)) if os.path.isdir(d) else 0
    return n > 0, "snapshot_files=%d" % n

def check_T14():
    return os.path.exists(os.path.join(ROOT, "tools", "execution_sim.py")), "tools/execution_sim.py present=%s" % os.path.exists(os.path.join(ROOT, "tools", "execution_sim.py"))

CHECKS = {k.replace("check_", ""): v for k, v in list(globals().items()) if k.startswith("check_")}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", default="docs/action_status.json")
    args = ap.parse_args()
    plan = json.load(open(os.path.join(DOCS, "action_plan.json"), encoding="utf-8"))
    out = []
    print("%-4s %-7s %-6s %s" % ("ID", "PRI", "STATE", "EVIDENCE"))
    print("-" * 78)
    for t in plan["tasks"]:
        fn = CHECKS.get(t["id"])
        ok, ev = (None, "no check implemented") if fn is None else fn()
        state = "MANUAL" if ok is None else ("PASS" if ok else "FAIL")
        out.append({"id": t["id"], "priority": t["priority"], "state": state, "evidence": ev})
        print("%-4s %-7s %-6s %s" % (t["id"], t["priority"], state, ev[:80]))
    fails = sum(1 for o in out if o["state"] == "FAIL")
    passes = sum(1 for o in out if o["state"] == "PASS")
    manual = sum(1 for o in out if o["state"] == "MANUAL")
    print("-" * 78)
    print("PASS %d | FAIL %d | MANUAL %d" % (passes, fails, manual))
    if args.json:
        json.dump({"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                   "summary": {"pass": passes, "fail": fails, "manual": manual}, "checks": out},
                  open(os.path.join(ROOT, args.json), "w", encoding="utf-8"), indent=1)
        print("wrote", args.json)
    return 1 if (args.strict and fails) else 0

if __name__ == "__main__":
    sys.exit(main())
