#!/usr/bin/env python3
"""Frontier v2: corrects the three biases three external critics independently identified.

1. LEVERAGE. Exposure was capped at 1.0, so "volatility targeting" could only ever de-risk.
   Moreira-Muir style vol management levers up in quiet regimes; with a hard 1.0 cap the average
   exposure is permanently below 1.0 and the strategy must lose CAGR by construction. Cap is now
   a swept parameter: {1.0, 1.5, 2.0}. Leverage is financed at rf + 100bps.

2. CASH YIELD. Uninvested capital earned 0% in a period when T-bills paid ~4%. That penalised
   every de-risked strategy by up to 4%/yr on idle cash. Cash now earns rf on (1 - w).

3. PORTFOLIO LEVEL. Every test compared one class against its own buy-and-hold. The critics'
   point: the free lunch is combining uncorrelated sleeves, not beating each sleeve. A combined
   equal-weight book across all 7 classes is measured as well.

Dominance criterion unchanged and strict: CAGR higher AND max drawdown smaller than the matching
buy-and-hold. Nothing is called proven; a grid result is "dominates in 2020-2026".

Usage: python tools/leverage_frontier.py [--write] [--rf 0.04]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START,
                                        frame, ols_fit, ols_pred, perf, universes)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "leverage_frontier.json")
OUT_RF = os.path.join(ROOT, "docs", "leverage_frontier_real_rf.json")

CAPS = [1.0, 1.5, 2.0]
TARGETS = [0.10, 0.15, 0.20]
FLOORS = [0.0, 0.5]
LEVER_SPREAD = 0.01          # borrow at rf + 100bps
DAYS = 252.0


def class_book(cls, syms, model, cap, target, floor, cost, rf_daily):
    """Return (strategy daily portfolio, hold daily portfolio) for one class.

    rf_daily is either a scalar annual/252 or a pd.Series of DAILY decimal rates indexed by date.
    """
    s_cols, h_cols = {}, {}
    for sym, f in syms:
        if isinstance(rf_daily, pd.Series):
            rf_vec = rf_daily.reindex(f.index.normalize()).ffill().bfill().to_numpy(float)
        else:
            rf_vec = np.full(len(f), float(rf_daily))
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        w = np.clip(np.maximum(floor, target / pv), floor, cap)
        r_next = f["ret_next"].to_numpy(float)
        oos = np.asarray(f.index >= OOS_START)
        w = np.where(oos, w, 0.0)
        r_next = np.where(oos, r_next, 0.0)
        prev = 0.0
        out = np.zeros(len(f))
        for i in range(len(f)):
            wi = w[i]
            rft = rf_vec[i]
            carry = (1.0 - wi) * rft if wi < 1.0 else -(wi - 1.0) * (rft + LEVER_SPREAD / DAYS)
            out[i] = wi * r_next[i] - abs(wi - prev) * cost + carry
            prev = wi
        s_cols[sym] = pd.Series(out, index=f.index)
        h_cols[sym] = pd.Series(np.where(oos, r_next, 0.0), index=f.index)
    s = pd.DataFrame(s_cols); h = pd.DataFrame(h_cols)
    idx = s.index[s.index >= OOS_START]
    return s.loc[idx].mean(axis=1), h.loc[idx].mean(axis=1)


def build(cls, syms):
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    if len(frames) < 1:
        return None
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    return frames, model


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--rf", type=float, default=0.04, help="flat annual cash/funding rate")
    ap.add_argument("--rf-mode", choices=["flat", "fred"], default="flat")
    ap.add_argument("--rf-csv", default=os.path.join(ROOT, "data", "fred_dgs3mo.csv"),
                    help="FRED DGS3MO daily 3-month T-bill CSV (DATE,DGS3MO)")
    a = ap.parse_args(argv)
    if a.rf_mode == "fred":
        raw = pd.read_csv(a.rf_csv)
        raw.columns = [c.strip().upper() for c in raw.columns]
        raw["DATE"] = pd.to_datetime(raw["DATE"])
        raw["DGS3MO"] = pd.to_numeric(raw["DGS3MO"], errors="coerce")
        raw = raw.dropna(subset=["DGS3MO"]).set_index("DATE")["DGS3MO"] / 100.0 / DAYS
        rf_daily = raw.sort_index()
    else:
        rf_daily = a.rf / DAYS

    out = {"prove_window": OOS_START + "..", "is_fit_window": ".." + IS_END,
           "caps": CAPS, "target_vols": TARGETS, "floors": FLOORS,
           "rf_mode": a.rf_mode,
           "rf_annual": (round(float(rf_daily.mean()) * DAYS, 4) if isinstance(rf_daily, pd.Series) else a.rf),
           "leverage_spread_bps": 100.0,
           "criterion": "dominates = CAGR > hold AND max drawdown > hold",
           "corrections": ["leverage cap > 1.0 allowed", "cash earns rf on (1-w); rf is FRED DGS3MO when --rf-mode fred",
                           "combined cross-class book"],
           "classes": {}, "combined_book": {}}

    per_class_strat, per_class_hold = {}, {}
    for cls, syms in universes().items():
        built = build(cls, syms)
        if not built:
            out["classes"][cls] = {"error": "no panels"}
            continue
        frames, model = built
        cost = COST_BPS_RT.get(cls, 10.0) / 1e4
        # hold once
        _, hold = class_book(cls, frames, model, 1.0, 0.0, 1.0, cost, rf_daily)
        hs = perf(hold)
        grid = []
        for cap in CAPS:
            for target in TARGETS:
                for floor in FLOORS:
                    if cap <= 1.0 and floor > 0:
                        continue
                    s, _ = class_book(cls, frames, model, cap, target, floor, cost, rf_daily)
                    st = perf(s)
                    if st["cagr_pct"] is None:
                        continue
                    dom = (st["cagr_pct"] > (hs["cagr_pct"] or 0)
                           and st["max_dd_pct"] > (hs["max_dd_pct"] or -100))
                    grid.append({"cap": cap, "target_vol": target, "floor": floor,
                                 "sharpe": st["sharpe"], "cagr_pct": st["cagr_pct"],
                                 "max_dd_pct": st["max_dd_pct"], "dominates_hold": bool(dom)})
                    per_class_strat[(cls, cap, target, floor)] = s
        per_class_hold[cls] = hold
        doms = [g for g in grid if g["dominates_hold"]]
        best_sharpe = max(grid, key=lambda g: (g["sharpe"] or -9)) if grid else None
        out["classes"][cls] = {"hold": hs, "grid": grid, "n_dominating": len(doms),
                               "dominating": doms, "best_sharpe_point": best_sharpe}
        print("%-10s hold CAGR %-7s DD %-7s | dominating %-2d | best sharpe %s at cap %s/target %s"
              % (cls, hs["cagr_pct"], hs["max_dd_pct"], len(doms),
                 (best_sharpe or {}).get("sharpe"), (best_sharpe or {}).get("cap"),
                 (best_sharpe or {}).get("target_vol")))

    # combined equal-weight book across classes, same config in every class
    hold_book = pd.concat(per_class_hold.values(), axis=1).mean(axis=1)
    hb = perf(hold_book)
    rows = []
    for cap in CAPS:
        for target in TARGETS:
            for floor in FLOORS:
                if cap <= 1.0 and floor > 0:
                    continue
                parts = []
                ok = True
                for cls in per_class_hold:
                    s = per_class_strat.get((cls, cap, target, floor))
                    if s is None:
                        ok = False
                        break
                    parts.append(s)
                if not ok:
                    continue
                book = pd.concat(parts, axis=1).mean(axis=1)
                b = perf(book)
                dom = (b["cagr_pct"] > (hb["cagr_pct"] or 0) and b["max_dd_pct"] > (hb["max_dd_pct"] or -100))
                rows.append({"cap": cap, "target_vol": target, "floor": floor,
                             "sharpe": b["sharpe"], "cagr_pct": b["cagr_pct"],
                             "max_dd_pct": b["max_dd_pct"], "dominates_hold": bool(dom)})
    doms = [r for r in rows if r["dominates_hold"]]
    out["combined_book"] = {"hold": hb, "grid": rows, "n_dominating": len(doms),
                            "dominating": doms}
    print("COMBINED  hold CAGR %-7s DD %-7s | dominating %d" % (hb["cagr_pct"], hb["max_dd_pct"], len(doms)))

    if a.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        dest = OUT_RF if a.rf_mode == "fred" else OUT
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", dest)
    return out


if __name__ == "__main__":
    main()
