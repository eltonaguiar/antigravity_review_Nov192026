#!/usr/bin/env python3
"""Render-time gate: fail closed, not just in CI.

A required check can be bypassed by an admin merge, so the same rule is enforced when a page is
built. Exit codes: 0 = clean, 1 = blocked, 2 = cannot evaluate (missing/unreadable inputs).

Rules:
  1. any P0 check in docs/action_status.json that is FAIL blocks the build
  2. thresholds must exist and not be older than the status they judge
  3. a strategy row advertised as CANDIDATE or PROVEN must appear in the DSR survivor set at the
     published trial counts; otherwise the page is advertising something the audit rejects
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()

def blocking_tasks(status):
    return [c for c in status.get("checks", [])
            if str(c.get("priority", "")).upper() == "P0" and str(c.get("state", "")).upper() == "FAIL"]

def survivors(dsr, min_n=296):
    """Strategies that clear DSR at one of the published trial counts."""
    out = set()
    for r in dsr.get("rows", []):
        table = r.get("dsr_at_each_N") or {}
        for N, v in table.items():
            if int(N) >= min_n and v is not None and v >= 0.95:
                out.add(r.get("strategy_id"))
    return out

def condition_breakdown(strategies, dsr, registry):
    """Expose the three conditions separately, so a failure names WHICH one failed.

    The review that prompted this: a page claimed a row was a "non-DSR survivor at N>=296" while the
    gate refused it, because eligibility (DSR), trial-count provenance (is N reconciled?) and rendering
    were fused into one verdict. They are different checks and a reader must see which one failed.
    """
    subs = set()
    for r in (dsr or {}).get("rows", []):
        for N, v in (r.get("dsr_at_each_N") or {}).items():
            if int(N) >= 296 and v is not None and v >= 0.95:
                subs.add(r.get("strategy_id"))
    n_ok = bool((registry or {}).get("n_enumerated")) and bool((registry or {}).get("trials_reported"))
    out = []
    for r in (strategies or {}).get("rows", []):
        label = str(r.get("status", "")).upper()
        if label not in {"CANDIDATE", "PROVEN", "FORWARD"}:
            continue
        out.append({"id": r.get("id"),
                    "dsr_eligible": r.get("id") in subs,
                    "trial_count_reconciled": n_ok,
                    "advertised": True})
    return out


def advertised(rows):
    keep = {"CANDIDATE", "PROVEN", "FORWARD"}
    return [r.get("id") for r in rows if str(r.get("status", "")).upper() in keep]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", default=os.path.join(DOCS, "action_status.json"))
    ap.add_argument("--thresholds", default=os.path.join(DOCS, "gate_thresholds.json"))
    ap.add_argument("--strategies", default=os.path.join(DOCS, "strategies.json"))
    ap.add_argument("--dsr", default=os.path.join(DOCS, "dsr_sensitivity.json"))
    ap.add_argument("--stamp", action="store_true")
    ap.add_argument("--allow-fail", action="store_true", help="report but exit 0 (dry runs only)")
    a = ap.parse_args()

    for p in (a.status, a.thresholds):
        if not os.path.exists(p):
            print("BLOCKED: missing %s" % p)
            return 2
    status, thr = load(a.status), load(a.thresholds)
    reasons = []

    blocked = blocking_tasks(status)
    for c in blocked:
        reasons.append("P0 %s is FAIL: %s" % (c.get("id"), str(c.get("evidence"))[:120]))

    st_mtime = os.path.getmtime(a.status)
    th_mtime = os.path.getmtime(a.thresholds)
    if th_mtime < st_mtime - 1:
        reasons.append("thresholds are older than the status they judge")

    if os.path.exists(a.strategies) and os.path.exists(a.dsr):
        ok = survivors(load(a.dsr))
        rows_all = (load(a.strategies) or {}).get("rows") or []
        reg = load(os.path.join(DOCS, "trial_registry_summary.json")) if os.path.exists(os.path.join(DOCS, "trial_registry_summary.json")) else {}
        breakdown = condition_breakdown({"rows": rows_all}, load(a.dsr), reg)
        for b in breakdown:
            if not b["dsr_eligible"]:
                reasons.append("%s: advertised but fails DSR eligibility at N>=296" % b["id"])
            elif not b["trial_count_reconciled"]:
                reasons.append("%s: DSR eligible but the trial count is not reconciled (N provenance missing)" % b["id"])

    stamp = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "status": "BLOCKED" if reasons else "CLEAN",
        "summary": status.get("summary"),
        "blocking": [c.get("id") for c in blocked],
        "conditions": {"dsr_eligible": sum(1 for b in breakdown if b["dsr_eligible"]),
                       "trial_count_reconciled": any(b["trial_count_reconciled"] for b in breakdown) if breakdown else None,
                       "advertised_rows": len(breakdown)},
        "reasons": reasons,
        "thresholds_sha256": sha256(a.thresholds),
        "status_sha256": sha256(a.status),
        "thresholds_frozen_at": thr.get("frozen_at"),
    }
    if a.stamp:
        out = os.path.join(DOCS, "gate_stamp.json")
        json.dump(stamp, open(out, "w", encoding="utf-8"), indent=2)
        print("wrote", out)

    if reasons:
        print("BLOCKED (%d reasons)" % len(reasons))
        for r in reasons:
            print("  -", r)
        return 0 if a.allow_fail else 1
    print("CLEAN: no P0 failures, thresholds current, no unsupported CANDIDATE/PROVEN rows")
    return 0

if __name__ == "__main__":
    sys.exit(main())
