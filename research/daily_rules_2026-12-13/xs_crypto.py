"""Cross-sectional crypto test: long the winners or long the losers, market neutral.

The daily long-only search on 11 clean Binance series found nothing: the confirm
window is flat (buy-and-hold Sharpe 0.06) and the best cell sat inside the null.
A long-only book cannot show skill in a flat market, so this tests the other
shape: rank the coins against each other and hold the spread, so the market
level drops out.

Protocol, fixed before the run:
  - 9 symbols with a common history from 2021-05 (WIF is too short).
  - Weekly rebalance at Friday close, hold the next week (t+1).
  - Signal: past 7, 30 or 90 day return; long the top third, short the bottom
    third, equal notional, market neutral.
  - Cost charged on turnover at 40 bp per side (20 bp shown too).
  - 60% select / 40% confirm. The cell is picked on select only.
  - Verdict needs: confirm Sharpe above the luck bar for K trials, AND a random
    long-short null (300 books, same turnover) with p < 0.05.

Writes results/xs_crypto.json.
"""
from __future__ import annotations

import json
import math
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

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
SYMS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "LINKUSDT",
        "DOGEUSDT", "SOLUSDT", "AVAXUSDT", "SHIBUSDT"]
LOOKBACKS = (7, 30, 90)
COSTS = (20.0, 40.0, 80.0)
SPLIT = 0.6
DRAWS = 300
rng = np.random.default_rng(23)


def load_matrix() -> pd.DataFrame:
    cols = {}
    for s in SYMS:
        p = os.path.join(RESULTS, f"{s}_daily.csv")
        if not os.path.exists(p):
            print(f"  [skip] no cache for {s}")
            continue
        cols[s] = pd.read_csv(p, index_col=0, parse_dates=True)["close"]
    m = pd.DataFrame(cols).dropna()
    return m


def weights_from_rank(sig: pd.DataFrame, third: float = 1 / 3) -> pd.DataFrame:
    """Weekly: long top third, short bottom third, equal notional, zero sum."""
    r = sig.rank(axis=1, pct=True)
    w = pd.DataFrame(0.0, index=sig.index, columns=sig.columns)
    w[r >= 1 - third] = 1.0
    w[r <= third] = -1.0
    n_long = (w > 0).sum(axis=1).replace(0, np.nan)
    n_short = (w < 0).sum(axis=1).replace(0, np.nan)
    w = w.div(n_long, axis=0).where(w > 0, w)
    w = w.div(n_short, axis=0).where(w < 0, w)
    return w.fillna(0.0)


def weekly_ret(m: pd.DataFrame) -> pd.Series:
    """Weekly realised return of each name, from Friday closes."""
    return m.resample("W-FRI").last().pct_change()


def run(m: pd.DataFrame, lb: int, cost_bps: float) -> dict:
    px = m.resample("W-FRI").last()
    wk = px.pct_change()
    sig = px.pct_change(lb)
    w = weights_from_rank(sig)
    w = w.shift(1).fillna(0.0)                  # decide on Friday, hold next week
    gross = (w * wk).sum(axis=1)
    turn = (w - w.shift(1)).abs().sum(axis=1).fillna(0.0)
    net = gross - turn * (cost_bps / 1e4)
    cut = int(len(net) * SPLIT)
    sel, con = net.iloc[:cut].dropna(), net.iloc[cut:].dropna()
    def sh(x):
        return float(x.mean() / x.std(ddof=1) * math.sqrt(52)) if len(x) > 10 and x.std(ddof=1) else 0.0
    return {"select_sharpe": round(sh(sel), 3), "confirm_sharpe": round(sh(con), 3),
            "confirm_total": round(float((1 + con).prod() - 1), 4),
            "avg_weekly_turnover": round(float(turn.iloc[cut:].mean()), 3),
            "weeks_confirm": int(len(con))}


def luck_bar(k: int, years: float) -> float:
    return round(math.sqrt(2.0 * math.log(max(k, 2))) / math.sqrt(max(years, 0.2)), 3)


def main() -> None:
    m = load_matrix()
    if m.empty:
        print("no data")
        return
    wk = m.resample("W-FRI").last().pct_change()
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "symbols": list(m.columns), "start": str(m.index[0].date()),
           "end": str(m.index[-1].date()), "weeks": int(len(wk)),
           "split_select_fraction": SPLIT, "null_draws": DRAWS, "cells": {}}

    for cost in COSTS:
        for lb in LOOKBACKS:
            out["cells"][f"lb{lb}_c{int(cost)}"] = run(m, lb, cost)

    years = out["cells"]["lb30_c40"]["weeks_confirm"] / 52.0
    k = len(LOOKBACKS)
    bar = luck_bar(k, years)
    pick = max((c for c in out["cells"] if c.endswith("_c40")),
               key=lambda c: out["cells"][c]["select_sharpe"])
    v = out["cells"][pick]
    out["selection"] = {"picked": pick, "luck_bar": bar, "years_confirm": round(years, 2),
                        "confirm_sharpe": v["confirm_sharpe"],
                        "verdict": ("CANDIDATE" if v["confirm_sharpe"] > bar else "NOISE")}

    # random long-short null: same shape and turnover, random names each week
    lb = int(pick.split("_")[0][2:])
    px = m.resample("W-FRI").last()
    wk_r = px.pct_change()
    cut = int(len(wk_r) * SPLIT)
    base = out["cells"][pick]
    n_long = max(1, int(round(len(m.columns) / 3)))
    n_short = n_long
    shs = []
    for _ in range(DRAWS):
        rows = []
        for i in range(cut, len(wk_r)):
            r = wk_r.iloc[i].to_numpy()
            if not np.isfinite(r).all():
                rows.append(0.0)
                continue
            idx = rng.permutation(len(r))
            s = r[idx[:n_short]].mean() - r[idx[n_short:n_short + n_long]].mean()
            rows.append(float(s) - 0.5 * (base["avg_weekly_turnover"] * 40.0 / 1e4))
        a = np.array(rows)
        if a.std(ddof=1):
            shs.append(float(a.mean() / a.std(ddof=1) * math.sqrt(52)))
    if shs:
        arr = np.array(shs)
        out["null"] = {"draws": len(shs), "p05": round(float(np.percentile(arr, 5)), 3),
                       "p50": round(float(np.percentile(arr, 50)), 3),
                       "p95": round(float(np.percentile(arr, 95)), 3),
                       "p_value": round(float((arr >= v["confirm_sharpe"]).mean()), 3),
                       "beats_null": bool((arr >= v["confirm_sharpe"]).mean() < 0.05)}

    path = os.path.join(RESULTS, "xs_crypto.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    print(f"\n{m.shape[1]} symbols, {len(wk)} weeks, {out['start']} -> {out['end']}")
    print(f"{'cell':14s} {'select':>7s} {'confirm':>8s} {'total':>8s} {'turn':>6s}")
    for c, r in out["cells"].items():
        print(f"{c:14s} {r['select_sharpe']:7.2f} {r['confirm_sharpe']:8.2f} "
              f"{r['confirm_total']:+8.1%} {r['avg_weekly_turnover']:6.2f}")
    print(f"picked {pick}, luck bar {bar}, verdict {out['selection']['verdict']}")
    if "null" in out:
        n = out["null"]
        print(f"null p05/p50/p95 {n['p05']}/{n['p50']}/{n['p95']}  sharpe {v['confirm_sharpe']}  "
              f"p={n['p_value']}  beats={n['beats_null']}")
    print("wrote", path)


if __name__ == "__main__":
    main()
