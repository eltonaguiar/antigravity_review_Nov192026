#!/usr/bin/env python3
"""Verify (or kill) the claim that RSI-band entry + predicted-vol sizing clears the FUTURES bar.

A delegated analysis reported t=3.39 against a supposed 3.35 bar, but it also reported that the
combined t equals the RSI-only t, and it reached that number on a 9-panel universe while inflating
its Bonferroni count by multiplying 21 RSI variants x 3 vol configs. A combination of two already
counted families is ONE additional trial, not 63. This script re-derives the number on the
declared 7-contract FUTURES universe with honest trial accounting.

Objects compared on identical data, identical costs (4 bps round trip), identical window:
  1. buy and hold
  2. RSI(14) 50-70 long entry only
  3. RSI entry, exposure scaled by target/predicted volatility (cap 1.0)
  4. RSI entry, exposure scaled by target/trailing volatility (the no-model baseline)

If (3) does not beat (2) materially, the vol overlay is decoration and the honest object is (2).
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (FEATURES, IS_END, OOS_START, TARGET_VOL, TRADING_DAYS,
                                        VOL_CAP, ols_fit, ols_pred, universes, frame, perf)

COST = 4.0 / 1e4  # FUTURES round trip


def rsi_pos(close, lo=50.0, hi=70.0, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1.0 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1.0 / n, adjust=False).mean()
    rsi = 100.0 - 100.0 / (1.0 + up / dn.replace(0, np.nan))
    raw = pd.Series(np.nan, index=close.index)
    raw[(rsi >= lo) & (rsi <= hi)] = 1.0
    raw[rsi > hi] = 0.0
    return raw.ffill().shift(1).fillna(0.0)


def main():
    syms = universes()["FUTURES"]
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    print("FUTURES panels:", [s for s, _ in frames])

    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    oos_m = allf.index >= OOS_START
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))

    cols = {"hold": {}, "rsi": {}, "rsi_vol": {}, "rsi_trail": {}}
    for sym, f in frames:
        f = f.sort_index()
        # rebuild a close price path from returns so RSI can be computed on this frame
        r = f["ret"].fillna(0.0).to_numpy(float)
        c = pd.Series(np.cumprod(1.0 + r) * 100.0, index=f.index)
        pos = rsi_pos(c)
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        vol_s = np.clip(TARGET_VOL / pv, 0.0, VOL_CAP)
        trail_s = np.clip(TARGET_VOL / np.exp(f["log_vol20"].to_numpy(float)), 0.0, VOL_CAP)
        r_next = f["ret_next"].to_numpy(float)
        pos_a, vs_a, ts_a = pos.to_numpy(float), vol_s, trail_s
        oos = (f.index >= OOS_START)
        r_next = np.where(oos, r_next, 0.0)
        pos_a = np.where(oos, pos_a, 0.0)

        for name, w in (("hold", np.where(oos, 1.0, 0.0)),
                        ("rsi", pos_a),
                        ("rsi_vol", pos_a * vs_a),
                        ("rsi_trail", pos_a * ts_a)):
            prev = 0.0
            out = []
            for i in range(len(f)):
                wi = w[i]
                out.append(wi * r_next[i] - abs(wi - prev) * COST)
                prev = wi
            cols[name][sym] = pd.Series(out, index=f.index)

    res = {}
    for name, d in cols.items():
        pf = pd.DataFrame(d)
        port = pf.loc[pf.index >= OOS_START].mean(axis=1)
        res[name] = perf(port)
        res[name]["daily"] = port

    print("\n%-10s %8s %9s %8s" % ("object", "sharpe", "cagr%", "maxDD%"))
    for k in ("hold", "rsi", "rsi_trail", "rsi_vol"):
        r = res[k]
        print("%-10s %8s %9s %8s" % (k, r["sharpe"], r["cagr_pct"], r["max_dd_pct"]))

    out = {"universe": [s for s, _ in frames], "window": OOS_START + "..", "cost_bps_rt": 4.0,
           "trials_added_by_this_test": 3, "results": {}}
    for k in ("hold", "rsi", "rsi_trail", "rsi_vol"):
        r = dict(res[k]); r.pop("daily", None)
        out["results"][k] = r

    def tstat(a, b):
        d = (res[a]["daily"] - res[b]["daily"]).dropna()
        return round(float(d.mean() / (d.std() / np.sqrt(len(d)))), 2) if len(d) > 60 and d.std() > 0 else None

    out["t_rsi_vs_hold"] = tstat("rsi", "hold")
    out["t_rsi_vol_vs_rsi"] = tstat("rsi_vol", "rsi")
    out["t_rsi_vol_vs_hold"] = tstat("rsi_vol", "hold")
    print("\nt(rsi     vs hold) =", out["t_rsi_vs_hold"])
    print("t(rsi_vol vs rsi ) =", out["t_rsi_vol_vs_rsi"], "  <- does the vol overlay add anything?")
    print("t(rsi_vol vs hold) =", out["t_rsi_vol_vs_hold"])

    # honest bar: prior ledger 140 trials + 3 objects here
    trials = 143
    from math import erf, sqrt
    def z_for(a):
        lo, hi = 0.0, 8.0
        for _ in range(80):
            mid = (lo + hi) / 2
            p = 0.5 * (1 + erf(mid / sqrt(2)))
            if 1 - p > a / 2:
                lo = mid
            else:
                hi = mid
        return round((lo + hi) / 2, 2)
    out["trials_total"] = trials
    out["bonferroni_bar_global"] = z_for(0.05 / trials)
    out["bonferroni_bar_class_24"] = z_for(0.05 / 24)
    print("\nhonest global bar (%d trials) = %s | FUTURES class bar (24 variants) = %s"
          % (trials, out["bonferroni_bar_global"], out["bonferroni_bar_class_24"]))

    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "reports", "2026-12-13-futures-combo-verification.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print("wrote", p)


if __name__ == "__main__":
    main()
