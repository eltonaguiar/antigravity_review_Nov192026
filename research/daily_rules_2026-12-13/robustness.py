"""Robustness checks on the one rule that survived the null: rev5_1d on meme coins.

The forward test fixes one symbol and one cost. This file asks three questions the
forward test cannot answer on its own:

  1. Is the edge spread over years, or does it sit in one lucky stretch?
  2. Does it survive a one-bar entry delay (enter at t+2 instead of t+1)? A rule
     that needs the exact close is a look-ahead problem, not an edge.
  3. Does the same rule family work on a third meme coin (WIF) that was not in the
     test that found it? A rule that only works on the symbol it was found on is
     curve-fit to one series.

Exploratory only. Nothing here changes FT-2026-12-13-01: that test stays SHIB-only,
120 bp, one rule. This is evidence about the family, not a second entry in the test.

Cost 120 bp per round trip on every variant, full history, and the last 40% alone.

Writes results/robustness.json.
"""
from __future__ import annotations

import json
import os
import time

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"
try:
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

import numpy as np
import pandas as pd

from class_scorecard import load_series
from sweep import families, net_returns
from challenger import pf_wr

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
RULE = "rev5_1d"
COST_BPS = 120.0
BARS = {"DOGE": "data/meme-coin/DOGE_USD.csv", "SHIB": "data/meme-coin/SHIB_USD.csv",
        "WIF": "data/meme-coin/WIF_USD.csv"}


def trades_with_dates(s: pd.Series, w: pd.Series) -> list[dict]:
    """Round-trip returns, tagged with entry year. Cost charged on entry."""
    net = net_returns(w, s.pct_change(), COST_BPS).fillna(0.0)
    held = w.shift(1).fillna(0.0)
    out, acc, entry = [], None, None
    for dt, h, r in zip(s.index, held.to_numpy(), net.to_numpy()):
        if h > 0:
            if acc is None:
                acc, entry = 1.0, dt
            acc *= 1 + r
        elif acc is not None:
            out.append({"year": int(entry.year), "entry": str(entry.date()),
                        "ret": acc - 1})
            acc, entry = None, None
    if acc is not None and entry is not None:
        out.append({"year": int(entry.year), "entry": str(entry.date()), "ret": acc - 1})
    return out


def stats(trades: list[dict]) -> dict:
    a = np.array([t["ret"] for t in trades], dtype=float)
    st = pf_wr(list(a)) if a.size else {"n": 0, "pf": None, "wr": None, "mean_pct": None}
    return {"n": st["n"], "pf": st["pf"], "wr": st["wr"], "mean_pct": st["mean_pct"]}


def trades_any(s: pd.Series, w: pd.Series) -> list[dict]:
    """Round trips for a book that can be long or short (w in {-1, 0, +1})."""
    net = net_returns(w, s.pct_change(), COST_BPS).fillna(0.0)
    held = w.shift(1).fillna(0.0)
    out, acc, entry = [], None, None
    for dt, h, r in zip(s.index, held.to_numpy(), net.to_numpy()):
        if h != 0:
            if acc is None:
                acc, entry = 1.0, dt
            acc *= 1 + r
        elif acc is not None:
            out.append({"year": int(entry.year), "ret": acc - 1})
            acc, entry = None, None
    if acc is not None and entry is not None:
        out.append({"year": int(entry.year), "ret": acc - 1})
    return out


def symmetric_check(s: pd.Series) -> dict:
    """Short the top decile of the same 5-day return.

    If the long side pays and the short side loses, the edge may be drift with a
    reversion entry. If both sides pay, it is reversion, and the long side is not
    a one-way bet on the class going up.
    """
    r5 = s.pct_change(5)
    thr = r5.rolling(252).quantile(0.90)
    short = -(r5 > thr).astype(float)
    long_ = (r5 < r5.rolling(252).quantile(0.10)).astype(float)
    return {"long_bottom_decile": stats(trades_any(s, long_)),
            "short_top_decile": stats(trades_any(s, short))}


def variant_weights(s: pd.Series, lookback: int, decile: float) -> pd.Series:
    """The same idea with a different drop window and a different decile."""
    r = s.pct_change(lookback)
    return (r < r.rolling(252).quantile(decile)).astype(float)


