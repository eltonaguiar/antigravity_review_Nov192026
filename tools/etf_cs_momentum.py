#!/usr/bin/env python3
"""US ETF cross-sectional momentum on 25 liquid ETFs — pre-registered family.

Protocol: docs/PREREG_etf_cs_momentum_20261214.md.
Raw data: data/etf_daily/{SYM}.csv (date, close, adjclose, volume), 49 candidate ETFs.

Usage: python tools/etf_cs_momentum.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from tools.mdd_block_bootstrap import rf_series  # noqa: E402

IS_START = "2011-01-01"
IS_END = "2018-12-31"
OOS_START = "2019-01-01"
TOP_N = 25
COST = 5e-4


def load_all(folder=None):
    folder = folder or os.path.join(ROOT, "data", "etf_daily")
    px, dv = {}, {}
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".csv"):
            continue
        sym = f[:-4]
        d = pd.read_csv(os.path.join(folder, f), parse_dates=["date"]).set_index("date")
        px[sym] = d["adjclose"].astype(float)
        dv[sym] = d["adjclose"].astype(float) * d["volume"].astype(float)
    P, V = pd.DataFrame(px).sort_index(), pd.DataFrame(dv).sort_index()
    # keep names with data listed on/before 2011-01-01
    keep = [s for s in P.columns if P[s].first_valid_index() is not None
            and P[s].first_valid_index() <= pd.Timestamp(IS_START)]
    return P[keep].loc[IS_START:], V[keep].loc[IS_START:]


def universe(P, V):
    ism = (V.index >= IS_START) & (V.index <= IS_END)
    med = V.loc[ism].median().dropna().sort_values(ascending=False)
    return list(med.index[:TOP_N]), med


def _rebal(idx, freq):
    reb = pd.Series(False, index=idx)
    if freq == "weekly":
        reb[np.asarray(idx.day_of_week) == 0] = True
    else:
        m = pd.Series(np.asarray(idx.month), index=idx)
        reb[m.ne(m.shift(1)).to_numpy()] = True
    return reb.to_numpy()


def run_config(P, names, L, k, rf, cost=COST, bottom=False, trend_filter=False):
    px = P[names]
    sig = px / px.shift(L) - 1.0
    idx = px.index
    reb = _rebal(idx, "weekly")
    W = pd.DataFrame(0.0, index=idx, columns=names)
    for t in idx[reb]:
        row = sig.loc[t].dropna()
        if len(row) < k:
            continue
        picks = row.sort_values(ascending=bottom).index[:k]
        if trend_filter:
            keep = [s for s in picks if row[s] > 0]
            if keep:
                W.loc[t, keep] = 1.0 / k
        else:
            W.loc[t, picks] = 1.0 / k
    W.loc[~reb] = np.nan
    w = W.ffill().fillna(0.0).shift(1).fillna(0.0)
    ret = px.pct_change().fillna(0.0)
    turn = (w - w.shift(1).fillna(0.0)).abs().sum(axis=1)
    cash_w = (1.0 - w.abs().sum(axis=1)).clip(lower=0.0)
    rfd = rf.reindex(idx.normalize()).ffill().bfill().fillna(0.0)
    return ((w * ret).sum(axis=1) - turn * cost + cash_w * rfd).loc[idx >= IS_START]


def hold_bench(P, names, rf, cost=COST):
    px = P[names]
    idx = px.index
    reb = _rebal(idx, "monthly")
    W = pd.DataFrame(np.nan, index=idx, columns=names)
    W.loc[reb] = 1.0 / len(names)
    w = W.ffill().shift(1).fillna(1.0 / len(names))
    ret = px.pct_change().fillna(0.0)
    turn = (w - w.shift(1).fillna(1.0 / len(names))).abs().sum(axis=1)
    return ((w * ret).sum(axis=1) - turn * cost).loc[idx >= IS_START]


def stats(x):
    if len(x) < 40:
        return {}
    eq = (1 + x).cumprod()
    yrs = len(x) / 252.0
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100
    sd = x.std()
    return {"cagr_pct": round(float(cagr), 2),
            "sharpe": round(float(x.mean() / sd * np.sqrt(252)), 3) if sd > 0 else 0.0,
            "max_dd_pct": round(float((eq / eq.cummax() - 1).min() * 100), 2),
            "n_days": int(len(x))}


def ev(net):
    return {"is": stats(net.loc[net.index <= IS_END]), "oos": stats(net.loc[net.index >= OOS_START]),
            "by_year": {str(y): round(float((1 + g).prod() - 1) * 100, 2) for y, g in net.groupby(net.index.year)}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    P, V = load_all()
    names, med = universe(P, V)
    rf = rf_series()
    bench = hold_bench(P, names, rf)
    b = ev(bench)
    configs = []
    for L in (60, 120, 252):
        for k in (3, 5, 8):
            configs.append({"name": f"M_L{L}_k{k}", "L": L, "k": k})
    configs.append({"name": "T_L252_k5_trend", "L": 252, "k": 5, "trend_filter": True})
    configs.append({"name": "R_L60_k5_bottom", "L": 60, "k": 5, "bottom": True})
    rows = []
    for cfg in configs:
        net = run_config(P, names, cfg["L"], cfg["k"], rf, bottom=cfg.get("bottom", False),
                         trend_filter=cfg.get("trend_filter", False))
        r = ev(net)
        r["label"] = cfg["name"]
        r["cfg"] = cfg
        rows.append(r)
    champ = max(rows, key=lambda r: r["is"].get("sharpe", -99))
    c = champ["cfg"]
    net2 = run_config(P, names, c["L"], c["k"], rf, cost=2 * COST, bottom=c.get("bottom", False),
                      trend_filter=c.get("trend_filter", False))
    x2 = ev(net2)
    o, h = champ["oos"], b["oos"]
    ok2 = x2["oos"]["cagr_pct"] > h["cagr_pct"] and x2["oos"]["max_dd_pct"] > h["max_dd_pct"]
    passes = (o["cagr_pct"] > h["cagr_pct"] and o["max_dd_pct"] > h["max_dd_pct"]
              and o["sharpe"] > h["sharpe"] and ok2)
    out = {"as_of": "2026-12-14", "n_trials": len(configs), "universe": names,
           "universe_rule": "49 candidate ETFs listed <= 2011-01-01; top 25 by median IS dollar volume",
           "liquidity_med_is_bn": {k: round(float(v) / 1e9, 4) for k, v in med.items()},
           "is_period": [IS_START, IS_END], "oos_start": OOS_START, "cost_one_way_bps": COST * 1e4,
           "benchmark_hold": b, "champion_in_sample": champ["label"], "champion": champ,
           "champion_cost_10bps": x2, "passes_prereg_rule": bool(passes), "rows": rows}
    for r in rows:
        print("%-20s IS SR %5.2f CAGR %6.2f DD %7.2f | OOS SR %5.2f CAGR %6.2f DD %7.2f" % (
            r["label"], r["is"].get("sharpe", 0), r["is"].get("cagr_pct", 0), r["is"].get("max_dd_pct", 0),
            r["oos"].get("sharpe", 0), r["oos"].get("cagr_pct", 0), r["oos"].get("max_dd_pct", 0)))
    print("hold 25 benchmark  IS SR %.2f CAGR %.2f DD %.2f | OOS SR %.2f CAGR %.2f DD %.2f" % (
        b["is"]["sharpe"], b["is"]["cagr_pct"], b["is"]["max_dd_pct"],
        b["oos"]["sharpe"], b["oos"]["cagr_pct"], b["oos"]["max_dd_pct"]))
    print("champion", champ["label"], "passes", passes, "x2cost OOS", x2["oos"])
    print("by_year champion", champ["by_year"])
    if a.write:
        p = os.path.join(ROOT, "docs", "etf_cs_momentum.json")
        json.dump(out, open(p, "w", encoding="utf-8"), indent=1, sort_keys=True)
        print("wrote", p)
    return out


if __name__ == "__main__":
    main()
