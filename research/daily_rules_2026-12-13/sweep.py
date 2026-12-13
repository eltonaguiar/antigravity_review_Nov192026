"""Strategy sweep: many pre-declared rule families, one honest verdict per class.

The class_scorecard answered "does one simple rule beat holding?". This asks a
harder question with a multiple-testing control built in:

  1. Every cell is scored inside a 60% "select" window and a 40% "confirm" window.
  2. The cell a class would pick is chosen ONLY on the select window.
  3. That cell's confirm number is compared against a luck bar: the Sharpe you
     should expect the best of K trials to reach from noise alone,
         bar = sqrt(2*ln K) / sqrt(years_in_confirm)
     (SE of a Sharpe estimate with a zero true edge is ~1/sqrt(years)).
  4. It must also beat buy-and-hold on the same confirm window.

A cell that clears both is a candidate for a forward test. Anything else is noise
with a nicer name. Nothing here is money-ready.

Rules used: t+1 entry (decide on close t, hold t+1), cost charged on |turnover| at
the class cost of record, long/flat only (cash earns zero, which flatters nothing).

Writes results/strategy_sweep.json, prints one table.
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

from class_scorecard import COST, LOCAL, YF, load_series, yf_series, sharpe, maxdd

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)
SPLIT = 0.6


# ---------------------------------------------------------------- rule families
def rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _hold_until(c: pd.Series, enter: pd.Series, exit_: pd.Series) -> pd.Series:
    state, out = 0.0, []
    for e, x in zip(enter.fillna(False).to_numpy(), exit_.fillna(False).to_numpy()):
        if state == 0.0 and e:
            state = 1.0
        elif state == 1.0 and x:
            state = 0.0
        out.append(state)
    return pd.Series(out, index=c.index)


def families(c: pd.Series) -> dict[str, pd.Series]:
    """Every cell: name -> target weight for the next day."""
    out: dict[str, pd.Series] = {}
    r1 = c.pct_change()

    # 1. time-series momentum: long while the lookback return is positive
    for lb in (21, 63, 126, 252):
        out[f"tsmom{lb}"] = (c.pct_change(lb) > 0).astype(float)

    # 2. moving-average cross
    for f, s in ((10, 50), (20, 100), (50, 200)):
        out[f"xover{f}_{s}"] = (c.rolling(f).mean() > c.rolling(s).mean()).astype(float)

    # 3. price above its own average (the classic filter)
    for n in (50, 100, 200):
        out[f"above_sma{n}"] = (c > c.rolling(n).mean()).astype(float)

    # 4. donchian breakout with a shorter exit channel
    for n, m in ((55, 20), (20, 10)):
        hi = c.rolling(n).max().shift(1)
        lo = c.rolling(m).min().shift(1)
        out[f"donch{n}_{m}"] = _hold_until(c, c > hi, c < lo)

    # 5. RSI(2) reversion, with and without a trend filter
    r2 = rsi(c, 2)
    out["rsi2"] = _hold_until(c, r2 < 10, r2 > 50)
    out["rsi2_trend"] = _hold_until(c, (r2 < 10) & (c > c.rolling(200).mean()), r2 > 50)

    # 6. bollinger reversion (20, 2)
    sma, sd = c.rolling(20).mean(), c.rolling(20).std()
    out["boll20_2"] = _hold_until(c, c < sma - 2 * sd, c > sma)

    # 7. five-day reversion: buy the bottom decile, hold one day
    r5 = c.pct_change(5)
    out["rev5_1d"] = (r5 < r5.rolling(252).quantile(0.10)).astype(float)

    # 8. inverse-vol sizing on a permanent long (a weighting, not a signal)
    vol = r1.rolling(20).std() * math.sqrt(252)
    out["voltarget15"] = (0.15 / vol.replace(0, np.nan)).clip(0, 1)

    # 9. nearness to the 52-week high
    out["near52w_high"] = (c > 0.95 * c.rolling(252).max()).astype(float)

    # 10. turn-of-month window (last 2 and first 3 trading days)
    idx = c.index
    dom = pd.Series(idx.day, index=idx)
    days_in_month = pd.Series(idx.days_in_month, index=idx)
    out["turn_of_month"] = ((dom <= 3) | (dom > days_in_month - 2)).astype(float)

    # 11. channel trend: enter above the 100-day average, leave on a 22-day low
    out["channel_100_22"] = _hold_until(c, c > c.rolling(100).mean(), c < c.rolling(22).min())

    # 12. slower reversion: 20-day z-score below -1, exit above 0
    z = (c - c.rolling(20).mean()) / c.rolling(20).std()
    out["zscore20_rev"] = _hold_until(c, z < -1.0, z > 0.0)
    return out


# ------------------------------------------------------------------- scoring
def net_returns(w: pd.Series, r1: pd.Series, cost_bps: float) -> pd.Series:
    p = w.shift(1).fillna(0.0)                       # weight held during day t
    turn = p.diff().abs().fillna(p.abs())
    return p * r1 - turn * (cost_bps / 1e4)


def split_stats(net: pd.Series, w: pd.Series) -> dict:
    n = len(net)
    cut = int(n * SPLIT)
    res = {}
    for tag, seg in (("select", net.iloc[:cut]), ("confirm", net.iloc[cut:])):
        seg = seg.replace([np.inf, -np.inf], np.nan)
        keep = seg.notna()
        r = seg[keep].to_numpy(dtype=float)
        p = w.shift(1).reindex(seg.index)[keep].fillna(0.0).to_numpy()
        traded = p != 0
        res[tag] = {
            "sharpe": round(sharpe(r), 3),
            "total": round(float(np.prod(1 + r) - 1), 4) if r.size else 0.0,
            "maxdd": round(maxdd(r), 4) if r.size else 0.0,
            "exposure": round(float(traded.mean()) if traded.size else 0.0, 3),
            "n_days": int(r.size),
        }
    res["years_confirm"] = round(res["confirm"]["n_days"] / 252.0, 2)
    return res


def luck_bar(k: int, years: float) -> float:
    """Sharpe the best of k noise trials reaches, for a confirm window of `years`."""
    if years <= 0.2:
        return 99.0
    return round(math.sqrt(2.0 * math.log(max(k, 2))) / math.sqrt(years), 3)


# ---------------------------------------------------------------------- main
def run_class(cls: str, items, cost_bps: float) -> dict:
    per_sym: dict[str, dict] = {}
    buy_hold: dict[str, dict] = {}
    for sym, s in items:
        if s is None or len(s) < 800:
            continue
        r1 = s.pct_change()
        fam = families(s)
        cells = {}
        for name, w in fam.items():
            net = net_returns(w, r1, cost_bps)
            cells[name] = split_stats(net, w)
        per_sym[sym] = {"bars": int(len(s)),
                        "start": str(s.index[0].date()), "end": str(s.index[-1].date()),
                        "cells": cells}
        bh = pd.Series(1.0, index=s.index)
        buy_hold[sym] = split_stats(net_returns(bh, r1, cost_bps), bh)

    if not per_sym:
        return {}

    k = len(next(iter(per_sym.values()))["cells"])
    years = float(np.mean([v["cells"]["tsmom21"]["years_confirm"] for v in per_sym.values()]))
    bar = luck_bar(k, years)

    # class-level mean per cell, computed separately on select and confirm
    names = list(next(iter(per_sym.values()))["cells"].keys())
    mean_sel = {n: float(np.mean([v["cells"][n]["select"]["sharpe"] for v in per_sym.values()]))
                for n in names}
    mean_con = {n: float(np.mean([v["cells"][n]["confirm"]["sharpe"] for v in per_sym.values()]))
                for n in names}
    bh_sel = float(np.mean([v["select"]["sharpe"] for v in buy_hold.values()]))
    bh_con = float(np.mean([v["confirm"]["sharpe"] for v in buy_hold.values()]))

    # the honest pick: choose on select only, then report what confirm says
    pick = max(mean_sel, key=mean_sel.get)
    pick_oos = mean_con[pick]
    return {
        "n_symbols": len(per_sym),
        "cost_bps_round_trip": cost_bps,
        "trials": k,
        "luck_bar_confirm_sharpe": bar,
        "buy_hold": {"select": round(bh_sel, 3), "confirm": round(bh_con, 3)},
        "picked_on_select": pick,
        "picked_select_sharpe": round(mean_sel[pick], 3),
        "picked_confirm_sharpe": round(pick_oos, 3),
        "picked_confirm_edge_vs_bh": round(pick_oos - bh_con, 3),
        "verdict": ("CANDIDATE" if (pick_oos > bar and pick_oos - bh_con > 0) else "NOISE"),
        "cells_confirm": {n: round(mean_con[n], 3) for n in sorted(mean_con, key=mean_con.get, reverse=True)},
        "symbols": per_sym,
        "buy_hold_by_symbol": buy_hold,
    }


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "split_select_fraction": SPLIT, "classes": {}}
    for cls, spec in LOCAL.items():
        items = [(sym, load_series(fp)) for sym, fp in spec]
        res = run_class(cls, items, COST[cls])
        if res:
            out["classes"][cls] = res
            print(f"{cls:10s} done  n={res['n_symbols']}  pick={res['picked_on_select']:16s} "
                  f"confirm={res['picked_confirm_sharpe']:+.2f}  bar={res['luck_bar_confirm_sharpe']:.2f}  "
                  f"{res['verdict']}", flush=True)
    for cls, tickers in YF.items():
        items = [(t, yf_series(t)) for t in tickers]
        res = run_class(cls, items, COST[cls])
        if res:
            out["classes"][cls] = res
            print(f"{cls:10s} done  n={res['n_symbols']}  pick={res['picked_on_select']:16s} "
                  f"confirm={res['picked_confirm_sharpe']:+.2f}  bar={res['luck_bar_confirm_sharpe']:.2f}  "
                  f"{res['verdict']}", flush=True)

    path = os.path.join(RESULTS, "strategy_sweep.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)

    print(f"\n{'class':10s} {'bh_sel':>6s} {'bh_con':>6s} {'pick':>16s} {'sel':>6s} {'con':>6s} "
          f"{'edge':>6s} {'bar':>5s}  verdict")
    for cls, r in out["classes"].items():
        print(f"{cls:10s} {r['buy_hold']['select']:6.2f} {r['buy_hold']['confirm']:6.2f} "
              f"{r['picked_on_select']:>16s} {r['picked_select_sharpe']:6.2f} "
              f"{r['picked_confirm_sharpe']:6.2f} {r['picked_confirm_edge_vs_bh']:+6.2f} "
              f"{r['luck_bar_confirm_sharpe']:5.2f}  {r['verdict']}")


if __name__ == "__main__":
    main()
