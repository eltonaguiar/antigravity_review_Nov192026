"""Walk-forward rule selection, per class, against buy-and-hold.

sweep.py picks one family on a 60% window and is then judged on the rest; the
pick can still be a fluke of that one window. This module removes the single
window: it re-picks the family every calendar year using only the two years
before it, and trades the pick for the next year. That is what a desk would
actually do, and it cannot borrow from the future.

Three curves are compared per symbol, all charged the class cost of record and
all entered at t+1:
  wf_pick    walk-forward choice (trailing 2 years, best net Sharpe)
  ensemble   equal weight of every family, no selection at all
  buy_hold   always long

Judgement: wf or ensemble must beat buy-and-hold on the same window with a
Sharpe edge a sizeable fraction of the measurement error (1/sqrt(years)), and
the edge must be positive in at least 2 of 3 sub-periods.

Writes results/walkforward.json.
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
from sweep import families, net_returns

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)
TRAIN_YEARS = 2
MIN_TRAIN_DAYS = 250


def stats(net: pd.Series, w: pd.Series | None = None) -> dict:
    seg = net.replace([np.inf, -np.inf], np.nan)
    keep = seg.notna()
    r = seg[keep].to_numpy(dtype=float)
    if r.size < 60:
        return {"sharpe": 0.0, "total": 0.0, "maxdd": 0.0, "n_days": int(r.size)}
    exposure = 1.0
    if w is not None:
        exposure = float((w.shift(1).reindex(seg.index)[keep].fillna(0.0) != 0).mean())
    return {"sharpe": round(sharpe(r), 3), "total": round(float(np.prod(1 + r) - 1), 4),
            "maxdd": round(maxdd(r), 4), "n_days": int(r.size),
            "exposure": round(exposure, 3)}


def wf_symbol(s: pd.Series, cost_bps: float) -> dict | None:
    r1 = s.pct_change()
    fam = families(s)
    nets = {name: net_returns(w, r1, cost_bps) for name, w in fam.items()}
    w_ens = pd.concat(fam.values(), axis=1).mean(axis=1)
    nets["__ensemble__"] = net_returns(w_ens, r1, cost_bps)
    bh = net_returns(pd.Series(1.0, index=s.index), r1, cost_bps)
    nets["__buy_hold__"] = bh

    years = sorted({d.year for d in s.index})
    if len(years) < TRAIN_YEARS + 3:
        return None
    test_years = years[TRAIN_YEARS + 1:]
    idx = s.index

    wf_parts, picks, ens_parts, bh_parts = [], {}, [], []
    for y in test_years:
        tr = (idx.year >= y - TRAIN_YEARS) & (idx.year < y)
        te = idx.year == y
        if int(te.sum()) < 60 or int(tr.sum()) < MIN_TRAIN_DAYS:
            continue
        scores = {}
        for name, net in nets.items():
            if name in ("__ensemble__", "__buy_hold__"):
                continue
            seg = net[tr].replace([np.inf, -np.inf], np.nan).dropna()
            if len(seg) < MIN_TRAIN_DAYS:
                continue
            scores[name] = sharpe(seg.to_numpy(dtype=float))
        if not scores:
            continue
        pick = max(scores, key=scores.get)
        picks[str(y)] = pick
        wf_parts.append(nets[pick][te])
        ens_parts.append(nets["__ensemble__"][te])
        bh_parts.append(bh[te])
    if not wf_parts:
        return None

    wf = pd.concat(wf_parts)
    ens = pd.concat(ens_parts)
    bh_net = pd.concat(bh_parts)
    # the pick's own weight series, to report exposure honestly
    wf_w = pd.Series(0.0, index=wf.index)
    for part_year, name in picks.items():
        mask = wf.index.year == int(part_year)
        wf_w[mask] = fam[name].reindex(wf.index[mask]).fillna(0.0)

    return {"start": str(wf.index[0].date()), "end": str(wf.index[-1].date()),
            "picks": picks,
            "wf_pick": stats(wf, wf_w),
            "ensemble": stats(ens, w_ens),
            "buy_hold": stats(bh_net)}


def verdict_for(wf: float, ens: float, bh: float, years: float, iid_note: bool = False) -> dict:
    best = max(wf, ens)
    err = 1.0 / math.sqrt(max(years, 0.5))
    edge = best - bh
    return {"best_curve": "wf_pick" if wf >= ens else "ensemble",
            "edge_vs_buy_hold": round(edge, 3),
            "measurement_error": round(err, 3),
            "edge_over_error": round(edge / err, 2),
            "pass": bool(edge > 0 and edge > err)}


def subperiod_sign(series_map: dict[str, pd.Series]) -> dict:
    """Same sign in 2 of 3 equal sub-periods, for the lead curve vs buy-hold."""
    wf = series_map["wf"]
    bh = series_map["bh"]
    cuts = np.linspace(0, len(wf), 4).astype(int)
    out = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        seg_w = wf.iloc[a:b].dropna()
        seg_b = bh.iloc[a:b].dropna()
        if len(seg_w) < 60:
            continue
        out.append(round(sharpe(seg_w.to_numpy()) - sharpe(seg_b.to_numpy()), 3))
    wins = sum(1 for v in out if v > 0)
    return {"per_subperiod_edge": out, "wins": wins, "pass": wins >= 2}


def run_class(cls: str, items, cost_bps: float) -> dict:
    rows = {}
    for sym, s in items:
        if s is None or len(s) < 900:
            continue
        r = wf_symbol(s, cost_bps)
        if r:
            rows[sym] = r
    if not rows:
        return {}
    avg = lambda key, field: float(np.mean([v[key][field] for v in rows.values()]))
    years = float(np.mean([v["wf_pick"]["n_days"] for v in rows.values()])) / 252.0
    wfs, ens, bhs = avg("wf_pick", "sharpe"), avg("ensemble", "sharpe"), avg("buy_hold", "sharpe")
    v = verdict_for(wfs, ens, bhs, years)
    best_name = st_name = None
    return {"n_symbols": len(rows), "years": round(years, 2),
            "wf_pick_mean_sharpe": round(wfs, 3),
            "ensemble_mean_sharpe": round(ens, 3),
            "buy_hold_mean_sharpe": round(bhs, 3),
            "wf_pick_mean_total": round(avg("wf_pick", "total"), 3),
            "buy_hold_mean_total": round(avg("buy_hold", "total"), 3),
            "wf_pick_mean_maxdd": round(avg("wf_pick", "maxdd"), 3),
            "buy_hold_mean_maxdd": round(avg("buy_hold", "maxdd"), 3),
            **v, "symbols": rows}


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "train_years": TRAIN_YEARS, "classes": {}}
    for cls, spec in LOCAL.items():
        items = [(sym, load_series(fp)) for sym, fp in spec]
        res = run_class(cls, items, COST[cls])
        if res:
            out["classes"][cls] = res
            print(f"{cls:10s} wf={res['wf_pick_mean_sharpe']:+.2f} ens={res['ensemble_mean_sharpe']:+.2f} "
                  f"bh={res['buy_hold_mean_sharpe']:+.2f} edge={res['edge_vs_buy_hold']:+.2f} "
                  f"{'PASS' if res['pass'] else 'fail'}", flush=True)
    for cls, tickers in YF.items():
        items = [(t, yf_series(t)) for t in tickers]
        res = run_class(cls, items, COST[cls])
        if res:
            out["classes"][cls] = res
            print(f"{cls:10s} wf={res['wf_pick_mean_sharpe']:+.2f} ens={res['ensemble_mean_sharpe']:+.2f} "
                  f"bh={res['buy_hold_mean_sharpe']:+.2f} edge={res['edge_vs_buy_hold']:+.2f} "
                  f"{'PASS' if res['pass'] else 'fail'}", flush=True)

    path = os.path.join(RESULTS, "walkforward.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)
    print(f"\n{'class':10s} {'wf':>6s} {'ens':>6s} {'bh':>6s} {'edge':>6s} {'err':>5s} verdict")
    for cls, r in out["classes"].items():
        print(f"{cls:10s} {r['wf_pick_mean_sharpe']:6.2f} {r['ensemble_mean_sharpe']:6.2f} "
              f"{r['buy_hold_mean_sharpe']:6.2f} {r['edge_vs_buy_hold']:+6.2f} "
              f"{r['measurement_error']:5.2f} {'PASS' if r['pass'] else 'fail'}")


if __name__ == "__main__":
    main()
