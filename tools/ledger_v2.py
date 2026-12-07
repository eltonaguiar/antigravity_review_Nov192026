#!/usr/bin/env python3
"""Ledger v2: keep only rows that are BOTH price-resolvable and side-consistent, then reconcile.

The original ledger mixes three populations: rows we can price, rows we cannot (no series, synthetic
tickers, pre-data dates) and rows whose stamped side contradicts the price move (14 of 113 strategies).
Reporting one reconciliation rate over the mixture answers a question nobody asked. This builds the
subset that can actually be judged and reports the rate on it, with every exclusion counted.
"""
from __future__ import annotations
import bisect, collections, csv, datetime, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = r"C:/Users/zerou/diag/edge/data"
OUT = os.path.join(DOCS, "ledger_v2_reconciliation.json")
ALIAS = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD"}
TOL = 25.0

def load(sym):
    p = os.path.join(DATA, ALIAS.get(sym, sym).replace("=X", "_X").replace("=F", "_F") + ".csv")
    if not os.path.exists(p):
        return None
    rows = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append((r["Date"][:10], float(r["Open"])))
            except (KeyError, TypeError, ValueError):
                continue
    return sorted(rows) or None

def next_open(bars, dates, d):
    i = bisect.bisect_right(dates, d)
    return bars[i][1] if i < len(bars) else None

def main():
    trades = json.load(open(os.path.join(DOCS, "all_trades_canonical.json"), encoding="utf-8"))["trades"]
    cls = {r["id"]: (r.get("asset_class") or "UNKNOWN")
           for r in (json.load(open(os.path.join(DOCS, "strategies.json"), encoding="utf-8"))["rows"])}
    cache = {}
    kept, no_price, side_bad, gaps = [], collections.Counter(), collections.Counter(), []
    for t in trades:
        sym = t["symbol"]
        if sym not in cache:
            cache[sym] = load(sym)
        bars = cache[sym]
        if not bars:
            no_price["no_series"] += 1
            continue
        dates = [b[0] for b in bars]
        e = next_open(bars, dates, t["entry_ts"][:10])
        x = next_open(bars, dates, t["exit_ts"][:10])
        if not e or not x or e <= 0:
            no_price["no_bar_after_leg"] += 1
            continue
        raw = (x / e - 1) * 100
        side = str(t.get("side") or "LONG").upper()
        expected = raw if side.startswith("L") else -raw
        net = float(t["net_pct"])
        if abs(expected) > 1e-9 and abs(net) > 1e-9 and (expected > 0) != (net > 0):
            side_bad[t["strategy_id"]] += 1
            continue
        kept.append(t)
        gaps.append((expected - net) * 100)
    within = sum(1 for g in gaps if abs(g) <= TOL)
    by_class = collections.Counter(cls.get(t["strategy_id"], "UNKNOWN") for t in kept)
    payload = {
        "schema": "ledger-v2/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rules": {"kept": "both legs resolve to a next-open bar AND the stamped side agrees with the price move",
                  "dropped_no_price": "no series, or no bar after a leg",
                  "dropped_side": "recorded return sign contradicts the side's expected sign"},
        "rows_in": len(trades), "kept": len(kept),
        "dropped_no_price": sum(no_price.values()), "dropped_no_price_detail": dict(no_price),
        "dropped_side_contradiction": sum(side_bad.values()),
        "kept_pct": round(100.0 * len(kept) / len(trades), 2) if trades else None,
        "by_class_kept": dict(by_class),
        "reconciliation": {"matched": len(kept), "within_25bps": within,
                           "within_pct": round(100.0 * within / len(kept), 1) if kept else None,
                           "median_gap_bps": round(statistics.median(gaps), 1) if gaps else None},
        "worst_side_contradictions": collections.Counter(side_bad).most_common(10),
        "abs_gap_bps": (lambda ag: {"p10": round(ag[int(.10*len(ag))],1), "p25": round(ag[int(.25*len(ag))],1),
                                    "p50": round(ag[int(.50*len(ag))],1), "p75": round(ag[int(.75*len(ag))],1),
                                    "p90": round(ag[int(.90*len(ag))],1), "p99": round(ag[int(.99*len(ag))],1)})(
                           sorted(abs(g) for g in gaps)) if gaps else None,
        "tolerance_curve": {str(tol): round(100.0*sum(1 for g in gaps if abs(g) <= tol)/len(gaps),1)
                            for tol in (25, 50, 100, 250)} if gaps else None,
        "verdict": None,
    }
    base = payload["reconciliation"]["within_pct"] or 0
    payload["verdict"] = ("the kept-row rate (%.1f%%) is materially higher than the 20.7%% reported over the mixture, "
                          "which confirms the original number was diluted by unpriceable and mislabelled rows" % base
                          ) if base >= 30 else ("the kept-row rate (%.1f%%) is close to the 20.7%% reported over the mixture, "
                                                "so the mixture was not the main cause of the low rate" % base)
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print("rows_in %d | kept %d (%.1f%%) | no_price %d | side_contradiction %d"
          % (len(trades), len(kept), payload["kept_pct"], payload["dropped_no_price"], payload["dropped_side_contradiction"]))
    print("reconciliation on kept rows: %d/%d within 25bps = %s%% | median gap %s bps"
          % (within, len(kept), payload["reconciliation"]["within_pct"], payload["reconciliation"]["median_gap_bps"]))
    print("by class:", dict(by_class))
    print(payload["verdict"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
