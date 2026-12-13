#!/usr/bin/env python3
"""Overnight vs intraday drift audit.

Corrections baked in:
  * auto_adjust=True: yfinance 1.8.0 no longer returns 'Adj Close' by default.
  * friction is charged on BOTH legs of day and overnight trades.
  * cold-start NaNs are dropped AFTER the shift; the full history can be run
    separately with --start 1993-02-01.

Usage:
  python research/overnight_drift_audit.py --tickers SPY QQQ --start 2000-01-01 \
      --out research/overnight_drift_results_2026-12-13.json
"""
import argparse
import json
import math

import numpy as np
import pandas as pd
import yfinance as yf


def perf(r):
    """Annualised return/vol/Sharpe, max drawdown, and a mean t-stat."""
    r = pd.Series(r).dropna()
    if len(r) < 2:
        return {}
    mu = float(r.mean() * 252)
    sd = float(r.std() * math.sqrt(252))
    sharpe = mu / sd if sd > 0 else float("nan")
    cum = (1 + r).cumprod()
    dd = float(((cum - cum.cummax()) / cum.cummax()).min())
    tstat = float(r.mean() / r.std() * math.sqrt(len(r))) if r.std() > 0 else float("nan")
    return {
        "n": int(len(r)),
        "ann_return_pct": round(mu * 100, 3),
        "ann_vol_pct": round(sd * 100, 3),
        "sharpe": round(sharpe, 3),
        "max_dd_pct": round(dd * 100, 2),
        "t_stat": round(tstat, 2),
    }


def audit(ticker, start, end, frictions_bps):
    df = yf.download(ticker, start=start, end=end, auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "Close"]].dropna().copy()
    df["day"] = df["Close"] / df["Open"] - 1
    df["overnight"] = df["Open"] / df["Close"].shift(1) - 1
    df["buy_hold"] = df["Close"] / df["Close"].shift(1) - 1
    df = df.dropna()
    out = {
        "ticker": ticker,
        "start": str(df.index[0].date()),
        "end": str(df.index[-1].date()),
        "bars": int(len(df)),
        "gross": {name: perf(df[name]) for name in ["day", "overnight", "buy_hold"]},
        "net": {},
    }
    for bps in frictions_bps:
        cost = 2 * bps / 10000.0
        out["net"][str(bps)] = {
            "day": perf(df["day"] - cost),
            "overnight": perf(df["overnight"] - cost),
            # buy-and-hold is not a daily round trip; one entry cost is negligible here
            "buy_hold": perf(df["buy_hold"]),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", nargs="+", default=["SPY", "QQQ"])
    ap.add_argument("--start", default="2000-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--frictions-bps", nargs="+", type=float, default=[0.5, 1.0, 2.0, 5.0])
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    res = {
        "generated_utc": pd.Timestamp.now('UTC').isoformat(),
        "source": "yfinance auto_adjust=True",
        "note": "friction is per side; a day or overnight trade pays 2 sides",
        "results": [audit(t, args.start, args.end, args.frictions_bps) for t in args.tickers],
    }
    text = json.dumps(res, indent=2)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    main()
