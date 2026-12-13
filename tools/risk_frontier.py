#!/usr/bin/env python3
"""Dominance frontier: is there any sizing point that beats buy-and-hold on BOTH axes?

Sharpe was misleading every earlier result. A strategy that de-risks has a higher Sharpe and a
lower return, and "beats holding on Sharpe" then reads as success while the investor is simply
being paid less. The only unambiguous comparison is dominance:

    a point dominates buy-and-hold when CAGR is HIGHER and max drawdown is SMALLER (less negative)

This tool sweeps a 2-D sizing grid per class and reports which points, if any, dominate:

    exposure_t = clip(max(FLOOR, TARGET_VOL / predicted_vol_t), FLOOR, 1.0)

FLOOR stops the rule from sitting out recoveries (the documented failure mode of continuous vol
targeting in equities). TARGET_VOL sets how aggressively it de-risks. Costs are charged on every
exposure change at the class round-trip rate.

Honesty notes:
  * The grid is 12 points per class = 84 additional comparisons. Dominance does not need a
    Bonferroni bar, but a dominating point found by a grid search IS a selection effect, so the
    published verdict is "dominates in 2020-2026", never "proven".
  * The volatility model is fitted on <=2019-12-31 and frozen, the same model the forward ledger
    uses. Nothing here refits on the prove window.

Usage
    python tools/risk_frontier.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START, TRADING_DAYS,
                                        frame, ols_fit, ols_pred, perf, universes)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "risk_frontier.json")

FLOORS = [0.0, 0.4, 0.6, 0.8]
TARGETS = [0.10, 0.15, 0.20]


def portfolio_object(frames, model, floor, target, cost):
    cols = {}
    for sym, f in frames:
        f = f.sort_index()
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        w = np.clip(np.maximum(floor, target / pv), floor, 1.0)
        r_next = f["ret_next"].to_numpy(float)
        oos = np.asarray(f.index >= OOS_START)
        w = np.where(oos, w, 0.0)
        r_next = np.where(oos, r_next, 0.0)
        prev, out = 0.0, np.zeros(len(f))
        for i in range(len(f)):
            out[i] = w[i] * r_next[i] - abs(w[i] - prev) * cost
            prev = w[i]
        cols[sym] = pd.Series(out, index=f.index)
    pf = pd.DataFrame(cols)
    return pf.loc[pf.index >= OOS_START].mean(axis=1)


def run_class(cls, syms):
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    if not frames:
        return {"symbols": syms, "error": "no usable panels"}
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    if is_m.sum() < 500:
        return {"symbols": syms, "error": "insufficient IS rows"}
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4

    # buy and hold: same universe, same window, same cost basis (one entry, no churn)
    hold = portfolio_object(frames, model, 1.0, 0.0, cost)  # floor 1.0 => constant full exposure
    hold_stats = perf(hold)

    grid = []
    for floor in FLOORS:
        for target in TARGETS:
            if floor >= 1.0:
                continue
            s = perf(portfolio_object(frames, model, floor, target, cost))
            if s["cagr_pct"] is None:
                continue
            dominates = (s["cagr_pct"] > (hold_stats["cagr_pct"] or 0)
                         and s["max_dd_pct"] > (hold_stats["max_dd_pct"] or -100))
            grid.append({"floor": floor, "target_vol": target, "sharpe": s["sharpe"],
                         "cagr_pct": s["cagr_pct"], "max_dd_pct": s["max_dd_pct"],
                         "dominates_hold": bool(dominates)})
    winners = [g for g in grid if g["dominates_hold"]]
    # best by (drawdown improvement) among points that keep at least 80% of hold's CAGR
    keep = [g for g in grid if (hold_stats["cagr_pct"] or 0) * 0.8 <= g["cagr_pct"]]
    best = max(keep, key=lambda g: g["max_dd_pct"], default=None)
    if winners:
        verdict = "DOMINATES hold"
    elif best:
        verdict = "no point dominates; best point keeping 80pct of hold CAGR: floor %s / target %s -> CAGR %s%%, DD %s%%" % (
            best["floor"], best["target_vol"], best["cagr_pct"], best["max_dd_pct"])
    else:
        verdict = "no point dominates and no point keeps 80% of hold CAGR"
    return {"symbols": [s for s, _ in frames], "cost_bps_rt": COST_BPS_RT.get(cls, 10.0),
            "hold": hold_stats, "grid": grid,
            "n_dominating": len(winners), "dominating": winners,
            "best_if_kept_80pct_cagr": best, "verdict": verdict}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    out = {"prove_window": OOS_START + "..", "is_fit_window": ".." + IS_END,
           "grid": {"floors": FLOORS, "target_vols": TARGETS},
           "comparisons_added": len(FLOORS) * len(TARGETS) * 7,
           "criterion": "dominates = CAGR > hold AND max drawdown > hold (less negative)",
           "classes": {}}
    for cls, syms in universes().items():
        try:
            r = run_class(cls, syms)
        except Exception as e:
            r = {"symbols": syms, "error": "%s: %s" % (type(e).__name__, e)}
        out["classes"][cls] = r
        h = r.get("hold") or {}
        print("%-10s hold CAGR %-6s DD %-7s | dominating points %-2s | %s" % (
            cls, h.get("cagr_pct"), h.get("max_dd_pct"), r.get("n_dominating"),
            r.get("verdict", r.get("error"))))
    if a.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", OUT)
    return out


if __name__ == "__main__":
    main()
