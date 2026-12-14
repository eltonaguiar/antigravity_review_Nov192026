"""Replicate the one survivor another seat reported: vol-targeted long-only vs buy-and-hold.

The antigravity-coordinator claims, on 20 ETFs, a median +0.0756 Sharpe for 15%-vol-targeted
long-only over buy-and-hold, 16 of 20 positive, and proves it is timing rather than de-risking
because a constant 0.80 exposure gives a Sharpe difference of exactly 0.000000.

This asks the same three questions on OUR data, with the class cost charged:
  D  vol-targeted long-only (15% target)
  A  buy and hold
  B  constant 0.80 exposure (de-risking only, no timing)

    python voltarget_replication.py
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from class_scorecard import yf_series, sharpe
from sweep import families, net_returns

HERE = os.path.dirname(os.path.abspath(__file__))
COST = {"etf": 6.71, "equity": 12.07}   # the class costs of record, round trip
SETS = {
    "etf": ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "SPY", "QQQ"],
    "equity": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "XOM", "UNH"],
}


def one(sym: str, cost: float) -> dict | None:
    s = yf_series(sym)
    if s is None or len(s) < 700:
        return None
    r1 = s.pct_change()
    w = families(s).get("voltarget15")
    if w is None:
        return None
    net = lambda x: net_returns(x, r1, cost).replace([np.inf, -np.inf], np.nan).dropna()
    d = sharpe(net(w).to_numpy())
    a = sharpe(net(pd.Series(1.0, index=s.index)).to_numpy())
    b = sharpe(net(pd.Series(0.8, index=s.index)).to_numpy())
    if None in (d, a, b):
        return None
    return {"sym": sym, "D_voltarget": round(d, 4), "A_bh": round(a, 4), "B_const80": round(b, 4),
            "D_minus_A": round(d - a, 4), "D_minus_B": round(d - b, 4)}


def main() -> None:
    out = {"cost_bps": COST, "sets": {}}
    for name, syms in SETS.items():
        rows = [r for s in syms if (r := one(s, COST[name]))]
        if not rows:
            continue
        d_a = [r["D_minus_A"] for r in rows]
        d_b = [r["D_minus_B"] for r in rows]
        out["sets"][name] = {
            "n": len(rows),
            "median_D_minus_A": round(float(np.median(d_a)), 4),
            "mean_D_minus_A": round(float(np.mean(d_a)), 4),
            "positive_of_n": f"{sum(x > 0 for x in d_a)}/{len(d_a)}",
            "median_D_minus_B": round(float(np.median(d_b)), 4),
            "D_beats_const_A_both": sum(1 for r in rows if r["D_minus_A"] > 0 and r["D_minus_B"] > 0),
            "rows": rows,
        }
        print(f"{name}: n={len(rows)} median D-A {out['sets'][name]['median_D_minus_A']:+.4f} "
              f"({out['sets'][name]['positive_of_n']} positive) "
              f"median D-B {out['sets'][name]['median_D_minus_B']:+.4f}")
        for r in rows:
            print(f"  {r['sym']:6s} D {r['D_voltarget']:+6.3f}  A {r['A_bh']:+6.3f}  "
                  f"B {r['B_const80']:+6.3f}  D-A {r['D_minus_A']:+6.4f}  D-B {r['D_minus_B']:+6.4f}")
    path = os.path.join(HERE, "results", "voltarget_replication.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"-> {path}")


if __name__ == "__main__":
    main()
