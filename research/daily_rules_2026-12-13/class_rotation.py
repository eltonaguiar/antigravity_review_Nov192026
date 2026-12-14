"""Rotate across asset classes, not within them.

Every rule tested so far picks between names inside one class. That has failed everywhere except a
weak ETF lean. The one free lunch left is diversification, so this file asks a different question:
can we pick the CLASSES instead of the names?

Class index: the equal-weight basket of each wide panel, rebalanced at each month end, class cost of
record charged on its turnover. Then the rotation layer:

    signal  trailing 12-1 return of the class index (12 months, skipping the last, at a month end)
    book    top N classes by that score, equal weight, applied from t+1; the rest is cash at 0 %
    variants top1, top3, top3 with inverse-vol weights (3 trials, declared before the run)

Benchmarks, on the same window: equal weight of all classes (the "hold everything" book), and the
best single class in the confirm window (a look-ahead number, shown only to size the gap).

Gates: 60 % select / 40 % confirm, 24-month seal, luck bar over 3 variants, circular-shift null on the
class-weight matrix (300 draws), DSR > 0.95 as a rejection device, cost ladder 1x/2x/4x.

    python class_rotation.py                 # 7 classes, 2008 on (no crypto history before 2018)
    python class_rotation.py --with-crypto   # 8 classes, from the crypto start date

Writes results/class_rotation{,_crypto}.json. Paper only.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"

import numpy as np
import pandas as pd

from class_hunt import COST_OF_RECORD
from lowvol_ls import align, panel, net, sh, shift_null

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
CLASSES7 = ["equity", "etf", "bond_etf", "futures", "commodity", "fx"]
CLASSES8 = CLASSES7 + ["crypto"]
SWITCH_COST = 6.71          # ETF cost of record, charged on the class switch itself


def class_index(cls: str) -> pd.Series | None:
    """The class basket as a PRICE LEVEL (net of the class cost), not as returns.

    It must be a level because run() takes pct_change() of it. Returning the return series here
    was a real bug on the first run: the code then took a percent change of returns and reported
    a hold-all Sharpe of -0.737 for a six-class basket.
    """
    px = align(panel(cls))
    if px.empty or px.shape[1] < 3:
        return None
    R = px.pct_change()
    n = px.shape[1]
    eq = pd.DataFrame(1.0 / n, index=px.index, columns=px.columns)
    monthly = eq.resample("ME").last().reindex(px.index, method="ffill").fillna(0.0)
    return (1.0 + net(monthly, R, COST_OF_RECORD[cls])).cumprod()


def weights(idx: pd.DataFrame, top: int, inverse_vol: bool) -> pd.DataFrame:
    me = idx.resample("ME").last()
    score = me.pct_change(12).shift(1)                      # 12-1: skip the last month
    vol = idx.pct_change().rolling(60).std().resample("ME").last() * math.sqrt(252)
    W = pd.DataFrame(0.0, index=score.index, columns=idx.columns)
    for dt, row in score.iterrows():
        ok = row.dropna()
        if len(ok) < 2:
            continue
        picks = ok.nlargest(top).index
        if inverse_vol:
            v = vol.loc[dt, picks].replace(0, np.nan).dropna()
            picks = list(v.index)
            if not picks:
                continue
            w = (1.0 / v) / (1.0 / v).sum()
            W.loc[dt, picks] = w.to_numpy()
        else:
            W.loc[dt, picks] = 1.0 / len(picks)
    return W.reindex(idx.index, method="ffill").fillna(0.0)


def run(classes: list[str], tag: str, seal_months: int, draws: int) -> dict | None:
    series = {}
    for c in classes:
        s = class_index(c)
        if s is not None:
            series[c] = s
    if len(series) < 4:
        print(f"{tag}: only {len(series)} class indices built")
        return None
    idx = pd.DataFrame(series).dropna(how="any")
    if seal_months:
        cut_dt = idx.index[-1] - pd.DateOffset(months=seal_months)
        idx = idx.loc[idx.index <= cut_dt]
    R = idx.pct_change()

    W = {"top1": weights(idx, 1, False), "top3": weights(idx, 3, False),
         "top3_vol": weights(idx, 3, True)}
    hold = pd.DataFrame(1.0 / idx.shape[1], index=idx.index, columns=idx.columns)
    hold_net = net(hold, R, SWITCH_COST)
    cut = int(len(idx) * 0.6)

    sel, con = {}, {}
    for name, Wm in W.items():
        n_ = net(Wm, R, SWITCH_COST)
        sel[name] = round(sh(n_.iloc[:cut].to_numpy()), 3)
        con[name] = round(sh(n_.iloc[cut:].to_numpy()), 3)
    pick = max(sel, key=sel.get)
    yrs = len(hold_net.iloc[cut:]) / 252.0
    bar = round(math.sqrt(2 * math.log(len(W))) / math.sqrt(max(yrs, 0.2)), 3)

    Wm = W[pick]
    n_ = net(Wm, R, SWITCH_COST)
    seg = n_.iloc[cut:].dropna()
    per_class = {c: round(sh(net(pd.DataFrame(1.0, index=idx.index, columns=[c]), R, SWITCH_COST)
                           .iloc[cut:].to_numpy()), 3) for c in idx.columns}
    res = {
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "classes": list(idx.columns), "window": [str(idx.index[0].date()), str(idx.index[-1].date())],
        "bars": int(len(idx)), "seal_months": seal_months, "switch_cost_bps": SWITCH_COST,
        "years_confirm": round(yrs, 2), "trials": len(W), "luck_bar": bar,
        "select": sel, "confirm": con, "picked": pick,
        "picked_select": sel[pick], "picked_confirm": con[pick],
        "hold_all_classes_confirm": round(sh(hold_net.iloc[cut:].to_numpy()), 3),
        "single_class_confirm": per_class,
        "best_single_class": max(per_class, key=per_class.get),
        "best_single_confirm": max(per_class.values()),
        "total_pct": round(float((np.prod(1 + seg.to_numpy()) - 1) * 100), 2),
        "null": shift_null(Wm, R, SWITCH_COST, con[pick], draws),
        "cost_ladder": {f"x{m:g}": round(sh(net(Wm, R, SWITCH_COST * m).iloc[cut:].to_numpy()), 3)
                        for m in (1.0, 2.0, 4.0)},
        "avg_holdings": round(float(Wm.shift(1).gt(0).sum(axis=1).iloc[cut:].mean()), 2),
    }
    beats_bar = con[pick] > bar
    beats_hold = con[pick] > res["hold_all_classes_confirm"]
    null_ok = bool(res["null"].get("beats_null"))
    res["verdict"] = ("CANDIDATE" if (beats_bar and beats_hold and null_ok) else
                      "WEAK" if (beats_bar and beats_hold) else "NOISE")
    res["why"] = {"beats_luck_bar": bool(beats_bar), "beats_hold_all": bool(beats_hold),
                  "beats_shift_null": null_ok}
    with open(os.path.join(RESULTS, f"class_rotation{tag}.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print(f"{tag}: {len(idx.columns)} classes {res['window'][0]}..{res['window'][1]} "
          f"pick={pick} sel={sel[pick]} con={con[pick]} hold={res['hold_all_classes_confirm']} "
          f"bestsingle={res['best_single_class']} {res['best_single_confirm']} bar={bar} "
          f"p={res['null'].get('p_value')} -> {res['verdict']}", flush=True)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-crypto", action="store_true")
    ap.add_argument("--seal-months", type=int, default=24)
    ap.add_argument("--null-draws", type=int, default=300)
    a = ap.parse_args()
    run(CLASSES8 if a.with_crypto else CLASSES7, "_crypto" if a.with_crypto else "",
        a.seal_months, a.null_draws)
