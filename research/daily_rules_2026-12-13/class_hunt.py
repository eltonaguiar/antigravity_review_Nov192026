"""Per-class strategy hunt: one protocol, one verdict per class.

Run one class per process so the classes can be searched in parallel:

    python class_hunt.py --cls crypto
    python class_hunt.py --cls equity
    ...

Protocol (fixed before any run, same for every class):
  1. 24 rule cells from sweep.families, scored on the first 60% of each series.
  2. One cell per class is picked on the select window only (class mean Sharpe).
  3. It is judged on the last 40% (confirm): it must beat
       a) the luck bar sqrt(2 ln K)/sqrt(years) for K trials, and
       b) buy-and-hold of the same symbols on the same window.
  4. If it clears both, it faces a random-entry null: 300 books, same trade
     count and average holding, same window and cost. p = share of null books
     with a pooled profit factor at or above the rule's. The null is drawn TWICE:
     once uniformly (the old way) and once stratified on the same volatility
     decile, the same trend side and the same calendar month as the real entries,
     because a uniform null rewards a rule that only trades in a certain regime.
  4b. --seal-months N drops the last N months before anything is scored, so the
     sealed window is never read again.
  5. The class cost of record is charged on turnover, and the picked cell is
     also shown at 2x and 4x cost, so the reader sees the cost, not a label.

Writes results/hunt/<cls>.json. Nothing here sizes or trades.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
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

from class_scorecard import COST, load_series, yf_series, sharpe, maxdd
from sweep import families, net_returns
from challenger import trades_from_weights, pf_wr

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results", "hunt")
os.makedirs(RESULTS, exist_ok=True)
SPLIT = 0.6
NULL_DRAWS = 300
MIN_BARS = 700

LOCAL = {
    "fx": [("EURUSD", "data/forex/EURUSD.csv"), ("USDJPY", "data/forex/USDJPY.csv"),
           ("GBPUSD", "data/forex/GBPUSD.csv"), ("AUDUSD", "data/forex/AUDUSD.csv"),
           ("USDCAD", "data/forex/USDCAD.csv"), ("USDCHF", "data/forex/USDCHF.csv")],
    "futures": [("ES", "data/futures/ES=F.csv"), ("NQ", "data/futures/NQ=F.csv")],
    "commodity": [("GC", "data/commodity/GC.csv"), ("CL", "data/commodity/CL.csv"),
                  ("SI", "data/commodity/SI.csv"), ("HG", "data/commodity/HG.csv"),
                  ("NG", "data/commodity/NG.csv")],
}
YF = {
    "equity": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "XOM", "UNH"],
    "etf": ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "SPY", "QQQ"],
    "bond_etf": ["TLT", "IEF", "LQD", "HYG", "SHY"],
}
BINANCE = {
    "crypto": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
               "ADAUSDT", "DOGEUSDT", "AVAXUSDT", "LINKUSDT", "SHIBUSDT"],
    "meme": ["DOGEUSDT", "SHIBUSDT", "WIFUSDT"],
}
COST_OF_RECORD = {"equity": 12.07, "etf": 6.71, "bond_etf": 0.61, "fx": 7.53,
                  "crypto": 40.0, "futures": 8.0, "commodity": 12.0, "meme": 40.0}


def load_class(cls: str) -> list[tuple[str, pd.Series]]:
    out = []
    if cls in LOCAL:
        for sym, fp in LOCAL[cls]:
            s = load_series(fp)
            if s is not None and len(s) >= MIN_BARS:
                out.append((sym, s))
    elif cls in YF:
        for sym in YF[cls]:
            s = yf_series(sym)
            if s is not None and len(s) >= MIN_BARS:
                out.append((sym, s))
    elif cls in BINANCE:
        from binance_check import klines
        for sym in BINANCE[cls]:
            try:
                s = klines(sym)
            except Exception as exc:
                print(f"  [skip] {sym}: {exc}")
                continue
            if len(s) >= MIN_BARS:
                out.append((sym, s))
    return out


def is_continuous(w: pd.Series) -> bool:
    """A weighting rule (inverse vol) is not a trade list. Skip its trade stats."""
    return len(np.unique(np.round(w.fillna(0.0).to_numpy(), 6))) > 2


def clean_pf(st: dict) -> dict:
    """Keep the JSON valid: an infinite profit factor becomes None plus a flag."""
    if st.get("pf") is not None and not np.isfinite(st["pf"]):
        st = dict(st, pf=None, pf_infinite=True)
    return st


def strata(s: pd.Series, r_c: pd.Series, w_c: pd.Series, hold: int):
    """Bucket every possible entry day by volatility decile, trend side and month.

    Returns (keys, buckets, real_keys): keys[i] is the bucket of entry day i,
    buckets maps a bucket to the entry days in it, and real_keys are the buckets
    the rule actually entered from.
    """
    idx = r_c.index
    rv = r_c.rolling(20).std().rank(method="first")
    dec = pd.qcut(rv, 10, labels=False) if rv.notna().sum() > 30 else pd.Series(-1, index=idx)
    sma = s.rolling(200).mean().reindex(idx)
    trend = (s.reindex(idx) > sma).astype("float")
    keys, buckets = [], {}
    for i in range(max(0, len(r_c) - hold - 1)):
        d, tr = dec.iloc[i], trend.iloc[i]
        key = (int(d) if pd.notna(d) else -1, int(tr) if pd.notna(tr) else -1,
               int(idx[i].month))
        keys.append(key)
        buckets.setdefault(key, []).append(i)
    wv = w_c.fillna(0.0).to_numpy()
    last = min(len(wv), len(keys))
    real = [keys[i] for i in range(1, last) if wv[i] > 0 and wv[i - 1] <= 0]
    return keys, buckets, real


def strat_draw(rng, keys, buckets, real, pad: int = 3) -> int:
    """Draw an entry day from the same bucket as a real entry, relaxing if thin."""
    key = real[int(rng.integers(0, len(real)))]
    pool = buckets.get(key)
    if not pool or len(pool) < pad:
        pool = [i for i, k in enumerate(keys) if k[0] == key[0] and k[1] == key[1]]
    if not pool or len(pool) < pad:
        pool = [i for i, k in enumerate(keys) if k[1] == key[1]]
    if not pool:
        pool = list(range(len(keys)))
    return int(pool[int(rng.integers(0, len(pool)))])


def luck_bar(k: int, years: float) -> float:
    if years <= 0.2:
        return 99.0
    return round(math.sqrt(2.0 * math.log(max(k, 2))) / math.sqrt(years), 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cls", required=True)
    ap.add_argument("--null-draws", type=int, default=NULL_DRAWS)
    ap.add_argument("--seal-months", type=int, default=0,
                    help="drop the last N months before scoring (a sealed holdout)")
    args = ap.parse_args()
    cls = args.cls
    cost = COST_OF_RECORD[cls]

    series = load_class(cls)
    if not series:
        print(f"{cls}: no data")
        return
    sealed_until = None
    if args.seal_months > 0:
        ends = [s.index[-1] for _, s in series]
        sealed_until = max(ends) - pd.DateOffset(months=args.seal_months)
        series = [(sym, s[s.index <= sealed_until]) for sym, s in series
                  if (s.index <= sealed_until).sum() >= MIN_BARS]
        if not series:
            print(f"{cls}: nothing left after sealing {args.seal_months} months")
            return
        print(f"{cls}: sealed from {sealed_until.date()} onward", flush=True)
    print(f"{cls}: {len(series)} symbols, cost {cost} bp", flush=True)

    sel: dict[str, list[float]] = {}
    con: dict[str, list[float]] = {}
    bh_sel, bh_con, years = [], [], []
    per_sym = {}
    for sym, s in series:
        r1 = s.pct_change()
        fam = families(s)
        cut = int(len(s) * SPLIT)
        rows = {}
        for name, w in fam.items():
            net = net_returns(w, r1, cost).replace([np.inf, -np.inf], np.nan)
            a, b = net.iloc[:cut].dropna().to_numpy(), net.iloc[cut:].dropna().to_numpy()
            sh_a, sh_b = sharpe(a), sharpe(b)
            sel.setdefault(name, []).append(sh_a)
            con.setdefault(name, []).append(sh_b)
            rows[name] = {"select": round(sh_a, 3), "confirm": round(sh_b, 3)}
        hold = pd.Series(1.0, index=s.index)
        hnet = net_returns(hold, r1, cost).replace([np.inf, -np.inf], np.nan)
        bh_sel.append(sharpe(hnet.iloc[:cut].dropna().to_numpy()))
        bh_con.append(sharpe(hnet.iloc[cut:].dropna().to_numpy()))
        years.append(len(hnet.iloc[cut:].dropna()) / 252.0)
        per_sym[sym] = rows

    k = len(sel)
    yrs = float(np.mean(years))
    bar = luck_bar(k, yrs)
    mean_sel = {n: float(np.mean(v)) for n, v in sel.items()}
    mean_con = {n: float(np.mean(v)) for n, v in con.items()}
    pick = max(mean_sel, key=mean_sel.get)
    bh_con_mean = float(np.mean(bh_con))

    # pooled confirm trades for the picked cell, and the random-entry null
    pooled: dict[str, list[float]] = {}
    null_pfs: list[float] = []
    null_pfs_s: list[float] = []
    rng = np.random.default_rng(97)
    continuous = is_continuous(families(series[0][1])[pick])
    for sym, s in series if not continuous else []:
        r1 = s.pct_change()
        w = families(s)[pick]
        cut = int(len(s) * SPLIT)
        w_c, r_c = w.iloc[cut:], r1.iloc[cut:]
        for mult in (1.0, 2.0, 4.0):
            tr = trades_from_weights(net_returns(w_c, r_c, cost * mult), w_c)
            pooled.setdefault(f"x{mult:g}", []).extend(tr)
        held = w.shift(1).fillna(0.0).iloc[cut:].to_numpy()
        runs, cur = [], 0
        for h in held:
            if h > 0:
                cur += 1
            elif cur:
                runs.append(cur)
                cur = 0
        if cur:
            runs.append(cur)
        hold = max(1, int(round(np.mean(runs)))) if runs else 1
        n_trades = len(trades_from_weights(net_returns(w_c, r_c, cost), w_c))
        rr = r_c.fillna(0.0).to_numpy()
        cm = cost / 1e4
        keys, buckets, real_keys = strata(s, r_c, w_c, hold)
        for _ in range(args.null_draws):
            for strat in (False, True):
                book = []
                for _t in range(n_trades):
                    if len(rr) <= hold + 1:
                        break
                    if strat and real_keys and buckets:
                        i = strat_draw(rng, keys, buckets, real_keys)
                    else:
                        i = int(rng.integers(0, len(rr) - hold - 1))
                    book.append(float(np.prod(1 + rr[i + 1:i + 1 + hold])) * (1 - 2 * cm) - 1)
                st = pf_wr(book)
                if st["pf"] in (None, float("inf")):
                    continue
                (null_pfs_s if strat else null_pfs).append(st["pf"])

    pooled_out = {}
    for mult, tr in pooled.items():
        st = clean_pf(pf_wr(tr))
        pooled_out[mult] = {"n": st["n"], "pf": st["pf"], "wr": st["wr"],
                            "mean_pct": st["mean_pct"],
                            "pf_infinite": bool(st.get("pf_infinite", False))}
    if continuous:
        pooled_out = {}
        pooled_out["note"] = ("continuous-weight rule (inverse-vol): one long stretch per symbol, "
                              "so a per-trade profit factor would be meaningless. Judge on Sharpe only.")
    rule_pf = pooled_out.get("x1", {}).get("pf") if not continuous else None
    null = None
    if null_pfs and rule_pf is not None:
        arr = np.array(null_pfs)
        # honest p: (1 + #(null >= observed)) / (B + 1), never 0.000
        p = float((1 + int((arr >= rule_pf).sum())) / (len(arr) + 1))
        null = {"draws": len(null_pfs), "p05": round(float(np.percentile(arr, 5)), 3),
                "p50": round(float(np.percentile(arr, 50)), 3),
                "p95": round(float(np.percentile(arr, 95)), 3),
                "p_value": round(p, 4), "beats_null": bool(p < 0.05)}
        if null_pfs_s:
            arr_s = np.array(null_pfs_s)
            p_s = float((1 + int((arr_s >= rule_pf).sum())) / (len(arr_s) + 1))
            null.update({"p50_stratified": round(float(np.percentile(arr_s, 50)), 3),
                         "p_value_stratified": round(p_s, 4),
                         "beats_null_stratified": bool(p_s < 0.05),
                         "stratified_by": "vol decile x trend side x calendar month"})

    # the stricter of the two nulls is the one that decides
    null_ok = bool(null and (null.get("beats_null_stratified")
                             if "beats_null_stratified" in null else null["beats_null"]))
    verdict = "NOISE"
    if mean_con[pick] > bar and mean_con[pick] > bh_con_mean and null_ok:
        verdict = "CANDIDATE"
    elif mean_con[pick] > bar and mean_con[pick] > bh_con_mean:
        verdict = "WEAK"

    out = {"cls": cls, "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "cost_bps_round_trip": cost, "n_symbols": len(series),
           "seal_months": args.seal_months,
           "sealed_until": None if sealed_until is None else str(sealed_until.date()),
           "symbols": [s for s, _ in series], "years_confirm": round(yrs, 2),
           "trials": k, "luck_bar": bar,
           "buy_hold_confirm_sharpe": round(bh_con_mean, 3),
           "picked": pick, "picked_select_sharpe": round(mean_sel[pick], 3),
           "picked_confirm_sharpe": round(mean_con[pick], 3),
           "picked_confirm_edge_vs_bh": round(mean_con[pick] - bh_con_mean, 3),
           "pooled_by_cost": pooled_out, "null": null, "continuous_weight": bool(continuous),
           "verdict": verdict,
           "cells_confirm_ranked": {n: round(mean_con[n], 3)
                                    for n in sorted(mean_con, key=mean_con.get, reverse=True)},
           "per_symbol": per_sym}

    path = os.path.join(RESULTS, f"{cls}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"  picked {pick}: select {out['picked_select_sharpe']} confirm "
          f"{out['picked_confirm_sharpe']} (bar {bar}, bh {out['buy_hold_confirm_sharpe']})")
    if continuous:
        print(f"  pooled: {pooled_out['note']}")
    else:
        print(f"  pooled x1 {pooled_out['x1']} | x4 {pooled_out['x4']}")
    print(f"  null {null}")
    print(f"  VERDICT {verdict}  -> {path}")


if __name__ == "__main__":
    main()
