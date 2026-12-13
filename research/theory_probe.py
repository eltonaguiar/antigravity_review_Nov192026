#!/usr/bin/env python3
"""Exploratory probe of three 'proven' strategy families on 1000-bar daily data.

Families:
  1. 12-1 time-series momentum with a 10% vol target (cap 3x).
  2. Long-only volatility-target overlay (10% target, cap 3x).
  3. Crypto 2-week cross-sectional momentum, long top third / short bottom
     third, weekly rebalance, no size factor.

This is a screening probe, not a validation. It has no purged CV, PBO or DSR.
Costs are one-way bps and are applied to turnover.
"""
import argparse
import json
import math
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", message="Sorting by default when concatenating")

COST = {
    "equities": 26, "forex": 10, "commodities": 10, "futures": 5,
    "bonds": 5, "mutual_funds": 20, "crypto": 40,
}


def load(rows):
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close"])
    if df["ts"].max() > 1e12:
        df["ts"] = df["ts"] // 1000
    df["date"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(None).dt.normalize()
    df = df.drop_duplicates("date").sort_values("date").set_index("date")
    return df[["open", "high", "low", "close"]].astype(float)


def stats(r, periods=252):
    r = pd.Series(r).dropna()
    if len(r) < 30:
        return {}
    ann = r.mean() * periods
    vol = r.std() * math.sqrt(periods)
    sh = ann / vol if vol > 0 else float("nan")
    cum = (1 + r).cumprod()
    dd = ((cum - cum.cummax()) / cum.cummax()).min()
    return {
        "n": int(len(r)), "ann_pct": round(ann * 100, 2),
        "vol_pct": round(vol * 100, 2), "sharpe": round(sh, 2),
        "maxdd_pct": round(dd * 100, 1),
    }


def cost_ret(pos, ret, bps):
    turn = pos.diff().abs().fillna(pos.abs())
    return pos.shift(1) * ret - turn * bps / 10000.0, turn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="multi_ohlcv.json")
    ap.add_argument("--out", default="theory_probe_results.json")
    args = ap.parse_args()
    obj = json.load(open(args.data))
    results = {}
    series = {}

    for cls, syms in obj.items():
        tgt, cap = 0.10, 3.0
        ts_list, vol_list, bh_list = [], [], []
        for sym, rows in syms.items():
            df = load(rows)
            ret = df["close"].pct_change().fillna(0.0)
            vol = ret.rolling(20).std() * math.sqrt(252)
            lev = (tgt / vol.replace(0, np.nan)).clip(upper=cap).fillna(0.0)
            mom = df["close"].shift(21) / df["close"].shift(252) - 1
            sig = np.sign(mom).fillna(0.0)
            r_ts, _ = cost_ret(sig * lev, ret, COST[cls])
            r_vol, _ = cost_ret(lev, ret, COST[cls])
            ts_list.append(r_ts.rename(sym))
            vol_list.append(r_vol.rename(sym))
            bh_list.append(ret.rename(sym))
        ts = pd.concat(ts_list, axis=1).mean(axis=1, skipna=True)
        vo = pd.concat(vol_list, axis=1).mean(axis=1, skipna=True)
        bh = pd.concat(bh_list, axis=1).mean(axis=1, skipna=True)
        per = 365 if cls == "crypto" else 252
        results[cls] = {
            "tsmom_12_1_voltarget_net": stats(ts, per),
            "voltarget_overlay_net": stats(vo, per),
            "buy_hold_equal_weight": stats(bh, per),
        }
        series[cls + "_tsmom"] = ts
        series[cls + "_vol"] = vo
        series[cls + "_bh"] = bh

    crypto = obj["crypto"]
    close = pd.concat({s: load(rows)["close"] for s, rows in crypto.items()}, axis=1).dropna()
    ret = close.pct_change().fillna(0.0)
    mom10 = close / close.shift(10) - 1
    rank = mom10.rank(axis=1, pct=True)
    raw = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    raw[rank >= 2 / 3] = 1.0
    raw[rank <= 1 / 3] = -1.0
    gross = raw.abs().sum(axis=1).replace(0, np.nan)
    w = raw.div(gross, axis=0).fillna(0.0)
    mask_arr = np.repeat(((np.arange(len(w)) % 5) == 0)[:, None], len(w.columns), axis=1)
    w_held = w.where(pd.DataFrame(mask_arr, index=w.index, columns=w.columns)).ffill().fillna(0.0)
    turn_xs = w_held.diff().abs().sum(axis=1).fillna(w_held.abs().sum(axis=1))
    r_xs = (w_held.shift(1) * ret).sum(axis=1) - turn_xs * COST["crypto"] / 10000.0
    results["crypto_cross_sectional_2wk"] = stats(r_xs, 365)
    series["crypto_xs"] = r_xs

    ts_all = pd.concat([series[c + "_tsmom"] for c in obj], axis=1).mean(axis=1, skipna=True)
    vol_all = pd.concat([series[c + "_vol"] for c in obj], axis=1).mean(axis=1, skipna=True)
    combo = pd.concat([ts_all.rename("tsmom"), vol_all.rename("vol"), r_xs.rename("crypto_xs")], axis=1).dropna().mean(axis=1)
    results["combination_equal_weight"] = stats(combo, 252)
    results["component_tsmom_all"] = stats(ts_all, 252)
    results["component_vol_all"] = stats(vol_all, 252)
    results["component_crypto_xs"] = stats(r_xs, 365)
    results["_notes"] = {
        "cost_bps_one_way": COST,
        "tsmom": "sign(12m-1m) * min(10%/20d vol, 3), next-bar",
        "vol_overlay": "min(10%/20d vol,3) long-only",
        "crypto_xs": "2-week cross-sectional long/short top/bottom third, weekly hold, no size factor",
        "caveat": "exploratory; no purged CV, no PBO, no DSR; mutual fund OHLC is flat",
    }
    text = json.dumps(results, indent=2)
    print(text)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
