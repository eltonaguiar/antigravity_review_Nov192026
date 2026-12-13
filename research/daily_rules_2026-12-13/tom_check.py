"""Turn-of-month check on equities: the cheapest anomaly left to test.

The idea: hold from the last trading day of the month to the third trading day of
the next, cash otherwise. Turnover is about 24 trades a year, so at 6.71 bp per
round trip the cost is ~1.6 bp a year. That is the one setting where a weak
seasonal effect can survive.

Judged the same way as everything else: 60% select, 40% confirm, against
buy-and-hold of the same instrument, and against a random-window null (same
number of days held, drawn at random) at 300 draws.

Writes results/tom_check.json.
"""
from __future__ import annotations

import json
import math
import os
import time

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"
try:
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

import numpy as np
import pandas as pd

from class_scorecard import yf_series

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
COST = 6.71
SPLIT = 0.6
DRAWS = 300
rng = np.random.default_rng(41)


def sharpe(x: np.ndarray) -> float:
    if len(x) < 60 or x.std(ddof=1) == 0:
        return 0.0
    return float(x.mean() / x.std(ddof=1) * math.sqrt(252.0))


def tom_mask(idx: pd.DatetimeIndex) -> pd.Series:
    dom = pd.Series(idx.day, index=idx)
    dim = pd.Series(idx.days_in_month, index=idx)
    # last 1 day of the month plus the first 3 of the next: 4 days a month
    return ((dom > dim - 2) | (dom <= 3)).astype(float)


def run(px: pd.Series, mask: pd.Series, trend: pd.Series | None, cost: float,
        cash: pd.Series | None = None) -> pd.Series:
    """Weight 1 on the held days, and CASH YIELD on the days out of the market.

    Leaving cash at zero would flatter buy-and-hold, which is invested all the
    time, so this pays the T-bill rate on the flat days.
    """
    w = mask.copy()
    if trend is not None:
        w = w * trend
    r1 = px.pct_change()
    held = w.shift(1).fillna(0.0)
    turn = held.diff().abs().fillna(held.abs())
    out = held * r1 - turn * (cost / 1e4)
    if cash is not None:
        out = out + (1 - held) * cash.reindex(out.index).fillna(0.0)
    return out


def cash_yield(idx: pd.DatetimeIndex) -> pd.Series:
    """Daily cash return from the 13-week T-bill yield (^IRX, in percent)."""
    try:
        s = yf_series("^IRX")
    except Exception:
        s = None
    if s is None or s.empty:
        return pd.Series(0.0, index=idx)
    y = s.reindex(idx).ffill().bfill().fillna(0.0) / 100.0
    return (1 + y) ** (1 / 252.0) - 1


def main() -> None:
    closes = {}
    for t in SECTORS + ["SPY"]:
        s = yf_series(t)
        if s is not None and len(s) > 800:
            closes[t] = s
    m = pd.DataFrame(closes).dropna()
    if m.empty:
        print("no data")
        return
    idx = m.index
    mask = tom_mask(idx)
    cash = cash_yield(idx)
    eqw_px = m[[c for c in m.columns if c != "SPY"]].mean(axis=1)
    above = {c: (m[c] > m[c].rolling(200).mean()).astype(float) for c in m.columns}

    series = {
        "spy_tom": run(m["SPY"], mask, None, COST, cash),
        "spy_tom_trend": run(m["SPY"], mask, above["SPY"], COST, cash),
        "spy_hold": run(m["SPY"], pd.Series(1.0, index=idx), None, COST, cash),
        "eqw_tom": run(eqw_px, mask, None, COST, cash),
        "eqw_hold": run(eqw_px, pd.Series(1.0, index=idx), None, COST, cash),
        "spy_tom_nocash": run(m["SPY"], mask, None, COST, None),
        "spy_hold_nocash": run(m["SPY"], pd.Series(1.0, index=idx), None, COST, None),
    }
    out_cash_mean = float(cash.mean() * 252)
    print(f"cash yield used: {out_cash_mean:.2%} a year (mean over the sample)")
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "tickers": list(m.columns), "start": str(idx[0].date()), "end": str(idx[-1].date()),
           "bars": int(len(m)), "cost_bps_round_trip": COST,
           "cash_yield_annual": round(out_cash_mean, 4), "rows": {}}
    for name, r in series.items():
        r = r.dropna()
        cut = int(len(r) * SPLIT)
        sel, con = r.iloc[:cut], r.iloc[cut:]
        expo = 1.0 if "hold" in name else round(float(mask.reindex(r.index).mean()), 3)
        out["rows"][name] = {
            "select_sharpe": round(sharpe(sel.to_numpy()), 3),
            "confirm_sharpe": round(sharpe(con.to_numpy()), 3),
            "confirm_total": round(float((1 + con).prod() - 1), 4),
            "exposure": expo,
        }

    # null for the TOM rule: the same number of held days, drawn at random,
    # paid the same cash yield and charged the same cost on each flip
    r1_all = m["SPY"].pct_change().reindex(idx).fillna(0.0).to_numpy()
    cash_all = cash.reindex(idx).fillna(0.0).to_numpy()
    n_hold = int(mask.sum())
    cut_i = int(len(idx) * SPLIT)
    null_sh = []
    for _ in range(DRAWS):
        h = np.zeros(len(idx))
        h[rng.choice(len(idx), size=n_hold, replace=False)] = 1.0
        turn = np.abs(np.diff(np.concatenate([[0.0], h])))
        seg = (h * r1_all + (1 - h) * cash_all - turn * COST / 1e4)[cut_i:]
        if seg.std(ddof=1):
            null_sh.append(sharpe(seg))
    if null_sh:
        arr = np.array(null_sh)
        v = out["rows"]["spy_tom"]["confirm_sharpe"]
        out["null"] = {"draws": len(null_sh),
                       "p05": round(float(np.percentile(arr, 5)), 3),
                       "p50": round(float(np.percentile(arr, 50)), 3),
                       "p95": round(float(np.percentile(arr, 95)), 3),
                       "p_value": round(float((arr >= v).mean()), 3),
                       "beats_null": bool((arr >= v).mean() < 0.05)}

    path = os.path.join(RESULTS, "tom_check.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    print(f"\n{m.shape[1]} tickers, {len(m)} bars, {out['start']} -> {out['end']}, cost {COST} bp")
    print(f"{'series':16s} {'select':>7s} {'confirm':>8s} {'total':>8s} {'expo':>6s}")
    for name, r in out["rows"].items():
        print(f"{name:16s} {r['select_sharpe']:7.2f} {r['confirm_sharpe']:8.2f} "
              f"{r['confirm_total']:+8.1%} {r['exposure']:6.2f}")
    if "null" in out:
        n = out["null"]
        print(f"null p05/p50/p95 {n['p05']}/{n['p50']}/{n['p95']} "
              f"spy_tom {out['rows']['spy_tom']['confirm_sharpe']} p={n['p_value']} beats={n['beats_null']}")
    print("wrote", path)


if __name__ == "__main__":
    main()
