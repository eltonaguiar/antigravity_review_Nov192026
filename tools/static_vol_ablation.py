#!/usr/bin/env python3
"""Matched-volatility static blend ablation (Gemini 4 Hydrogen, Q5, 2026-12-13).

The criticism: comparing a strategy that averages ~0.8x exposure against a 1.0x buy-and-hold
confounds dilution (just holding cash) with timing skill. Fix: build the static portfolio

    R_static,t = w~ * R_hold,t + (1 - w~) * rf_t,   w~ = sigma_strategy / sigma_hold

i.e. hold the benchmark at a constant weight chosen to match the strategy's realised OOS
volatility, earn rf on the rest, pay no turnover. If the vol-timed strategy cannot beat that, the
volatility model is adding nothing a constant cash dilution would not have added.

Also reports a zero-fit trailing-vol scaler (20d realised vol) as the parameter-free reference, the
other half of Gemini's Q5.

Usage: python tools/static_vol_ablation.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import OOS_START, perf, universes
from tools.mdd_block_bootstrap import FIXED, class_pair, rf_series

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "static_vol_ablation.json")


def naive_trailing_vol_series(cls, cfg, rf, window=20):
    """Same sizing rule but predicted vol = 20d trailing realised vol, zero fitted parameters."""
    from tools.class_vol_prediction import COST_BPS_RT, frame
    frames = [(s, frame(s)) for s in universes()[cls]]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4
    cols = {}
    for sym, f in frames:
        rv = f["ret"].rolling(window).std() * np.sqrt(252.0)
        pv = rv.shift(1).bfill().clip(lower=1e-3).to_numpy(float)
        w = np.clip(np.maximum(cfg["floor"], cfg["target"] / pv), cfg["floor"], cfg["cap"])
        r = f["ret_next"].to_numpy(float)
        oos = np.asarray(f.index >= OOS_START)
        rf_v = rf.reindex(f.index.normalize()).ffill().bfill().to_numpy(float)
        w = np.where(oos, w, 0.0)
        r = np.where(oos, r, 0.0)
        prev, out = 0.0, np.zeros(len(f))
        for i in range(len(f)):
            wi = w[i]
            carry = (1 - wi) * rf_v[i] if wi < 1 else -(wi - 1) * (rf_v[i] + 0.01 / 252)
            out[i] = wi * r[i] - abs(wi - prev) * cost + carry
            prev = wi
        cols[sym] = pd.Series(out, index=f.index)
    s = pd.DataFrame(cols).mean(axis=1)
    return s.loc[s.index >= OOS_START]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    rf = rf_series()
    frontier = json.load(open(os.path.join(ROOT, "docs", "leverage_frontier_real_rf.json"),
                              encoding="utf-8"))
    out = {"method": "R_static = w~*R_hold + (1-w~)*rf with w~ = sd(strategy)/sd(hold), no turnover",
           "prove_window": OOS_START + "..", "classes": {}}
    for cls in universes():
        cfg = FIXED.get(cls) or next(
            {"cap": g["cap"], "target": g["target_vol"], "floor": g["floor"]}
            for g in [max(frontier["classes"][cls]["grid"], key=lambda x: x["sharpe"] or -99)])
        s, h = class_pair(cls, cfg, rf)
        rf_v = rf.reindex(s.index.normalize()).ffill().bfill()
        w = float(s.std() / h.std())
        static = w * h + (1.0 - w) * rf_v
        naive = naive_trailing_vol_series(cls, cfg, rf)
        row = {"config": cfg, "w_star": round(w, 3),
               "strategy": perf(s), "hold": perf(h), "static_blend": perf(static),
               "naive_20d": perf(naive)}
        out["classes"][cls] = row
        print("%-10s w*=%.2f | strat SR %-6s DD %-7s | static SR %-6s DD %-7s | naive20d SR %-6s"
              % (cls, w, round(row["strategy"]["sharpe"], 3), row["strategy"]["max_dd_pct"],
                 round(row["static_blend"]["sharpe"], 3), row["static_blend"]["max_dd_pct"],
                 round(row["naive_20d"]["sharpe"], 3)))
    if a.write:
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", OUT)
    return out


if __name__ == "__main__":
    main()
