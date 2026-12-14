"""The same ensemble board on a WIDE universe per class.

Why: the 8-class board passed 3 classes, but those 3 are one long-trend exposure on
10 mega-caps, 11 SPDR sector funds and two index futures. A cross-section over 5-11
names is close to a coin flip, and the external reviewers said so twice. This file
re-runs the identical protocol (same composites, same shift null, same DSR rejection,
same sealed holdout) on 24-30 names per class, so the only thing that changes is the
breadth of the bet.

The universes below are declared here, before the run, and are not edited after it:

    python portfolio_wide.py --cls equity
    python portfolio_wide.py --cls etf --seal-months 24 --null-draws 300
    python portfolio_wide.py --summary

Writes results/portfolio_wide/<class>.json. Nothing here sizes or trades.
"""
from __future__ import annotations

import argparse
import os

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

import portfolio_hunt as ph

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results", "portfolio_wide")
CACHE = os.path.join(HERE, "results", "cache_wide")
os.makedirs(OUT, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

YF_UNIVERSE = {
    "equity": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM", "XOM",
               "UNH", "V", "JNJ", "PG", "HD", "KO", "PEP", "WMT", "COST", "CVX",
               "ABBV", "MRK", "LLY", "ADBE", "CRM", "ORCL", "CSCO", "ACN", "MCD", "NKE"],
    "etf": ["SPY", "QQQ", "IWM", "DIA", "MDY", "XLB", "XLE", "XLF", "XLI", "XLK",
            "XLP", "XLU", "XLV", "XLY", "XLC", "SMH", "IGV", "IYT", "EEM", "EFA",
            "GLD", "SLV", "USO", "VNQ", "IYR", "SHY", "TIP", "MUB", "EMB", "TLT"],
    "bond_etf": ["TLT", "IEF", "LQD", "HYG", "SHY", "TIP", "BND", "AGG", "MUB", "EMB"],
    "futures": ["ES=F", "NQ=F", "YM=F", "RTY=F", "CL=F", "GC=F", "SI=F", "NG=F", "ZN=F", "ZB=F"],
    "commodity": ["GC=F", "CL=F", "SI=F", "HG=F", "NG=F", "ZC=F", "ZS=F", "KC=F", "CT=F", "SB=F"],
    "fx": ["EURUSD=X", "USDJPY=X", "GBPUSD=X", "AUDUSD=X", "USDCAD=X", "USDCHF=X",
           "NZDUSD=X", "EURJPY=X", "GBPJPY=X", "USDMXN=X"],
}
BINANCE_UNIVERSE = {
    "crypto": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT",
               "AVAXUSDT", "LINKUSDT", "SHIBUSDT", "DOTUSDT", "LTCUSDT", "TRXUSDT", "ATOMUSDT",
               "UNIUSDT", "NEARUSDT", "APTUSDT", "SUIUSDT", "TONUSDT", "INJUSDT", "FILUSDT",
               "AAVEUSDT", "ETCUSDT", "XLMUSDT"],
    "meme": ["DOGEUSDT", "SHIBUSDT", "WIFUSDT", "PEPEUSDT", "BONKUSDT", "FLOKIUSDT"],
}


def _cache_path(cls: str) -> str:
    return os.path.join(CACHE, f"{cls}.csv")


def _yf_panel(tickers: list[str], tag: str) -> pd.DataFrame:
    fp = os.path.join(CACHE, f"{tag}_yf.csv")
    if os.path.exists(fp):
        df = pd.read_csv(fp, index_col=0, parse_dates=True)
        return df
    import yfinance as yf
    d = yf.download(tickers, start="2008-01-01", progress=False, auto_adjust=True,
                    threads=True, group_by="column")
    if d is None or d.empty:
        return pd.DataFrame()
    close = d["Close"] if isinstance(d.columns, pd.MultiIndex) else d[["Close"]]
    close.columns = [str(c) for c in close.columns]
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close = close.dropna(axis=1, how="all").sort_index()
    close.to_csv(fp)
    print(f"  cached {close.shape[1]} symbols -> {fp}", flush=True)
    return close


def _binance_panel(symbols: list[str], tag: str) -> pd.DataFrame:
    fp = os.path.join(CACHE, f"{tag}_binance.csv")
    if os.path.exists(fp):
        return pd.read_csv(fp, index_col=0, parse_dates=True)
    from binance_check import klines
    cols = {}
    for sym in symbols:
        try:
            s = klines(sym)
        except Exception as exc:
            print(f"  [skip] {sym}: {exc}", flush=True)
            continue
        if s is not None and len(s) > 400:
            cols[sym.replace("USDT", "")] = s
    if not cols:
        return pd.DataFrame()
    df = pd.DataFrame(cols).sort_index()
    df.to_csv(fp)
    print(f"  cached {df.shape[1]} symbols -> {fp}", flush=True)
    return df


def align(df: pd.DataFrame, min_rows: int = 700, keep_share: float = 0.85) -> pd.DataFrame:
    """Keep the widest common window that still covers most of the longest history.

    A later-listed name must not cost years of common window: ABBV (2013) would otherwise
    cut a 2008-2026 equity panel to 2013 and drop the GFC. A name is dropped when the
    common window is shorter than `keep_share` of the longest series, not when it is
    merely shorter than `min_rows`.
    """
    d = df.dropna(axis=1, how="all")
    target = max(min_rows, int(keep_share * int(d.notna().sum().max())))
    while d.shape[1] > 2:
        common = d.dropna(how="any")
        if len(common) >= target:
            return common
        counts = d.notna().sum()
        d = d.drop(columns=[counts.idxmin()])
    return d.dropna(how="any")


def build(cls: str) -> pd.DataFrame:
    if cls in BINANCE_UNIVERSE:
        df = _binance_panel(BINANCE_UNIVERSE[cls], cls)
    elif cls in YF_UNIVERSE:
        df = _yf_panel(YF_UNIVERSE[cls], cls)
    else:
        raise SystemExit(f"unknown class {cls}")
    if df.empty:
        return df
    out = align(df)
    print(f"{cls}: {df.shape[1]} downloaded -> {out.shape[1]} usable, "
          f"{len(out)} bars ({out.index[0].date()} .. {out.index[-1].date()})", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cls")
    ap.add_argument("--seal-months", type=int, default=24)
    ap.add_argument("--null-draws", type=int, default=300)
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    if a.summary:
        ph.summary(OUT)
        return
    if not a.cls:
        ap.error("--cls or --summary is required")
    px = build(a.cls)
    if px.empty:
        print(f"{a.cls}: no panel")
        return
    ph.run(a.cls, a.seal_months, a.null_draws, px=px, out_dir=OUT, tag="wide_")


if __name__ == "__main__":
    main()
