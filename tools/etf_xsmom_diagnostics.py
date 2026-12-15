#!/usr/bin/env python3
"""ETF cross-sectional momentum champion: gate diagnostics (beta-neutral alpha, top-bottom
spread, deflated Sharpe across the 11-config grid).

Same data/code path as tools/etf_cs_momentum.py (imported, not re-implemented).
Writes docs/etf_xsmom_gate_checks.json.

Usage: python tools/etf_xsmom_diagnostics.py [--write]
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
from tools.etf_cs_momentum import (IS_END, IS_START, OOS_START, COST, load_all, universe,  # noqa: E402
                                   run_config, hold_bench, stats, _rebal)
from tools.mdd_block_bootstrap import rf_series  # noqa: E402

L, K = 252, 8
N_TRIALS = 11


def spread(P, names, rf, L=252, k=5, cost=COST):
    """Long top-k, short bottom-k by trailing L-day return, weekly, cost on both legs."""
    px = P[names]
    sig = px / px.shift(L) - 1.0
    idx = px.index
    reb = _rebal(idx, "weekly")
    W = pd.DataFrame(0.0, index=idx, columns=names)
    for t in idx[reb]:
        row = sig.loc[t].dropna()
        if len(row) < 2 * k:
            continue
        s = row.sort_values(ascending=False)
        W.loc[t, s.index[:k]] = 1.0 / k
        W.loc[t, s.index[-k:]] = -1.0 / k
    W.loc[~reb] = np.nan
    w = W.ffill().fillna(0.0).shift(1).fillna(0.0)
    ret = px.pct_change().fillna(0.0)
    turn = (w - w.shift(1).fillna(0.0)).abs().sum(axis=1)
    cash_w = (1.0 - w.abs().sum(axis=1)).clip(lower=0.0)
    rfd = rf.reindex(idx.normalize()).ffill().bfill().fillna(0.0)
    return ((w * ret).sum(axis=1) - turn * cost + cash_w * rfd).loc[idx >= IS_START]


def ols_alpha(r, b, rfd):
    """r-rf = alpha + beta*(b-rf); annualised alpha, its t-stat, beta, R2."""
    x = (b - rfd).loc[r.index].to_numpy()
    y = (r - rfd).to_numpy()
    X = np.column_stack([np.ones(len(x)), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    dof = len(y) - 2
    s2 = resid @ resid / dof
    cov = s2 * np.linalg.inv(X.T @ X)
    t_a = coef[0] / np.sqrt(cov[0, 0])
    r2 = 1 - (resid @ resid) / ((y - y.mean()) @ (y - y.mean()))
    return {"alpha_ann_pct": round(float(coef[0] * 252 * 100), 3),
            "alpha_t": round(float(t_a), 3), "beta": round(float(coef[1]), 4),
            "r2": round(float(r2), 4), "n": int(len(y))}


def dsr(x, n_trials, trial_srs):
    """Deflated Sharpe Ratio (Bailey & Lopez de Prado) using daily returns x.

    SR is per-day; trial_srs = per-day SRs of the N pre-registered configs (OOS) to estimate
    the dispersion of Sharpe across trials.
    """
    from math import sqrt, log, exp
    try:
        from statistics import NormalDist
        nd = NormalDist()
        cdf, icdf = nd.cdf, nd.inv_cdf
    except Exception:  # pragma: no cover
        from scipy.stats import norm
        cdf, icdf = norm.cdf, norm.ppf
    srs = np.asarray(trial_srs, dtype=float)
    v = srs.var(ddof=1) if len(srs) > 1 else 0.0
    g = 0.5772156649
    sr0 = sqrt(v) * ((1 - g) * icdf(1 - 1.0 / n_trials) + g * icdf(1 - 1.0 / (n_trials * exp(1))))
    sr = float(x.mean() / x.std())
    n = len(x)
    sk = float(x.skew())
    ku = float(x.kurt() + 3.0)  # pandas kurt is excess
    denom = sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4.0 * sr * sr))
    z = (sr - sr0) * sqrt(n - 1) / denom
    return {"dsr": round(float(cdf(z)), 4), "sr_daily": round(sr, 5),
            "sr_bench_daily": round(float(sr0), 5), "sr_ann": round(sr * sqrt(252), 3),
            "n": int(n), "n_trials": int(n_trials), "skew": round(sk, 3), "kurt": round(ku, 3)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    P, V = load_all()
    names, _ = universe(P, V)
    rf = rf_series()
    hold = hold_bench(P, names, rf)
    champ = run_config(P, names, L, K, rf)
    oos = slice(OOS_START, None)
    c, h = champ.loc[oos], hold.loc[oos]
    rfd = rf.reindex(c.index.normalize()).ffill().bfill().fillna(0.0)
    # 1) beta-neutralised alpha vs hold
    alpha_vs_hold = ols_alpha(c, h, rfd)
    # beta-matched overlay: excess = champ - beta*hold + (beta-1)*rf, beta from OLS
    beta = alpha_vs_hold["beta"]
    excess = c - beta * h + (beta - 1.0) * rfd
    ex_stats = stats(excess)
    # 2) top5-vs-bottom5 spread (also k=8 for symmetry with champion)
    sp5 = spread(P, names, rf, L=L, k=5).loc[oos]
    sp8 = spread(P, names, rf, L=L, k=8).loc[oos]
    # 3) full-grid DSR on OOS: all 11 pre-registered configs
    cfgs = [{"L": L2, "k": k2} for L2 in (60, 120, 252) for k2 in (3, 5, 8)]
    cfgs += [{"L": 252, "k": 5, "trend_filter": True}, {"L": 60, "k": 5, "bottom": True}]
    trial_srs, trial_nets = [], []
    for cfg in cfgs:
        net = run_config(P, names, cfg["L"], cfg["k"], rf, trend_filter=cfg.get("trend_filter", False),
                         bottom=cfg.get("bottom", False)).loc[oos]
        trial_srs.append(float(net.mean() / net.std()))
        trial_nets.append(net)
    d = dsr(c, N_TRIALS, trial_srs)

    # 3b) KILOCODE round-3 rule: DSR must be computed on EXCESS returns, not raw.
    #   excess_vs_hold = config net return - equal-weight hold of the same 25 (both net of 5 bps)
    #   excess_vs_spy  = config net return - SPY net return (SPY from the same adjusted panel)
    spy = (P["SPY"].pct_change().fillna(0.0)).loc[oos]
    ex_hold = [n - h for n in trial_nets]
    ex_spy = [n - spy for n in trial_nets]
    d_ex_hold = dsr(c - h, N_TRIALS, [float(x.mean() / x.std()) for x in ex_hold])
    d_ex_spy = dsr(c - spy, N_TRIALS, [float(x.mean() / x.std()) for x in ex_spy])
    per_cfg_excess = {}
    for cfg, eh, es in zip(cfgs, ex_hold, ex_spy):
        label = (f"M_L{cfg['L']}_k{cfg['k']}" if "trend_filter" not in cfg and "bottom" not in cfg
                 else ("T_L252_k5_trend" if cfg.get("trend_filter") else "R_L60_k5_bottom"))
        per_cfg_excess[label] = {
            "excess_vs_hold": {**stats(eh), "sr_daily": round(float(eh.mean() / eh.std()), 5),
                               "dsr": dsr(eh, N_TRIALS, [float(x.mean() / x.std()) for x in ex_hold])["dsr"]},
            "excess_vs_spy": {**stats(es), "sr_daily": round(float(es.mean() / es.std()), 5),
                              "dsr": dsr(es, N_TRIALS, [float(x.mean() / x.std()) for x in ex_spy])["dsr"]},
        }
    d_excess = {"dsr_excess_vs_hold": d_ex_hold, "dsr_excess_vs_spy": d_ex_spy,
                "per_config_excess": per_cfg_excess,
                "note": "DSR computed on daily EXCESS returns (config net - benchmark), N=11 trials, "
                        "trial dispersion = variance of the 11 configs' daily excess SRs."}
    # concentration / turnover: champion avg annual turnover (one-way sum |dw|)
    px = P[names]
    sig = px / px.shift(L) - 1.0
    idx = px.index
    reb = _rebal(idx, "weekly")
    W = pd.DataFrame(0.0, index=idx, columns=names)
    for t in idx[reb]:
        row = sig.loc[t].dropna()
        if len(row) >= K:
            W.loc[t, row.sort_values(ascending=False).index[:K]] = 1.0 / K
    W.loc[~reb] = np.nan
    w = W.ffill().fillna(0.0).shift(1).fillna(0.0)
    turn = (w - w.shift(1).fillna(0.0)).abs().sum(axis=1).loc[oos]
    g = {"as_of": "2026-12-14", "champion": f"M_L{L}_k{K}",
         "oos_window": [OOS_START, "2026-12-14"], "cost_one_way_bps": COST * 1e4,
         "champion_oos": stats(c), "hold_oos": stats(h),
         "alpha_vs_hold": alpha_vs_hold, "beta_matched_excess": ex_stats,
         "spread_top5_bottom5_oos": stats(sp5), "spread_top8_bottom8_oos": stats(sp8),
         "dsr_oos": d, "dsr_excess": d_excess, "annual_turnover_oneway_x": round(float(turn.mean() * 252), 3),
         "cost_sensitivity_oos": {f"{bps}bps": stats(run_config(P, names, L, K, rf, cost=bps * 1e-4).loc[oos])
                                  for bps in (0, 5, 10, 20)},
         "gate": {}}
    g["gate"] = {
        "beats_hold_net": bool(g["champion_oos"]["cagr_pct"] > g["hold_oos"]["cagr_pct"]),
        "alpha_t_gt_2": bool(alpha_vs_hold["alpha_t"] > 2.0),
        "spread_positive": bool(stats(sp5)["sharpe"] > 0.0),
        "dsr_raw_gt_0.5": bool(d["dsr"] > 0.5),
        "dsr_excess_vs_hold_gt_0.5": bool(d_ex_hold["dsr"] > 0.5),
        "dsr_excess_vs_spy_gt_0.5": bool(d_ex_spy["dsr"] > 0.5),
    }
    g["gate"]["all_pass"] = all(g["gate"].values())
    for k, v in g.items():
        if k != "gate":
            print(k, json.dumps(v, default=str)[:400])
    print("dsr raw", d["dsr"], "excess_hold", d_ex_hold, "excess_spy", d_ex_spy)
    for k, v in per_cfg_excess.items():
        print("cfg", k, "exH", v["excess_vs_hold"]["cagr_pct"], v["excess_vs_hold"]["sharpe"], v["excess_vs_hold"]["dsr"],
              "exS", v["excess_vs_spy"]["cagr_pct"], v["excess_vs_spy"]["sharpe"], v["excess_vs_spy"]["dsr"])
    print("gate", g["gate"])
    if a.write:
        json.dump(g, open(os.path.join(ROOT, "docs", "etf_xsmom_gate_checks.json"), "w",
                          encoding="utf-8"), indent=1, sort_keys=True)
        print("wrote docs/etf_xsmom_gate_checks.json")
    return g


if __name__ == "__main__":
    main()
