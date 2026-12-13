"""Volatility targeting on buy-and-hold: can we keep the return and cut the drawdown?

Everything else in this folder failed to beat holding out of sample. So this asks
the remaining question honestly: holding is the benchmark, and a rule that keeps
most of the return with a smaller drawdown is a better strategy even if it has no
alpha. Volatility targeting does that by scaling exposure down when realised
volatility rises, with no leverage (weight capped at 1.0).

Rules: hold SPY / QQQ / equal-weight sectors, weight = target vol / 20-day
realised vol, capped at 1.0, decided on the close and held the next day. Cash on
the uninvested part earns the T-bill rate. Cost 6.71 bp on turnover.

Writes results/voltarget_check.json.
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
TARGETS = (0.10, 0.15, 0.20)
COST = 6.71
SPLIT = 0.6


def sharpe(x: np.ndarray, ann: float = 252.0) -> float:
    if len(x) < 60 or x.std(ddof=1) == 0:
        return 0.0
    return float(x.mean() / x.std(ddof=1) * math.sqrt(ann))


def maxdd(x: np.ndarray) -> float:
    eq = np.cumprod(1 + x)
    peak = np.maximum.accumulate(eq)
    return float(((eq - peak) / peak).min())


def cash_yield(idx: pd.DatetimeIndex) -> pd.Series:
    try:
        s = yf_series("^IRX")
    except Exception:
        s = None
    if s is None or s.empty:
        return pd.Series(0.0, index=idx)
    y = s.reindex(idx).ffill().bfill().fillna(0.0) / 100.0
    return (1 + y) ** (1 / 252.0) - 1


def weights(px: pd.Series, target: float | None) -> pd.Series:
    r1 = px.pct_change()
    if target is None:
        return pd.Series(1.0, index=px.index)
    if target < 0:                      # fixed weight, for the fair comparison
        return pd.Series(-target / 100.0, index=px.index)
    vol = r1.rolling(20).std() * math.sqrt(252)
    return (target / vol.replace(0, np.nan)).clip(upper=1.0).fillna(0.0)


def book(px: pd.Series, w: pd.Series, cash: pd.Series) -> pd.Series:
    r1 = px.pct_change()
    held = w.shift(1).fillna(0.0)
    turn = held.diff().abs().fillna(held.abs())
    return held * r1 + (1 - held) * cash.reindex(px.index).fillna(0.0) - turn * COST / 1e4


def permuted_book(px: pd.Series, w: pd.Series, cash: pd.Series, block: int) -> pd.Series:
    """Same weights, same days, but the timing link broken in blocks.

    Shuffling single days would destroy the vol clustering that makes the weights
    autocorrelated, so shuffle blocks of 20 days instead.
    """
    a = w.to_numpy().copy()
    n = len(a)
    nb = n // block
    if nb < 2:
        return book(px, w, cash)
    blocks = [a[i * block:(i + 1) * block] for i in range(nb)]
    order = np.random.default_rng(block).permutation(nb)
    out = np.concatenate([blocks[i] for i in order])
    out = np.concatenate([out, a[nb * block:]])
    return book(px, pd.Series(out, index=w.index), cash)


def row(r: pd.Series) -> dict:
    r = r.dropna()
    cut = int(len(r) * SPLIT)
    out = {}
    for tag, seg in (("select", r.iloc[:cut]), ("confirm", r.iloc[cut:])):
        a = seg.to_numpy()
        out[f"{tag}_sharpe"] = round(sharpe(a), 3)
        out[f"{tag}_total"] = round(float((1 + a).prod() - 1), 4)
        out[f"{tag}_maxdd"] = round(maxdd(a), 4)
    return out


def main() -> None:
    closes = {}
    for t in SECTORS + ["SPY", "QQQ"]:
        s = yf_series(t)
        if s is not None and len(s) > 800:
            closes[t] = s
    m = pd.DataFrame(closes).dropna()
    if m.empty:
        print("no data")
        return
    cash = cash_yield(m.index)
    eqw = m[[c for c in m.columns if c not in ("SPY", "QQQ")]].mean(axis=1)
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "start": str(m.index[0].date()), "end": str(m.index[-1].date()),
           "bars": int(len(m)), "cost_bps_round_trip": COST,
           "cash_yield_annual": round(float(cash.mean() * 252), 4), "rows": {}}

    for name, px in (("SPY", m["SPY"]), ("QQQ", m["QQQ"]), ("eqw_sectors", eqw)):
        out["rows"][f"{name}_hold"] = row(book(px, weights(px, None), cash))
        for t in TARGETS:
            out["rows"][f"{name}_vt{int(t * 100)}"] = row(book(px, weights(px, t), cash))
        # fair control: the same average exposure, held all the time
        w15 = weights(px, 0.15)
        for avg in (0.4, 0.6, 0.8):
            out["rows"][f"{name}_fixed{int(avg * 100)}"] = row(book(px, weights(px, -avg * 100), cash))
        out[f"{name}_avg_weight_vt15"] = round(float(w15.shift(1).fillna(0).mean()), 3)

    # null: block-permute the vt15 weights, so the size is right and the timing is wrong
    null = {}
    for name, px in (("SPY", m["SPY"]), ("QQQ", m["QQQ"]), ("eqw_sectors", eqw)):
        w15 = weights(px, 0.15)
        rng = np.random.default_rng(51)
        shs = []
        for _ in range(200):
            a = w15.to_numpy().copy()
            block, n = 20, len(a)
            nb = n // block
            idx = rng.permutation(nb)
            perm = np.concatenate([a[i * block:(i + 1) * block] for i in idx] + [a[nb * block:]])
            r = book(px, pd.Series(perm, index=px.index), cash).dropna()
            cut = int(len(r) * SPLIT)
            shs.append(sharpe(r.iloc[cut:].to_numpy()))
        arr = np.array(shs)
        real = out["rows"][f"{name}_vt15"]["confirm_sharpe"]
        null[name] = {"draws": len(shs), "p50": round(float(np.percentile(arr, 50)), 3),
                      "p95": round(float(np.percentile(arr, 95)), 3),
                      "p_value": round(float((arr >= real).mean()), 3),
                      "beats_null": bool((arr >= real).mean() < 0.05)}
    out["null_block_permuted"] = null

    path = os.path.join(RESULTS, "voltarget_check.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    print(f"\n{out['start']} -> {out['end']}  cash {out['cash_yield_annual']:.2%}/yr  cost {COST} bp")
    print(f"{'book':22s} {'sel_sh':>7s} {'con_sh':>7s} {'con_tot':>8s} {'con_dd':>8s}")
    for name, r in out["rows"].items():
        print(f"{name:22s} {r['select_sharpe']:7.2f} {r['confirm_sharpe']:7.2f} "
              f"{r['confirm_total']:+8.1%} {r['confirm_maxdd']:+8.1%}")
    print("\nnull (block-permuted weights, 200 draws):")
    for name, n in out["null_block_permuted"].items():
        print(f"  {name:12s} p50={n['p50']} p95={n['p95']} p={n['p_value']} beats={n['beats_null']}")
    print("wrote", path)


if __name__ == "__main__":
    main()
