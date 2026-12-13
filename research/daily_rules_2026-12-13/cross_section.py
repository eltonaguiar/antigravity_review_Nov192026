"""Cross-sectional momentum: the one family the literature says survives cost.

Every rule in sweep.py reads one price series. Cross-sectional momentum reads a
panel: buy what has been strong relative to its peers, monthly, and hold. It is a
different information source, so it is the fair way to ask "can we beat the best
per class?" after the single-series families came back as noise.

Rules, all pre-declared:
  score      12-month return, skipping the last month (12-1, avoids short reversal)
  book       long the top third of the class, equal weight
  rebalance  last trading day of each calendar month, entered next day (t+1)
  cost       class cost of record, charged on |weight change| every rebalance

Benchmarks on the same window:
  basket     equal weight, buy and hold, every name in the class
  spy        buy and hold SPY (the real alternative for a USD account)

Pass rule: beat the basket by more than the measurement error (1/sqrt(years)),
and the edge must be positive in 2 of 3 sub-periods.

Writes results/cross_section.json.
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

from class_scorecard import COST, load_series, yf_series, sharpe, maxdd

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)

UNIVERSE = {
    "equity": ["AAPL", "MSFT", "JPM", "XOM", "JNJ", "PG", "KO", "WMT", "CVX", "HD"],
    "bond_etf": ["TLT", "IEF", "LQD", "HYG", "SHY", "TIP"],
}
LOCAL_UNIVERSE = {
    "crypto": [("BTC", "data/crypto/BTC_USD.csv"), ("ETH", "data/crypto/ETH_USD.csv"),
               ("SOL", "data/crypto/SOL_USD.csv"), ("BNB", "data/crypto/BNB_USD.csv"),
               ("XRP", "data/crypto/XRP_USD.csv"), ("ADA", "data/crypto/ADA_USD.csv")],
    "fx": [("EURUSD", "data/forex/EURUSD.csv"), ("USDJPY", "data/forex/USDJPY.csv"),
           ("GBPUSD", "data/forex/GBPUSD.csv")],
    "commodity": [("GC", "data/commodity/GC.csv"), ("CL", "data/commodity/CL.csv"),
                  ("SI", "data/commodity/SI.csv")],
}


def load_panel(tickers: list[str]) -> pd.DataFrame:
    cols = {}
    for t in tickers:
        s = yf_series(t)
        if s is not None and len(s) > 800:
            cols[t] = s
    if not cols:
        return pd.DataFrame()
    return pd.DataFrame(cols).dropna(how="all")


def load_local_panel(spec) -> pd.DataFrame:
    cols = {}
    for name, fp in spec:
        s = load_series(fp)
        if s is not None and len(s) > 800:
            cols[name] = s
    return pd.DataFrame(cols).dropna(how="all") if cols else pd.DataFrame()


def monthly_weights(px: pd.DataFrame, top_frac: float = 1 / 3) -> pd.DataFrame:
    """Target weights at each month end, held until the next month end."""
    me = px.resample("ME").last()                     # month-end prices
    score = me.pct_change(12).shift(1)                # 12-1: skip the last month
    w = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    k = max(1, int(round(len(px.columns) * top_frac)))
    for dt, row in score.iterrows():
        ok = row.dropna()
        if len(ok) < 2:
            continue
        picks = ok.nlargest(k).index
        w.loc[dt, picks] = 1.0 / len(picks)
    return w.reindex(px.index, method="ffill").fillna(0.0)


def to_daily(w: pd.DataFrame, r1: pd.DataFrame, cost_bps: float) -> pd.Series:
    p = w.shift(1).fillna(0.0)                        # hold next day
    turn = p.diff().abs().sum(axis=1).fillna(p.abs().sum(axis=1))
    gross = (p * r1).sum(axis=1)
    return gross - turn * (cost_bps / 1e4)


def stats(net: pd.Series, w: pd.Series | None = None) -> dict:
    net = net.replace([np.inf, -np.inf], np.nan).dropna()
    if len(net) < 60:
        return {"sharpe": 0.0, "total": 0.0, "maxdd": 0.0, "n_days": int(len(net))}
    r = net.to_numpy(dtype=float)
    return {"sharpe": round(sharpe(r), 3), "total": round(float(np.prod(1 + r) - 1), 4),
            "maxdd": round(maxdd(r), 4), "n_days": int(len(r)),
            "years": round(len(r) / 252.0, 2)}


def subperiod_edges(net: pd.Series, bench: pd.Series) -> list[float]:
    j = pd.concat([net, bench], axis=1).dropna()
    if len(j) < 180:
        return []
    cuts = np.linspace(0, len(j), 4).astype(int)
    out = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        seg = j.iloc[a:b]
        out.append(round(sharpe(seg.iloc[:, 0].to_numpy()) - sharpe(seg.iloc[:, 1].to_numpy()), 3))
    return out


def run_class(cls: str, px: pd.DataFrame, cost_bps: float, spy: pd.Series | None) -> dict:
    if px.empty or px.shape[1] < 3:
        return {}
    r1 = px.pct_change()
    w = monthly_weights(px)
    net = to_daily(w, r1, cost_bps)

    eq_w = pd.DataFrame(1.0 / px.shape[1], index=px.index, columns=px.columns)
    basket = to_daily(eq_w, r1, cost_bps)

    res = {"symbols": list(px.columns), "start": str(px.index[0].date()),
           "end": str(px.index[-1].date()),
           "momentum": stats(net), "basket": stats(basket)}
    if spy is not None:
        bench = spy.reindex(px.index).ffill().pct_change()
        res["spy"] = stats(bench)

    edge = res["momentum"]["sharpe"] - res["basket"]["sharpe"]
    years = res["momentum"]["years"]
    err = 1.0 / math.sqrt(max(years, 0.5))
    subs = subperiod_edges(net, basket)
    wins = sum(1 for v in subs if v > 0)
    res.update({
        "edge_vs_basket": round(edge, 3),
        "measurement_error": round(err, 3),
        "subperiod_edges": subs,
        "subperiod_wins": wins,
        "verdict": "CANDIDATE" if (edge > err and wins >= 2) else "NO_EDGE",
    })
    return res


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "classes": {}}
    spy = yf_series("SPY")

    for cls, tickers in UNIVERSE.items():
        px = load_panel(tickers)
        res = run_class(cls, px, COST[cls], spy)
        if res:
            out["classes"][cls] = res
            print(f"{cls:10s} n={len(res['symbols']):2d} mom={res['momentum']['sharpe']:+.2f} "
                  f"basket={res['basket']['sharpe']:+.2f} edge={res['edge_vs_basket']:+.2f} "
                  f"wins={res['subperiod_wins']}/3 {res['verdict']}", flush=True)

    for cls, spec in LOCAL_UNIVERSE.items():
        px = load_local_panel(spec)
        res = run_class(cls, px, COST[cls], spy)
        if res:
            out["classes"][cls] = res
            print(f"{cls:10s} n={len(res['symbols']):2d} mom={res['momentum']['sharpe']:+.2f} "
                  f"basket={res['basket']['sharpe']:+.2f} edge={res['edge_vs_basket']:+.2f} "
                  f"wins={res['subperiod_wins']}/3 {res['verdict']}", flush=True)

    path = os.path.join(RESULTS, "cross_section.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)
    print(f"\n{'class':10s} {'n':>2s} {'mom':>6s} {'basket':>7s} {'spy':>6s} {'edge':>6s} {'err':>5s} verdict")
    for cls, r in out["classes"].items():
        spy_s = r.get("spy", {}).get("sharpe", float("nan"))
        print(f"{cls:10s} {len(r['symbols']):2d} {r['momentum']['sharpe']:6.2f} "
              f"{r['basket']['sharpe']:7.2f} {spy_s:6.2f} {r['edge_vs_basket']:+6.2f} "
              f"{r['measurement_error']:5.2f} {r['verdict']}")


if __name__ == "__main__":
    main()