def variant_grid(s: pd.Series) -> dict:
    """Parameter stability: does the idea need exactly 5 days and exactly 10%?"""
    rows = {}
    for lb in (3, 5, 10):
        for dec in (0.05, 0.10, 0.20):
            w = variant_weights(s, lb, dec)
            st = stats(trades_with_dates(s, w))
            rows[f"lb{lb}_d{int(dec * 100)}"] = {
                "n": st["n"], "pf": st["pf"], "mean_pct": st["mean_pct"]}
    return rows


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rule": RULE, "cost_bps_round_trip": COST_BPS, "symbols": {}}
    for sym, fp in BARS.items():
        s = load_series(fp)
        if s is None or len(s) < 400:
            print(f"{sym}: no data / too short")
            continue
        w = families(s)[RULE]
        base = trades_with_dates(s, w)
        # one-bar delay: signal is known at t, but the fill happens a bar later
        delayed = trades_with_dates(s, w.shift(1).fillna(0.0))
        cut = int(len(s) * 0.6)
        oos_w = w.copy()
        oos_w.iloc[:cut] = 0.0
        oos = trades_with_dates(s, oos_w)

        years = {}
        for y in sorted({t["year"] for t in base}):
            years[str(y)] = stats([t for t in base if t["year"] == y])

        out["symbols"][sym] = {
            "start": str(s.index[0].date()), "end": str(s.index[-1].date()),
            "bars": int(len(s)),
            "all": stats(base),
            "oos_last40": stats(oos),
            "delayed_entry": stats(delayed),
            "by_year": years,
            "parameter_grid": variant_grid(s),
            "symmetric": symmetric_check(s),
        }
        b = out["symbols"][sym]
        print(f"\n{sym}  {b['start']} -> {b['end']}  ({b['bars']} bars)  cost {COST_BPS:g} bp")
        print(f"  all         n={b['all']['n']:4d} pf={b['all']['pf']}  wr={b['all']['wr']}  mean={b['all']['mean_pct']}%")
        print(f"  last 40%    n={b['oos_last40']['n']:4d} pf={b['oos_last40']['pf']}  wr={b['oos_last40']['wr']}  mean={b['oos_last40']['mean_pct']}%")
        print(f"  delayed t+2 n={b['delayed_entry']['n']:4d} pf={b['delayed_entry']['pf']}  wr={b['delayed_entry']['wr']}  mean={b['delayed_entry']['mean_pct']}%")
        for y, v in years.items():
            print(f"    {y}  n={v['n']:3d}  pf={v['pf']}  mean={v['mean_pct']}%")

    # how many years did the rule make money, and did the delayed copy keep the sign
    summary = {}
    for sym, b in out["symbols"].items():
        yrs = {y: v for y, v in b["by_year"].items() if v["n"] >= 5}
        grid = {k: v for k, v in b["parameter_grid"].items() if v["pf"] is not None}
        summary[sym] = {
            "years_with_5_plus_trades": len(yrs),
            "years_pf_above_1": sum(1 for v in yrs.values() if v["pf"] is not None and v["pf"] > 1.0),
            "delayed_entry_pf": b["delayed_entry"]["pf"],
            "delayed_keeps_edge": bool(b["delayed_entry"]["pf"] is not None
                                       and b["delayed_entry"]["pf"] > 1.0),
            "grid_cells_above_1": sum(1 for v in grid.values() if v["pf"] > 1.0),
            "grid_cells": len(grid),
            "grid_pf_median": round(float(np.median([v["pf"] for v in grid.values()])), 3) if grid else None,
        }
        for k, v in b["parameter_grid"].items():
            print(f"    {k:9s} n={v['n']:3d} pf={v['pf']}  mean={v['mean_pct']}%")
        sy = b["symmetric"]
        summary[sym]["short_top_decile_pf"] = sy["short_top_decile"]["pf"]
        summary[sym]["both_sides_pay"] = bool(
            sy["long_bottom_decile"]["pf"] is not None and sy["long_bottom_decile"]["pf"] > 1.0
            and sy["short_top_decile"]["pf"] is not None and sy["short_top_decile"]["pf"] > 1.0)
        print(f"    short top decile n={sy['short_top_decile']['n']:3d} "
              f"pf={sy['short_top_decile']['pf']}  mean={sy['short_top_decile']['mean_pct']}%")
    out["summary"] = summary

    path = os.path.join(RESULTS, "robustness.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nsummary:", json.dumps(summary, indent=1))
    print("wrote", path)


if __name__ == "__main__":
    main()
