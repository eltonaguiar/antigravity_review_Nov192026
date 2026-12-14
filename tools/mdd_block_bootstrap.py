#!/usr/bin/env python3
"""Paired stationary block bootstrap: how much of a dominance result is sampling noise?

The dominance criterion (CAGR > hold AND max drawdown > hold) is a point-estimate statement about
two path-dependent statistics. A daily paired t-test on returns does not answer it: max drawdown
depends on the ordering of returns, not on their mean. External review (ChatGPT, 2026-12-13) said to
resample the two series in synchronized blocks and recompute both statistics on every sample.

Method (Politis-Romano stationary bootstrap, paired):
  * one index series per sample, geometric block lengths with mean BLOCK_MEAN trading days, drawn
    with replacement, applied to BOTH strategy and hold so the paired structure is preserved;
  * per sample: CAGR and max drawdown recomputed from the resampled equity curves;
  * report the probability that the strategy dominates on the resampled path, the bootstrap
    distribution of the drawdown difference, and the one-sided p-value for "drawdown is smaller".

What it cannot do: undo the selection effect of choosing the config from a grid. The config is
fixed by the caller, so this measures sampling noise conditional on that choice only.

Usage: python tools/mdd_block_bootstrap.py [--samples 10000] [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START, frame, ols_fit,
                                        ols_pred, universes)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "block_bootstrap.json")

BLOCK_MEAN = 20
LEVER_SPREAD = 0.01
DAYS = 252.0
# the configuration each class is judged on: the one pre-registered for COMMODITY, and the
# best-Sharpe point from docs/leverage_frontier_real_rf.json for the rest
FIXED = {
    "COMMODITY": {"cap": 1.5, "target": 0.20, "floor": 0.0},
}


def rf_series():
    raw = pd.read_csv(os.path.join(ROOT, "data", "fred_dgs3mo.csv"))
    raw["DATE"] = pd.to_datetime(raw["DATE"])
    raw["DGS3MO"] = pd.to_numeric(raw["DGS3MO"], errors="coerce")
    return (raw.dropna(subset=["DGS3MO"]).set_index("DATE")["DGS3MO"] / 100.0 / DAYS).sort_index()


def mdd(eq):
    """Max drawdown of an equity curve matrix (rows = samples)."""
    peak = np.maximum.accumulate(eq, axis=1)
    return (eq / peak - 1.0).min(axis=1)


def cagr(eq):
    n = eq.shape[1]
    return eq[:, -1] ** (DAYS / n) - 1.0


def class_pair(cls, cfg, rf):
    frames = [(s, frame(s)) for s in universes()[cls]]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4
    S, H = {}, {}
    for sym, f in frames:
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        w = np.clip(np.maximum(cfg["floor"], cfg["target"] / pv), cfg["floor"], cfg["cap"])
        r = f["ret_next"].to_numpy(float)
        oos = np.asarray(f.index >= OOS_START)
        rf_v = rf.reindex(f.index.normalize()).ffill().bfill().to_numpy(float)
        w = np.where(oos, w, 0.0)
        r = np.where(oos, r, 0.0)
        prev = 0.0
        out = np.zeros(len(f))
        for i in range(len(f)):
            wi = w[i]
            carry = (1 - wi) * rf_v[i] if wi < 1 else -(wi - 1) * (rf_v[i] + LEVER_SPREAD / DAYS)
            out[i] = wi * r[i] - abs(wi - prev) * cost + carry
            prev = wi
        S[sym] = pd.Series(out, index=f.index)
        H[sym] = pd.Series(r, index=f.index)
    s = pd.DataFrame(S).mean(axis=1)
    h = pd.DataFrame(H).mean(axis=1)
    keep = s.index >= OOS_START            # drop the pre-OOS zero-padded rows
    return s.loc[keep], h.loc[keep]


def stationary_indices(n, rng, block_mean):
    """Politis-Romano: geometric block lengths, circular wrap."""
    p = 1.0 / block_mean
    idx = np.empty(n, dtype=np.int64)
    i = 0
    while i < n:
        start = rng.integers(0, n)
        L = rng.geometric(p)
        L = min(L, n - i)
        idx[i:i + L] = (start + np.arange(L)) % n
        i += L
    return idx


def bootstrap(s, h, samples, block_mean, seed):
    rng = np.random.default_rng(seed)
    n = len(s)
    ds, dh = np.empty(samples), np.empty(samples)
    cs, ch = np.empty(samples), np.empty(samples)
    for b in range(0, samples, 500):
        m = min(500, samples - b)
        I = np.stack([stationary_indices(n, rng, block_mean) for _ in range(m)])
        es = np.cumprod(1.0 + s.to_numpy()[I], axis=1)
        eh = np.cumprod(1.0 + h.to_numpy()[I], axis=1)
        ds[b:b + m] = mdd(es)
        dh[b:b + m] = mdd(eh)
        cs[b:b + m] = cagr(es) * 100
        ch[b:b + m] = cagr(eh) * 100
    dd = ds - dh                       # positive means the strategy's drawdown is shallower
    dc = cs - ch
    return {
        "prob_strategy_drawdown_smaller": float((dd > 0).mean()),
        "prob_strategy_cagr_higher": float((dc > 0).mean()),
        "prob_dominates": float(((dd > 0) & (dc > 0)).mean()),
        "dd_diff_pct_point": round(float(dd.mean() * 100), 2),
        "dd_diff_pct_ci95": [round(float(np.percentile(dd, 2.5) * 100), 2),
                             round(float(np.percentile(dd, 97.5) * 100), 2)],
        "cagr_diff_pct_point": round(float(dc.mean()), 2),
        "cagr_diff_pct_ci95": [round(float(np.percentile(dc, 2.5)), 2),
                               round(float(np.percentile(dc, 97.5)), 2)],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=10000)
    ap.add_argument("--block", type=int, default=BLOCK_MEAN)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    rf = rf_series()
    frontier = json.load(open(os.path.join(ROOT, "docs", "leverage_frontier_real_rf.json"),
                              encoding="utf-8"))

    out = {"method": "pair (strategy, hold) resampled with one shared stationary-bootstrap index",
           "block_mean_days": a.block, "samples": a.samples, "seed": 20261213,
           "prove_window": OOS_START + "..", "classes": {}}
    for cls in universes():
        if cls in FIXED:
            cfg = FIXED[cls]
        else:
            g = max(frontier["classes"][cls]["grid"], key=lambda x: x["sharpe"] or -99)
            cfg = {"cap": g["cap"], "target": g["target_vol"], "floor": g["floor"]}
        s, h = class_pair(cls, cfg, rf)
        st = bootstrap(s, h, a.samples, a.block, seed=20261213 + len(cls))
        st["config"] = cfg
        out["classes"][cls] = st
        print("%-10s cap %.1f tgt %.2f | P(dd dd smaller) %.3f | P(cagr higher) %.3f | "
              "P(dominates) %.3f | dd diff %+.1fpp CI %s"
              % (cls, cfg["cap"], cfg["target"], st["prob_strategy_drawdown_smaller"],
                 st["prob_strategy_cagr_higher"], st["prob_dominates"],
                 st["dd_diff_pct_point"], st["dd_diff_pct_ci95"]))
    if a.write:
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", OUT)
    return out


if __name__ == "__main__":
    main()
