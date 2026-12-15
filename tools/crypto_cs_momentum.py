#!/usr/bin/env python3
"""Crypto cross-sectional momentum on 25 liquid USD-M perps — pre-registered family.

Protocol: docs/PREREG_crypto_cs_momentum_20261214.md.
Raw data: data/binance_perp_daily/{SYM}.csv (openTime, close, quoteVolume), 56 symbols.

Usage: python tools/crypto_cs_momentum.py [--write]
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

IS_END = "2023-12-31"
OOS_START = "2024-01-01"
TOP_N = 25
COST = 10e-4  # one-way per unit turnover


def load_all(folder=None):
    folder = folder or os.path.join(ROOT, "data", "binance_perp_daily")
    closes, vols = {}, {}
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".csv"):
            continue
        sym = f[:-4]
        d = pd.read_csv(os.path.join(folder, f))
        idx = pd.to_datetime(d["openTime"], unit="ms", utc=True).dt.tz_convert(None).dt.normalize()
        closes[sym] = pd.Series(d["close"].astype(float).to_numpy(), index=idx)
        vols[sym] = pd.Series(d["quoteVolume"].astype(float).to_numpy(), index=idx)
    return pd.DataFrame(closes).sort_index(), pd.DataFrame(vols).sort_index()


def universe(C, V):
    ism = (V.index >= "2021-01-01") & (V.index <= IS_END)
    med = V.loc[ism].median().dropna().sort_values(ascending=False)
    names = [s for s in med.index[:TOP_N] if C[s].notna().sum() > 1500]
    return names, med


def run_config(C, names, L, k, rf, cost=COST, freq="weekly", bottom=False):
    px = C[names]
    sig = px / px.shift(L) - 1.0
    idx = px.index
    reb = pd.Series(False, index=idx)
    if freq == "weekly":
        reb[np.asarray(idx.day_of_week) == 0] = True
    else:
        m = pd.Series(np.asarray(idx.month), index=idx)
        reb[m.ne(m.shift(1)).to_numpy()] = True
    W = pd.DataFrame(0.0, index=idx, columns=names)
    for t in idx[reb]:
        row = sig.loc[t].dropna()
        if len(row) < k:
            continue
        picks = row.sort_values(ascending=bottom).index[:k]
        W.loc[t, picks] = 1.0 / k
    w = W.where(reb).ffill().fillna(0.0).shift(1).fillna(0.0)
    ret = px.pct_change().fillna(0.0)
    gross = (w * ret).sum(axis=1)
    turn = (w - w.shift(1).fillna(0.0)).abs().sum(axis=1)
    cash_w = (1.0 - w.abs().sum(axis=1)).clip(lower=0.0)
    rfd = rf.reindex(idx.normalize()).ffill().bfill().fillna(0.0)
    net = gross - turn * cost + cash_w * rfd
    return net.loc[idx >= "2021-01-02"]


def hold_bench(C, names, rf, cost=COST):
    px = C[names]
    idx = px.index
    m = pd.Series(np.asarray(idx.month), index=idx)
    reb = m.ne(m.shift(1)).to_numpy()
    W = pd.DataFrame(np.nan, index=idx, columns=names)
    W.loc[reb] = 1.0 / len(names)
    w = W.ffill().shift(1).fillna(1.0 / len(names))
    ret = px.pct_change().fillna(0.0)
    turn = (w - w.shift(1).fillna(1.0 / len(names))).abs().sum(axis=1)
    return ((w * ret).sum(axis=1) - turn * cost).loc[idx >= "2021-01-02"]


def stats(x):
    if len(x) < 40:
        return {}
    eq = (1 + x).cumprod()
    yrs = len(x) / 252.0
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100
    sd = x.std()
    sharpe = x.mean() / sd * np.sqrt(252) if sd > 0 else 0.0
    dd = (eq / eq.cummax() - 1).min() * 100
    return {"cagr_pct": round(float(cagr), 2), "sharpe": round(float(sharpe), 3),
            "max_dd_pct": round(float(dd), 2), "n_days": int(len(x))}


def ev(net):
    return {"is": stats(net.loc[net.index <= IS_END]), "oos": stats(net.loc[net.index >= OOS_START]),
            "by_year": {str(y): round(float((1 + g).prod() - 1) * 100, 2) for y, g in net.groupby(net.index.year)}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    C, V = load_all()
    names, med = universe(C, V)
    rf = rf_series()
    bench = hold_bench(C, names, rf)
    b = ev(bench)
    configs = []
    for L in (30, 60, 90):
        for k in (3, 5, 8):
            configs.append({"name": f"M_L{L}_k{k}", "L": L, "k": k, "bottom": False})
    configs.append({"name": "R_L30_k5_bottom", "L": 30, "k": 5, "bottom": True})
    rows = []
    for cfg in configs:
        net = run_config(C, names, cfg["L"], cfg["k"], rf, bottom=cfg["bottom"])
        r = ev(net)
        r["label"] = cfg["name"]
        r["cfg"] = cfg
        rows.append(r)
    champ = max(rows, key=lambda r: r["is"].get("sharpe", -99))
    net2 = run_config(C, names, champ["cfg"]["L"], champ["cfg"]["k"], rf, cost=2 * COST,
                      bottom=champ["cfg"]["bottom"])
    x2 = ev(net2)
    o, h = champ["oos"], b["oos"]
    ok_cost = (x2["oos"]["cagr_pct"] > h["cagr_pct"] and x2["oos"]["max_dd_pct"] > h["max_dd_pct"])
    passes = (o["cagr_pct"] > h["cagr_pct"] and o["max_dd_pct"] > h["max_dd_pct"]
              and o["sharpe"] > h["sharpe"] and ok_cost)
    out = {"as_of": "2026-12-14", "n_trials": len(configs), "universe": names,
           "universe_rule": "56 perps listed <= 2021-01-15 and TRADING today; top 25 by median IS quote volume",
           "liquidity_med_is_bn": {k: round(float(v) / 1e9, 3) for k, v in med.items()},
           "is_end": IS_END, "oos_start": OOS_START, "cost_one_way_bps": COST * 1e4,
           "benchmark_hold": b, "champion_in_sample": champ["label"], "champion": champ,
           "champion_cost_20bps": x2, "passes_prereg_rule": bool(passes), "rows": rows}
    for r in rows:
        print("%-18s IS SR %5.2f CAGR %7.2f DD %6.2f | OOS SR %5.2f CAGR %7.2f DD %6.2f" % (
            r["label"], r["is"].get("sharpe", 0), r["is"].get("cagr_pct", 0), r["is"].get("max_dd_pct", 0),
            r["oos"].get("sharpe", 0), r["oos"].get("cagr_pct", 0), r["oos"].get("max_dd_pct", 0)))
    print("hold 25 benchmark  IS SR %.2f CAGR %.2f DD %.2f | OOS SR %.2f CAGR %.2f DD %.2f" % (
        b["is"]["sharpe"], b["is"]["cagr_pct"], b["is"]["max_dd_pct"],
        b["oos"]["sharpe"], b["oos"]["cagr_pct"], b["oos"]["max_dd_pct"]))
    print("champion", champ["label"], "passes", passes, "x2cost OOS", x2["oos"])
    print("by_year champion", champ["by_year"])
    if a.write:
        p = os.path.join(ROOT, "docs", "crypto_cs_momentum.json")
        json.dump(out, open(p, "w", encoding="utf-8"), indent=1, sort_keys=True)
        print("wrote", p)
    return out


if __name__ == "__main__":
    main()
