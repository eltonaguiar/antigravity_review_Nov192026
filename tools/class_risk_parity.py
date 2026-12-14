#!/usr/bin/env python3
"""Cross-class books: does combining the seven sleeves beat equal-weighting them?

The external critics' third point was that every test compared one class against its own
buy-and-hold, and that the free lunch is combining uncorrelated sleeves. The leverage frontier
already measured an equal-weight book and found no dominance. This tests the two standard fixes:

  A. EQUAL-WEIGHT   each class gets 1/7. What the leverage frontier used.
  B. INVERSE-VOL    each class gets weight proportional to 1/trailing 60d volatility, rebalanced
                    monthly, capped so no class exceeds 40%. The classic "risk parity" answer.
  C. INVERSE-VOL WITHIN CLASS TOO  B, but each class sleeve is the volatility-sized version from
                    the frontier (cap 1.5, target 0.20) instead of buy-and-hold.

Benchmark is equal-weight buy-and-hold of all seven classes. Dominance criterion unchanged:
higher CAGR AND smaller max drawdown. Costs are charged inside each sleeve; the cross-class
rebalance itself is charged at 5bps per unit of weight changed, which is deliberately punitive.

Usage: python tools/class_risk_parity.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START, frame,
                                        ols_fit, ols_pred, perf, universes)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "class_risk_parity.json")

REBAL_COST = 5.0 / 1e4
MAX_CLASS_W = 0.40
VOL_LOOKBACK = 60


def cap_weights_row(w, cap=MAX_CLASS_W, tol=1e-12, max_iter=200):
    """Return (weights, feasible) with every weight <= cap and the row summing to 1.

    The published method clipped at ``cap`` and then divided by the row sum, which
    rescales the clipped weights straight back above the cap: the constraint the docstring
    advertises was never enforced. This redistributes the clipped excess across the
    weights that are still below the cap (water-filling) until none exceeds it.

    ``feasible`` is False when ``cap * n_available < 1``: no allocation of n positive
    weights can both sum to 1 and respect the cap. That case falls back to equal weight,
    the allocation closest to the cap, and says so instead of silently violating it.
    """
    w = np.asarray(w, dtype=float)
    mask = np.isfinite(w) & (w > 0)
    n = int(mask.sum())
    out = np.zeros_like(w)
    if n == 0:
        return out, True
    if cap * n < 1.0 - tol:
        out[mask] = 1.0 / n
        return out, False
    v = w[mask]
    v = v / v.sum()
    for _ in range(max_iter):
        over = v > cap + tol
        if not over.any():
            break
        excess = float((v[over] - cap).sum())
        v[over] = cap
        free = ~over
        if not free.any():
            break
        v[free] += excess * (v[free] / v[free].sum())
    v = np.minimum(v, cap)
    v = v / v.sum()
    out[mask] = v
    return out, True


def cap_weights(df, cap=MAX_CLASS_W):
    """Row-wise :func:`cap_weights_row`; NaN rows stay NaN so the caller can fill them."""
    if df.empty:
        return df
    rows, flags = [], []
    for _, row in df.iterrows():
        vals = row.to_numpy(dtype=float)
        if not np.isfinite(vals).any():
            rows.append(vals)
            flags.append(True)
            continue
        fixed, feasible = cap_weights_row(vals, cap)
        rows.append(fixed)
        flags.append(feasible)
    out = pd.DataFrame(rows, index=df.index, columns=df.columns)
    out.attrs["cap_feasible"] = bool(all(flags))
    return out


def class_series(cls, syms, cap, target, floor, rf_daily):
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    if not frames:
        return None
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4
    cols = {}
    for sym, f in frames:
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        w = np.clip(np.maximum(floor, target / pv), floor, cap)
        r = f["ret_next"].to_numpy(float)
        oos = np.asarray(f.index >= OOS_START)
        w = np.where(oos, w, 0.0)
        r = np.where(oos, r, 0.0)
        prev, out = 0.0, np.zeros(len(f))
        for i in range(len(f)):
            wi = w[i]
            carry = (1 - wi) * rf_daily if wi < 1 else -(wi - 1) * (rf_daily + 0.01 / 252)
            out[i] = wi * r[i] - abs(wi - prev) * cost + carry
            prev = wi
        cols[sym] = pd.Series(out, index=f.index)
    df = pd.DataFrame(cols)
    return df.loc[df.index >= OOS_START].mean(axis=1)


def inv_vol_weights(R):
    vol = R.rolling(VOL_LOOKBACK, min_periods=20).std()
    w = (1.0 / vol.replace(0, np.nan))
    w = w.div(w.sum(axis=1), axis=0)
    w = cap_weights(w, MAX_CLASS_W).fillna(0.0)
    # monthly rebalance, forward-filled
    w = w.resample("ME").last().reindex(R.index, method="ffill").shift(1).fillna(0.0)
    return w


def book_returns(wmat, R, rebal_cost=REBAL_COST):
    """Net daily return of a weight matrix on a return panel, with one exposure rule.

    ``wmat`` are nominal portfolio weights; ``R`` the per-class returns with NaN where a
    class has no bar. A row is renormalised over the weights that HAVE a bar, so a sparse
    date is the same bet for the book as for the ``H.mean(axis=1)`` benchmark. Returns
    (net, gross, turnover, exposure) so callers and tests can see the denominators.
    """
    wmat = wmat.reindex(index=R.index, columns=R.columns).fillna(0.0)
    present = R.notna()
    held = wmat * present.astype(float)
    exposure = held.sum(axis=1)
    gross_sum = (held * R.fillna(0.0)).sum(axis=1)
    gross = gross_sum.where(exposure > 0, 0.0) / exposure.where(exposure > 0, 1.0)
    turn = wmat.diff().abs().sum(axis=1).fillna(0.0)
    net = gross - turn * rebal_cost
    return net, gross, turn, exposure


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--rf", type=float, default=0.04)
    a = ap.parse_args(argv)
    rf_daily = a.rf / 252

    hold, sized = {}, {}
    for cls, syms in universes().items():
        h = class_series(cls, syms, 1.0, 0.0, 1.0, rf_daily)
        s = class_series(cls, syms, 1.5, 0.20, 0.0, rf_daily)
        if h is None:
            continue
        hold[cls] = h
        if s is not None:
            sized[cls] = s
    H = pd.DataFrame(hold).dropna(how="all")
    S = pd.DataFrame(sized).dropna(how="all")

    out = {"prove_window": OOS_START + "..", "rebalance_cost_bps": 5.0,
           "max_class_weight": MAX_CLASS_W, "vol_lookback_days": VOL_LOOKBACK,
           "criterion": "dominates = CAGR > hold AND max drawdown > hold", "books": {}}

    eq = H.mean(axis=1)
    b = perf(eq)

    def book(name, wmat, R):
        net, _gross, _turn, _exposure = book_returns(wmat, R)
        wmat = wmat.reindex(index=R.index, columns=R.columns).fillna(0.0)
        st = perf(net)
        dom = (st["cagr_pct"] > (b["cagr_pct"] or 0) and st["max_dd_pct"] > (b["max_dd_pct"] or 0))
        out["books"][name] = {"stats": st, "dominates_equal_weight_hold": bool(dom),
                              "avg_weight": round(float(wmat.mean().mean()), 4)}
        print("%-28s CAGR %-7s DD %-7s sharpe %-6s dominates=%s" % (
            name, st["cagr_pct"], st["max_dd_pct"], st["sharpe"], bool(dom)))
        return st

    out["benchmark_equal_weight_hold"] = b
    print("%-28s CAGR %-7s DD %-7s sharpe %-6s" % ("equal-weight hold", b["cagr_pct"],
                                                   b["max_dd_pct"], b["sharpe"]))
    book("equal_weight_sized", pd.DataFrame(1.0 / len(S.columns), index=S.index, columns=S.columns), S)
    book("inverse_vol_hold", inv_vol_weights(H), H)
    book("inverse_vol_sized", inv_vol_weights(S), S)

    if a.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", OUT)
    return out


if __name__ == "__main__":
    main()
