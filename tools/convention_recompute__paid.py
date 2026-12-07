#!/usr/bin/env python3
"""Per-strategy generalisation of execution_sim.py convention B (next-open fill)."""
from __future__ import annotations

import bisect
import collections
import csv
import datetime
import hashlib
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
TRADES_JSON = os.path.join(DOCS, "all_trades_canonical.json")
PRICE_DATA = r"C:/Users/zerou/diag/edge/data"
OUT_JSON = os.path.join(DOCS, "convention_recompute__paid.json")

MIN_TRADES = 30
TOL_BPS = 25.0
TRADES_PER_YEAR = 25.0
MAX_GAP_DAYS = 7

def ledger_path():
    """Prefer the canonical ledger; fall back to the tracked export when it is absent.

    docs/all_trades_canonical.json is gitignored (29.6 MB derived file), so an artifact built from it
    cannot be reproduced from the repo and can go stale silently. Both files are stamped into the
    payload (sha256 + row count) so a reader can tell which input produced the numbers.
    """
    for name in ("all_trades_canonical.json", "all_trades.json"):
        p = os.path.join(DOCS, name)
        if os.path.exists(p):
            return p
    raise SystemExit("no ledger under %s" % DOCS)


def input_stamp(path):
    st = os.stat(path)
    return {"path": os.path.relpath(path, ROOT).replace("\\", "/"),
            "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
            "bytes": st.st_size,
            "mtime_utc": datetime.datetime.fromtimestamp(st.st_mtime, datetime.timezone.utc).isoformat(timespec="seconds")}


def price_filename(sym):
    return sym.replace("=X", "_X").replace("=F", "_F") + ".csv"


def load_prices(sym):
    path = os.path.join(PRICE_DATA, price_filename(sym))
    if not os.path.exists(path):
        return None
    dates, opens = [], []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for row in csv.DictReader(fh):
            try:
                dates.append(row["Date"][:10])
                opens.append(float(row["Open"]))
            except (KeyError, TypeError, ValueError):
                continue
    pairs = sorted(zip(dates, opens))
    if not pairs:
        return None
    return [p[0] for p in pairs], [p[1] for p in pairs]


def strictly_after(dates, d):
    """First bar strictly after the stamp. Returns (idx, skip_reason).

    A stamp before the cache start used to resolve to bar 0 (a FUTURE bar); a stamp after the cache
    end returned None but a stale final bar was reused by the at-or-before sibling. Both are skipped
    now: the resolved bar must sit within MAX_GAP_DAYS of the stamp it replaces."""
    i = bisect.bisect_right(dates, d)
    if i >= len(dates):
        return None, "post_cache"
    if d < dates[0]:
        return None, "pre_cache"
    gap = (datetime.date.fromisoformat(dates[i]) - datetime.date.fromisoformat(d)).days
    if gap > MAX_GAP_DAYS:
        return None, "gap_too_wide"
    return i, None


def recompute_next_open(trade, bars):
    """Returns (gross_pct, skip_reason); gross_pct is None when the trade cannot be priced."""
    e_d = trade["entry_ts"][:10]
    x_d = trade["exit_ts"][:10]
    dates, opens = bars
    iB, r1 = strictly_after(dates, e_d)
    jB, r2 = strictly_after(dates, x_d)
    if iB is None or jB is None:
        return None, (r1 or r2)
    if jB <= iB:
        return None, "zero_window"
    gross_pct = (opens[jB] / opens[iB] - 1.0) * 100.0
    side = str(trade.get("side") or "LONG").upper()
    if side.startswith("SHORT"):
        gross_pct = -gross_pct
    return gross_pct, None


def main():
    path = ledger_path()
    in_stamp = input_stamp(path)
    with open(path, encoding="utf-8") as fh:
        trades = json.load(fh)["trades"]

    by_strategy = collections.defaultdict(list)
    for t in trades:
        by_strategy[t["strategy_id"]].append(t)

    price_cache = {}
    per_strategy = {}
    matched_total = 0
    for sid in sorted(by_strategy):
        st = by_strategy[sid]
        if len(st) < MIN_TRADES:
            continue
        gaps = []
        missing_file = 0
        no_bars = 0
        skip_reasons = collections.Counter()
        for t in st:
            sym = t["symbol"]
            if sym not in price_cache:
                price_cache[sym] = load_prices(sym)
            bars = price_cache[sym]
            if bars is None:
                missing_file += 1
                continue
            g, why = recompute_next_open(t, bars)
            if g is None:
                no_bars += 1
                skip_reasons[why] += 1
                continue
            gaps.append((g - float(t["net_pct"])) * 100.0)
        n = len(gaps)
        matched_total += n
        rec = {
            "n_trades": len(st),
            "n_matched": n,
            "n_unmatched": len(st) - n,
            "n_missing_price_file": missing_file,
            "n_out_of_range": no_bars,
            "n_unpriceable_by_reason": dict(skip_reasons),
            "median_gap_bps": round(statistics.median(gaps), 2) if n else None,
            "mean_gap_bps": round(statistics.mean(gaps), 2) if n else None,
            "share_within_25bps": round(100.0 * sum(1 for x in gaps if abs(x) <= TOL_BPS) / n, 2) if n else None,
        }
        rec["annualised_drag_pct"] = (
            round(-rec["median_gap_bps"] * TRADES_PER_YEAR / 100.0, 2)
            if rec["median_gap_bps"] is not None else None
        )
        per_strategy[sid] = rec

    medians = [r["median_gap_bps"] for r in per_strategy.values()
               if r["median_gap_bps"] is not None]
    summary = {
        "strategies": len(per_strategy),
        "total_matched": matched_total,
        "median_gap_bps": round(statistics.median(medians), 2) if medians else None,
        "share_of_strategies_whose_median_gap_exceeds_25bps": round(
            100.0 * sum(1 for m in medians if abs(m) > TOL_BPS) / len(medians), 2
        ) if medians else None,
    }

    worst_10 = [
        {
            "strategy_id": sid,
            "median_gap_bps": r["median_gap_bps"],
            "annualised_drag_pct": r["annualised_drag_pct"],
            "n_matched": r["n_matched"],
            "share_within_25bps": r["share_within_25bps"],
        }
        for sid, r in per_strategy.items()
        if r["median_gap_bps"] is not None
    ]
    worst_10.sort(key=lambda r: r["median_gap_bps"])
    worst_10 = worst_10[:10]

    payload = {
        "schema": "convention-recompute/paid-v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "config": {
            "min_trades_per_strategy": MIN_TRADES,
            "entry": "open of first bar strictly after entry_ts",
            "exit": "open of first bar strictly after exit_ts",
            "gap_definition": "(recomputed_next_open_return_pct - net_pct) * 100",
            "tolerance_bps": TOL_BPS,
            "max_gap_days": MAX_GAP_DAYS,
            "pre_cache_bar0_clamp": False,
            "annualised_drag_assumed_trades_per_year": TRADES_PER_YEAR,
        },
        "inputs": in_stamp,
        "summary": summary,
        "strategies": per_strategy,
        "worst_10": worst_10,
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)

    print("=== 10 WORST STRATEGIES BY MEDIAN GAP (recomputed - recorded) ===")
    for r in worst_10:
        print("%-40s median_gap=%8.2f bps  annualised_drag=%7.2f%%  matched=%d  within25=%s%%"
              % (r["strategy_id"], r["median_gap_bps"], r["annualised_drag_pct"],
                 r["n_matched"], r["share_within_25bps"]))
    print()
    print("SUMMARY:", json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
