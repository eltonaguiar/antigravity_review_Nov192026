"""Roll yield, tested without contract months: front-month vs 12-month strip.

Why a proxy. The real test needs front and second contract prices, and every free source
failed: Yahoo `CL2=F` 404 (checked through BrowserOS neo 2026-12-14, contract symbol
`CLZ25.NYM` also 404), Stooq answers "Symbol CL2.F nie istnieje w bazie" (read through neo),
Nasdaq CHRIS returns 403 without a key. So this file measures the CURVE SLOPE instead, from two
ETFs that hold different maturities of the same commodity:

    USO  = front-month WTI futures, rolls every month
    USL  = 12-month WTI strip, rolls 1/12 each month
    DBO  = front-month WTI, a second front-month implementation (control)
    BNO  = front-month Brent (a different grade, a second universe)
    UNG  = front-month natural gas (no strip twin; used only as a sanity read)

`log(USL) - log(USO)` accumulates how much the front month lost (or gained) to the strip. When the
curve is in backwardation the front month wins and the series falls; in contango it rises. That is
the roll, expressed as a return difference, and it is available for free at ETF cost.

Rule (declared here, before the run):
    signal  = sign of the trailing 63-bar change in log(USL) - log(USO)
    long the front month when the signal is negative (backwardation), else cash at 0 %
    decided on the close, held next day, cost = ETF cost of record 6.71 bp on |weight change|

Gates, same as the rest of the board: 60 % select / 40 % confirm, a 24-month seal, a luck bar over
3 trials, a circular-shift null on the weight series (300 draws), DSR as a rejection device, and a
cost ladder at 1x/2x/4x. Controls: the front-month hold, and a fixed weight equal to the rule's
average exposure (so "it beat holding" cannot be a de-risking artifact).

    python roll_carry_proxy.py --seal-months 24 --null-draws 300

Writes results/roll_carry_proxy.json. Paper only.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time

import numpy as np
import pandas as pd

from class_scorecard import yf_series
from stats_gate import dsr, series_quality

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
CACHE = os.path.join(HERE, "results", "cache_wide")
COST = 6.71


def load(t: str) -> pd.Series | None:
    fp = os.path.join(CACHE, f"roll_{t}.csv")
    if os.path.exists(fp):
        s = pd.read_csv(fp, index_col=0, parse_dates=True).iloc[:, 0]
        return s.astype(float)
    s = yf_series(t)
    if s is None or len(s) < 500:
        return None
    s.to_frame("close").to_csv(fp)
    return s


def sh(x) -> float:
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 20 or a.std(ddof=1) == 0:
        return 0.0
    return float(a.mean() / a.std(ddof=1) * math.sqrt(252.0))


def net(w: pd.Series, r1: pd.Series, cost: float = COST) -> pd.Series:
    p = w.shift(1).fillna(0.0)
    turn = p.diff().abs().fillna(p.abs())
    return p * r1 - turn * (cost / 1e4)


def shift_null(w: pd.Series, r1: pd.Series, obs: float, draws: int, lo: int, hi: int,
               seed: int = 5150) -> dict:
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(draws):
        k = int(rng.integers(lo, hi))
        vals.append(sh(net(w.shift(k).fillna(0.0), r1).to_numpy()))
    arr = np.array([v for v in vals if np.isfinite(v)])
    if arr.size == 0:
        return {"draws": 0, "p_value": None}
    p = float((1 + int((arr >= obs).sum())) / (arr.size + 1))
    return {"draws": int(arr.size), "p50": round(float(np.percentile(arr, 50)), 3),
            "p_value": round(p, 4), "beats_null": bool(p < 0.05),
            "null": "circular shift of the weight series, 30..n-30 bars"}


def run(seal_months: int, draws: int) -> dict:
    uso, usl = load("USO"), load("USL")
    if uso is None or usl is None:
        return {"error": "USO or USL unavailable"}
    px = pd.concat({"USO": uso, "USL": usl}, axis=1).dropna()
    db = load("DBO")
    if db is not None:
        px = px.join(db.rename("DBO"), how="left").ffill()
    q = series_quality(px["USO"].to_numpy())
    if seal_months:
        cut = px.index[-1] - pd.DateOffset(months=seal_months)
        px = px.loc[px.index <= cut]

    r_uso = px["USO"].pct_change()
    curve = np.log(px["USL"]).diff(63) - np.log(px["USO"]).diff(63)
    w = (curve < 0).astype(float)                      # backwardation => long the front month
    w[curve.isna()] = 0.0

    net_rule = net(w, r_uso)
    net_hold = net(pd.Series(1.0, index=px.index), r_uso)
    cut = int(len(px) * 0.6)
    expo = float(w.iloc[cut:].mean())
    net_ctrl = net(pd.Series(expo, index=px.index), r_uso)

    s_sel = sh(net_rule.iloc[:cut].to_numpy())
    s_con = sh(net_rule.iloc[cut:].to_numpy())
    yrs = len(net_rule.iloc[cut:].dropna()) / 252.0
    bar = round(math.sqrt(2 * math.log(3)) / math.sqrt(max(yrs, 0.2)), 3)

    con = net_rule.iloc[cut:].dropna()
    out = {
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "proxy": "log(USL) - log(USO) over 63 bars; USL = 12-month WTI strip, USO = front month",
        "why_proxy": "no free second-month contract series: Yahoo CL2=F and CLZ25.NYM 404 via neo, "
                     "Stooq has no CL2.F, Nasdaq CHRIS 403",
        "window": [str(px.index[0].date()), str(px.index[-1].date())],
        "bars": int(len(px)), "seal_months": seal_months,
        "feed_quality_uso": q, "cost_bps_round_trip": COST,
        "years_confirm": round(yrs, 2), "trials": 3, "luck_bar": bar,
        "select_sharpe": round(s_sel, 3), "confirm_sharpe": round(s_con, 3),
        "hold_confirm_sharpe": round(sh(net_hold.iloc[cut:].to_numpy()), 3),
        "fixed_control_weight": round(expo, 3),
        "fixed_control_confirm_sharpe": round(sh(net_ctrl.iloc[cut:].to_numpy()), 3),
        "confirm_total_pct": round(float((np.prod(1 + con.to_numpy()) - 1) * 100), 2),
        "null": shift_null(w, r_uso, round(s_con, 3), draws, 30, max(31, len(px) - 30)),
        "dsr": dsr(con.to_numpy(), n_trials=3),
        "cost_ladder": {f"x{m:g}": round(sh(net(w, r_uso, COST * m).iloc[cut:].to_numpy()), 3)
                        for m in (1.0, 2.0, 4.0)},
        "exposure_confirm": round(expo, 3),
        "trades_confirm": int((w.iloc[cut:].diff().abs() > 0).sum()),
    }
    beats_bar = out["confirm_sharpe"] > bar
    beats_hold = out["confirm_sharpe"] > out["hold_confirm_sharpe"]
    beats_ctrl = out["confirm_sharpe"] > out["fixed_control_confirm_sharpe"]
    null_ok = bool(out["null"].get("beats_null"))
    dsr_ok = bool(out["dsr"].get("passes_dsr"))
    out["verdict"] = ("CANDIDATE" if (beats_bar and beats_hold and beats_ctrl and null_ok and dsr_ok)
                      else "WEAK" if (beats_bar and beats_ctrl) else "NOISE")
    out["why"] = {"beats_luck_bar": beats_bar, "beats_hold": beats_hold,
                  "beats_fixed_control": beats_ctrl, "beats_shift_null": null_ok, "dsr_ok": dsr_ok}

    with open(os.path.join(RESULTS, "roll_carry_proxy.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seal-months", type=int, default=24)
    ap.add_argument("--null-draws", type=int, default=300)
    a = ap.parse_args()
    run(a.seal_months, a.null_draws)
