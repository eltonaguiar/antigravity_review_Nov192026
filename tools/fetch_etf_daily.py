#!/usr/bin/env python3
"""Download daily ETF bars via yfinance for the cross-sectional ETF test.

Writes data/etf_daily/{SYM}.csv (date, close, adjclose, volume) for a fixed candidate list.
Raw data only; no returns are computed here (the pre-registration is written before analysis).

Usage: python tools/fetch_etf_daily.py [--start 2005-01-01]
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CANDIDATES = [
    # broad / size / style
    "SPY", "QQQ", "IWM", "DIA", "MDY", "VIG", "VTV", "VUG", "VBR", "VWO", "VEA",
    # sectors
    "XLF", "XLE", "XLK", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB",
    # industry / thematic (listed pre-2011)
    "SMH", "XBI", "IBB", "KRE", "XME", "OIH", "ITB", "XHB",
    # international
    "EFA", "EEM", "VGK", "EWJ", "EWZ", "FXI", "ILF", "EWW",
    # rates / credit / commodity / real assets
    "TLT", "IEF", "HYG", "LQD", "AGG", "GLD", "SLV", "USO", "VNQ", "IYR", "XOP", "GDX", "GDXJ",
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2005-01-01")
    a = ap.parse_args(argv)
    import yfinance as yf  # noqa: F401
    out = os.path.join(ROOT, "data", "etf_daily")
    os.makedirs(out, exist_ok=True)
    data = yf.download(CANDIDATES, start=a.start, auto_adjust=False, progress=False,
                       actions=False, group_by="ticker", threads=True)
    got, missing = {}, []
    for s in CANDIDATES:
        try:
            df = data[s].dropna(how="all")
        except Exception:
            missing.append(s)
            continue
        if df is None or df.empty or "Close" not in df:
            missing.append(s)
            continue
        df = df[["Close", "Adj Close", "Volume"]].dropna()
        df.index.name = "date"
        df.columns = ["close", "adjclose", "volume"]
        df.to_csv(os.path.join(out, s + ".csv"))
        got[s] = {"rows": int(len(df)), "first": str(df.index[0].date()), "last": str(df.index[-1].date())}
    print("fetched", len(got), "missing", missing)
    for s in sorted(got):
        print(s, got[s])
    return 0 if got else 1


if __name__ == "__main__":
    sys.exit(main())
