"""Sector-ETF search: the one place a small edge can survive its cost.

ETF cost of record is 6.71 bp per round trip, about a sixth of crypto. Sector
rotation is also a documented, long-published effect, so it is a fair place to
look. Everything here is out-of-sample: 60% select, 40% confirm, pick on select
only, then a luck bar and a random-portfolio null.

Rules tested (monthly rebalance, hold for the next month):
  - cross-sectional momentum: rank sectors by 12-1 or 6-1 return, hold the top 1/3/5
  - the same with a 200-day filter (hold cash when the sector is below its average)
  - plain equal weight of all sectors, and SPY, as the benchmarks that matter

Cost 6.71 bp per round trip on turnover, with 15 and 30 bp shown as stress.

Writes results/equity_etf_search.json.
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

from class_scorecard import yf_series

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
SECTORS = ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]
COST = 6.71
COSTS = (6.71, 15.0, 30.0)
SPLIT = 0.6
DRAWS = 300
rng = np.random.default_rng(31)


def sharpe(x: np.ndarray) -> float:
    if len(x) < 12 or x.std(ddof=1) == 0:
        return 0.0
    return float(x.mean() / x.std(ddof=1) * math.sqrt(12.0))


def luck_bar(k: int, years: float) -> float:
    return round(math.sqrt(2.0 * math.log(max(k, 2))) / math.sqrt(max(years, 0.2)), 3)


def monthly_weights(px: pd.DataFrame, lookback: int, skip: int, top_n: int,
                    trend_filter: bool) -> pd.DataFrame:
    mret = px.pct_change(lookback).shift(skip)
    rank = mret.rank(axis=1, ascending=False, pct=False)
    w = (rank <= top_n).astype(float)
    if trend_filter:
        sma = px.rolling(200).mean().resample("ME").last()
        above = (px.resample("ME").last() > sma).astype(float)
        w = w * above
    n = w.sum(axis=1).replace(0, np.nan)
    return w.div(n, axis=0).fillna(0.0)


def backtest(px_m: pd.DataFrame, w: pd.DataFrame, cost_bps: float) -> pd.Series:
    mret = px_m.pct_change()
    w_held = w.shift(1).fillna(0.0)
    gross = (w_held * mret).sum(axis=1)
    turn = (w_held - w_held.shift(1)).abs().sum(axis=1).fillna(0.0)
    return gross - turn * (cost_bps / 1e4)


def main() -> None:
    closes = {}
    for t in SECTORS + ["SPY"]:
        s = yf_series(t)
        if s is None or len(s) < 800:
            print(f"  [skip] {t}: no data")
            continue
        closes[t] = s
    if len(closes) < 5:
        print("not enough data")
        return
    m = pd.DataFrame(closes).dropna()
    px_m = m.resample("ME").last()
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "tickers": list(m.columns), "start": str(m.index[0].date()),
           "end": str(m.index[-1].date()), "months": int(len(px_m)),
           "cost_bps_round_trip": COST, "cells": {}}

    cells = {}
    for lb, skip in ((12, 1), (6, 1), (12, 0)):
        for top_n in (1, 3, 5):
            for filt in (False, True):
                name = f"mom{lb}_{skip}_top{top_n}{'_trend' if filt else ''}"
                w = monthly_weights(m, lb, skip, top_n, filt)
                net = backtest(m, w, COST)
                cells[name] = (w, net)

    # benchmarks
    eqw = pd.DataFrame(1.0 / len(SECTORS), index=px_m.index, columns=SECTORS).reindex(columns=m.columns).fillna(0.0)
    bench = {"equal_weight_sectors": backtest(m, eqw, COST)}
    spy_w = pd.DataFrame(0.0, index=px_m.index, columns=m.columns)
    spy_w["SPY"] = 1.0
    bench["spy"] = backtest(m, spy_w, COST)

    cut_cells = {}
    for name, (w, net) in cells.items():
        cut = int(len(net) * SPLIT)
        sel, con = net.iloc[:cut].dropna(), net.iloc[cut:].dropna()
        cut_cells[name] = {
            "select_sharpe": round(sharpe(sel.to_numpy()), 3),
            "confirm_sharpe": round(sharpe(con.to_numpy()), 3),
            "confirm_total": round(float((1 + con).prod() - 1), 4),
            "avg_turnover": round(float((w.shift(1).fillna(0) - w.shift(2).fillna(0)).abs().sum(axis=1).iloc[cut:].mean()), 3),
        }
    out["cells"] = cut_cells

    bench_out = {}
    for name, net in bench.items():
        cut = int(len(net) * SPLIT)
        sel, con = net.iloc[:cut].dropna(), net.iloc[cut:].dropna()
        bench_out[name] = {"select_sharpe": round(sharpe(sel.to_numpy()), 3),
                           "confirm_sharpe": round(sharpe(con.to_numpy()), 3),
                           "confirm_total": round(float((1 + con).prod() - 1), 4)}
    out["benchmarks"] = bench_out

    years = len(px_m) * (1 - SPLIT) / 12.0
    bar = luck_bar(len(cut_cells), years)
    pick = max(cut_cells, key=lambda n: cut_cells[n]["select_sharpe"])
    v = cut_cells[pick]
    out["selection"] = {"picked": pick, "luck_bar": bar, "years_confirm": round(years, 2),
                        "confirm_sharpe": v["confirm_sharpe"],
                        "confirm_vs_equal_weight": round(v["confirm_sharpe"] - bench_out["equal_weight_sectors"]["confirm_sharpe"], 3),
                        "verdict": ("CANDIDATE" if (v["confirm_sharpe"] > bar and
                                                    v["confirm_sharpe"] > bench_out["equal_weight_sectors"]["confirm_sharpe"])
                                    else "NOISE")}

    # stress the picked cell across costs
    stress = {}
    for c in COSTS:
        w = cells[pick][0]
        net = backtest(m, w, c)
        cut = int(len(net) * SPLIT)
        con = net.iloc[cut:].dropna()
        stress[f"{c:g}"] = {"confirm_sharpe": round(sharpe(con.to_numpy()), 3),
                            "confirm_total": round(float((1 + con).prod() - 1), 4)}
    out["picked_by_cost"] = stress

    # random portfolio null with the same size and turnover as the pick
    w_pick = cells[pick][0]
    top_n = int(w_pick.iloc[-1].gt(0).sum()) or 3
    cut = int(len(px_m) * SPLIT)
    mret = px_m.pct_change()
    turn = (w_pick.shift(1).fillna(0) - w_pick.shift(2).fillna(0)).abs().sum(axis=1).iloc[cut:].mean()
    shs = []
    for _ in range(DRAWS):
        rows = []
        for i in range(cut + 1, len(px_m)):
            r = mret.iloc[i].reindex(m.columns).fillna(0.0).to_numpy()
            idx = rng.permutation(len(r))
            rows.append(float(r[idx[:top_n]].mean()) - float(turn) * COST / 1e4)
        a = np.array(rows)
        if a.std(ddof=1):
            shs.append(sharpe(a))
    if shs:
        arr = np.array(shs)
        out["null"] = {"draws": len(shs), "p05": round(float(np.percentile(arr, 5)), 3),
                       "p50": round(float(np.percentile(arr, 50)), 3),
                       "p95": round(float(np.percentile(arr, 95)), 3),
                       "p_value": round(float((arr >= v["confirm_sharpe"]).mean()), 3),
                       "beats_null": bool((arr >= v["confirm_sharpe"]).mean() < 0.05)}

    path = os.path.join(RESULTS, "equity_etf_search.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    print(f"\n{m.shape[1]} tickers, {len(px_m)} months, {out['start']} -> {out['end']}")
    print(f"{'cell':26s} {'select':>7s} {'confirm':>8s} {'total':>8s} {'turn':>6s}")
    for name, r in sorted(cut_cells.items(), key=lambda kv: -kv[1]["confirm_sharpe"]):
        print(f"{name:26s} {r['select_sharpe']:7.2f} {r['confirm_sharpe']:8.2f} "
              f"{r['confirm_total']:+8.1%} {r['avg_turnover']:6.2f}")
    print("\nbenchmarks:")
    for name, r in bench_out.items():
        print(f"{name:26s} {r['select_sharpe']:7.2f} {r['confirm_sharpe']:8.2f} {r['confirm_total']:+8.1%}")
    print(f"\npicked {pick} (select rule), luck bar {bar}, verdict {out['selection']['verdict']}")
    print("picked by cost:", json.dumps(stress))
    if "null" in out:
        n = out["null"]
        print(f"null p05/p50/p95 {n['p05']}/{n['p50']}/{n['p95']}  sharpe {v['confirm_sharpe']}  p={n['p_value']}  beats={n['beats_null']}")
    print("wrote", path)


if __name__ == "__main__":
    main()
