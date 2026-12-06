#!/usr/bin/env python3
"""Build docs/strategies_quality.json: per-strategy data-quality scorecard.

Sources
-------
- docs/all_trades_canonical.json  canonical trade rows (strategy_id, entry_ts, exit_ts)
- docs/universe_reconciliation.json survivorship-risk flag ledger (SURVIVORSHIP_RISK)
- docs/readiness.json             forward registry (forward_tests[].id, forward_pace[].row_id)
                                   -> has_forward_row

Definitions
-----------
- n_trades            : number of canonical trades for the strategy
- survivorship_flagged: number of those trades flagged SURVIVORSHIP_RISK
- survivorship_pct    : 100 * flagged / n_trades
- n_nonoverlap        : greedy by exit - accept a trade only if entry_ts >=
                        previous accepted exit_ts (intervals sorted by entry)
- overlap_pct         : 100 * (n_trades - n_nonoverlap) / n_trades
- has_forward_row     : strategy_id appears in the forward registry
- quality_tier        : A when n_nonoverlap>=200 AND survivorship_pct<5
                        B when n_nonoverlap>=100
                        C otherwise
"""
from __future__ import annotations

import collections
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

CANON = os.path.join(DOCS, "all_trades_canonical.json")
RECON = os.path.join(DOCS, "universe_reconciliation.json")
READY = os.path.join(DOCS, "readiness.json")
OUT = os.path.join(DOCS, "strategies_quality.json")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def greedy_nonoverlap(intervals):
    """Greedy non-overlap count, by exit. Accept interval if
    entry >= last accepted exit."""
    intervals = sorted(intervals)          # sort by (entry, exit)
    last_exit = None
    keep = 0
    for a, b in intervals:
        if last_exit is None or a >= last_exit:
            keep += 1
            last_exit = b
    return keep


def tier_for(n_nonoverlap, survivorship_pct):
    if n_nonoverlap >= 200 and survivorship_pct < 5.0:
        return "A"
    if n_nonoverlap >= 100:
        return "B"
    return "C"


def main():
    canon = load_json(CANON)
    recon = load_json(RECON)

    trades = canon["trades"]
    flagged = recon.get("flagged_trades", [])
    # flag_counts from the reconciliation ledger itself (authoritative)
    flag_counts = collections.Counter(t["strategy_id"] for t in flagged)
    # strategies known to the reconciliation (covers strategies with 0 flags too)
    recon_strategies = set(recon.get("counts_by_strategy", {}).keys()) | set(flag_counts)

    by_strategy = collections.defaultdict(list)
    for t in trades:
        by_strategy[t["strategy_id"]].append((t["entry_ts"], t["exit_ts"]))

    all_strategies = sorted(set(by_strategy) | recon_strategies)

    # forward registry: strategy-keyed ids from readiness
    forward_ids = set()
    try:
        ready = load_json(READY)
        for t in ready.get("forward_tests", []):
            if t.get("id"):
                forward_ids.add(t["id"])
        for p in ready.get("forward_pace", []):
            if p.get("row_id"):
                forward_ids.add(p["row_id"])
    except FileNotFoundError:
        pass

    rows = []
    for sid in all_strategies:
        intervals = by_strategy.get(sid, [])
        n = len(intervals)
        flagged_n = flag_counts.get(sid, 0)
        surv_pct = 100.0 * flagged_n / n if n else 0.0
        n_nonoverlap = greedy_nonoverlap(intervals)
        overlap_pct = 100.0 * (n - n_nonoverlap) / n if n else 0.0
        has_fwd = sid in forward_ids
        tier = tier_for(n_nonoverlap, surv_pct)
        rows.append({
            "strategy_id": sid,
            "n_trades": n,
            "survivorship_flagged": flagged_n,
            "survivorship_pct": round(surv_pct, 2),
            "n_nonoverlap": n_nonoverlap,
            "overlap_pct": round(overlap_pct, 2),
            "has_forward_row": has_fwd,
            "quality_tier": tier,
        })

    rows.sort(key=lambda r: r["strategy_id"])

    tier_counts = collections.Counter(r["quality_tier"] for r in rows)

    # 10 worst rows: worst tier first (C < B < A), then fewer non-overlap,
    # then higher survivorship share, then fewer total trades.
    tier_rank = {"C": 0, "B": 1, "A": 2}
    worst = sorted(
        rows,
        key=lambda r: (
            tier_rank[r["quality_tier"]],
            r["n_nonoverlap"],
            -r["survivorship_pct"],
            r["n_trades"],
        ),
    )[:10]

    payload = {
        "schema": "strategies-quality/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "source_files": [
            "docs/all_trades_canonical.json",
            "docs/universe_reconciliation.json",
            "docs/readiness.json",
        ],
        "definitions": {
            "n_trades": "canonical trade rows for the strategy",
            "survivorship_flagged": "trades flagged SURVIVORSHIP_RISK in universe_reconciliation",
            "survivorship_pct": "100 * survivorship_flagged / n_trades",
            "n_nonoverlap": "greedy by exit: accept a trade only if entry_ts >= previous accepted exit_ts",
            "overlap_pct": "100 * (n_trades - n_nonoverlap) / n_trades",
            "has_forward_row": "strategy_id appears in docs/readiness.json forward registry (forward_tests[].id / forward_pace[].row_id)",
            "quality_tier": "A when n_nonoverlap>=200 and survivorship_pct<5; B when n_nonoverlap>=100; C otherwise",
        },
        "rows": rows,
        "summary": {
            "strategies": len(rows),
            "tier_counts": {t: tier_counts.get(t, 0) for t in ("A", "B", "C")},
            "worst_10": worst,
        },
        "tiers": {
            tier: {
                "count": tier_counts.get(tier, 0),
                "strategies": [r["strategy_id"] for r in rows if r["quality_tier"] == tier],
            }
            for tier in ("A", "B", "C")
        },
    }

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    print("strategies=%d tier_counts=%s" % (len(rows), payload["summary"]["tier_counts"]))
    print("worst_10:")
    for r in worst:
        print("  %-28s n=%-5d nonovl=%-4d surv=%-6.2f ovl=%-6.2f fwd=%-5s tier=%s"
              % (r["strategy_id"], r["n_trades"], r["n_nonoverlap"],
                 r["survivorship_pct"], r["overlap_pct"], r["has_forward_row"],
                 r["quality_tier"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
