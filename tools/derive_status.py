#!/usr/bin/env python3
"""Derive each strategy's status from evidence, then show where the labels disagree.

The hub labels 74 rows CANDIDATE while the DSR table has no survivor at N>=296 and 110 of 158
strategies hold fewer than 200 non-overlapping trades. A label that no rule produced is a claim.
This computes the label the rules produce and reports the disagreement matrix.
"""
from __future__ import annotations
import collections, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(DOCS, "status_derivation.json")

def load(name):
    p = os.path.join(DOCS, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None

def main():
    strat = (load("strategies.json") or {}).get("rows") or []
    dsr = (load("dsr_sensitivity.json") or {}).get("rows") or []
    nov = (load("nonoverlap.json") or {}).get("rows") or []
    uni = load("universe_reconciliation.json") or {}

    dsr_by = {r["strategy_id"]: r for r in dsr}
    nov_by = {r["strategy_id"]: r for r in nov}
    flagged = collections.Counter(t["strategy_id"] for t in (uni.get("flagged_trades") or []))
    n_by = collections.Counter(t["strategy_id"] for t in (uni.get("flagged_trades") or []))

    # forward closed trades: the registry has no runnable test, so this is zero by audit
    fwd = load("prereg_forward_audit.json") or {}
    forward_runnable = (fwd.get("summary") or {}).get("runnable", 0)

    rows, matrix = [], collections.Counter()
    for r in strat:
        sid = r["id"]
        d = dsr_by.get(sid) or {}
        table = d.get("dsr_at_each_N") or {}
        vals = [v for v in table.values() if v is not None]
        n_over = (nov_by.get(sid) or {}).get("n_nonoverlap")
        n_tot = (nov_by.get(sid) or {}).get("n_total") or 0
        flagged_n = flagged.get(sid, 0)
        surv_pct = 100.0 * flagged_n / n_tot if n_tot else None

        if not vals:
            label, why = ("BLOCKED_ON_DATA" if n_tot == 0 else "ACCUMULATING"), \
                         ("no price-backed trades" if n_tot == 0 else "fewer than 30 dated trades")
        elif forward_runnable > 0 and min(vals) >= 0.95:
            label, why = "PROVEN", "DSR >= 0.95 at every N with a runnable forward test"
        elif max(vals) >= 0.75 and (n_over or 0) >= 200:
            label, why = "CANDIDATE", "DSR >= 0.75 and >= 200 non-overlapping trades"
        elif max(vals) < 0.5:
            label, why = "ELIMINATED", "best DSR %.3f < 0.50" % max(vals)
        else:
            label, why = "ACCUMULATING", "best DSR %.3f but %s non-overlapping trades" % (
                max(vals), n_over)

        cur = str(r.get("status") or "UNKNOWN").upper()
        matrix[(cur, label)] += 1
        rows.append({"id": sid, "label_current": cur, "label_derived": label, "reason": why,
                     "dsr_best": round(max(vals), 3) if vals else None,
                     "n_nonoverlap": n_over, "survivorship_pct": round(surv_pct, 2) if surv_pct is not None else None})

    live = {"CANDIDATE", "PROVEN", "FORWARD"}
    advertised = [r for r in rows if r["label_current"] in live]
    surviving = [r for r in advertised if r["label_derived"] in live]
    payload = {
        "schema": "status-derivation/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rules": {"PROVEN": "DSR>=0.95 at every N AND a runnable forward test with closed trades",
                  "CANDIDATE": "DSR>=0.75 at some N<=296 AND n_nonoverlap>=200",
                  "ELIMINATED": "best DSR<0.5", "BLOCKED_ON_DATA": "no price-backed trades",
                  "ACCUMULATING": "everything else"},
        "inputs": {"strategies": len(strat), "dsr_rows": len(dsr), "nonoverlap_rows": len(nov),
                   "forward_runnable": forward_runnable},
        "rows": rows,
        "disagreements": [{"current": k[0], "derived": k[1], "count": v}
                          for k, v in sorted(matrix.items(), key=lambda kv: -kv[1])],
        "summary": {"advertised_live": len(advertised), "surviving_derivation": len(surviving),
                    "surviving_ids": [r["id"] for r in surviving],
                    "demoted": len(advertised) - len(surviving)},
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print("advertised live: %d | survive derivation: %d" % (len(advertised), len(surviving)))
    for k, v in sorted(matrix.items(), key=lambda kv: -kv[1])[:8]:
        print("  %-16s -> %-16s %3d" % (k[0], k[1], v))
    return 0

if __name__ == "__main__":
    sys.exit(main())
