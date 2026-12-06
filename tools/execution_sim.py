#!/usr/bin/env python3
"""Which fill convention does the ledger actually obey?

The audit question is not "is the ledger profitable" but "could those trades have been filled".
We cannot see entry prices, only dates and net_pct, so we test the date conventions against the
price series and see which one reproduces the recorded returns:

  A same_bar_close   entry at the CLOSE of entry_ts, exit at the CLOSE of exit_ts   (look-ahead)
  B next_open        entry at the OPEN of the first bar strictly after entry_ts,
                     exit at the OPEN of the first bar strictly after exit_ts      (tradeable)
  C mixed            entry next_open, exit at the CLOSE of exit_ts

A ledger that only reconciles under A is measuring a price nobody could have traded. A ledger that
reconciles under B is at least internally consistent with a fillable convention.
"""
from __future__ import annotations
import bisect, collections, csv, datetime, json, os, random, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = r"C:/Users/zerou/diag/edge/data"
OUT = os.path.join(DOCS, "execution_sim.json")
SAMPLE = int(os.environ.get("SAMPLE", "1500"))
SEED = 7
TOL_BPS = 25.0

def load(sym):
    p = os.path.join(DATA, sym.replace("=X", "_X").replace("=F", "_F") + ".csv")
    if not os.path.exists(p):
        return None
    rows = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append((r["Date"][:10], float(r["Open"]), float(r["High"]),
                             float(r["Low"]), float(r["Close"])))
            except (KeyError, TypeError, ValueError):
                continue
    rows.sort()
    return rows or None

def at_or_after(dates, d):
    i = bisect.bisect_left(dates, d)
    return i if i < len(dates) else None

def strictly_after(dates, d):
    i = bisect.bisect_right(dates, d)
    return i if i < len(dates) else None

def at_or_before(dates, d):
    i = bisect.bisect_right(dates, d) - 1
    return i if i >= 0 else None

def main():
    trades = json.load(open(os.path.join(DOCS, "all_trades_canonical.json"), encoding="utf-8"))["trades"]
    random.seed(SEED)
    sample = random.sample(trades, min(SAMPLE, len(trades)))
    cache, res = {}, collections.defaultdict(list)
    skipped = collections.Counter()
    for t in sample:
        sym = t["symbol"]
        if sym not in cache:
            cache[sym] = load(sym)
        bars = cache[sym]
        if not bars:
            skipped["no_price_file"] += 1
            continue
        dates = [b[0] for b in bars]
        e_d, x_d = t["entry_ts"][:10], t["exit_ts"][:10]
        net = float(t["net_pct"])
        short = str(t.get("side") or "LONG").upper().startswith("SHORT")
        iA, jA = at_or_after(dates, e_d), at_or_before(dates, x_d)
        iB, jB = strictly_after(dates, e_d), strictly_after(dates, x_d)
        if None in (iA, jA) or jA <= iA:
            skipped["A_no_bars"] += 1
        else:
            g = (bars[jA][4] / bars[iA][4] - 1) * 100
            res["A_same_bar_close"].append(((-g if short else g) - net) * 100)
        if None in (iB, jB) or jB <= iB:
            skipped["B_no_bars"] += 1
        else:
            g = (bars[jB][1] / bars[iB][1] - 1) * 100
            res["B_next_open"].append(((-g if short else g) - net) * 100)
            g2 = (bars[jB - 1][4] / bars[iB][1] - 1) * 100
            res["C_mixed"].append(((-g2 if short else g2) - net) * 100)
    out = {}
    for k, gaps in res.items():
        within = sum(1 for g in gaps if abs(g) <= TOL_BPS)
        out[k] = {"matched": len(gaps),
                  "within_25bps": within,
                  "within_pct": round(100 * within / len(gaps), 1) if gaps else None,
                  "median_gap_bps": round(statistics.median(gaps), 1) if gaps else None,
                  "share_impossible_over_200bps": round(
                      100 * sum(1 for g in gaps if abs(g) > 200) / len(gaps), 1) if gaps else None}
    best = max(out, key=lambda k: out[k]["within_pct"] or 0)
    payload = {"schema": "execution-sim/v1",
               "sampled": len(sample), "skipped": dict(skipped), "tolerance_bps": TOL_BPS,
               "conventions": out,
               "best_fit_convention": best,
               "verdict": ("ledger reconciles only under %s, which is a look-ahead price; the tradeable "
                           "convention %s reconciles at %s%%" % (best,
                           "B_next_open", out["B_next_open"]["within_pct"])
                           if best == "A_same_bar_close" else
                           "ledger reconciles under a tradeable convention (%s)" % best)}
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps(payload, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
