#!/usr/bin/env python3
"""Fetch the EDGE_DATA panels that feed the four forward-mark slots.

tools/class_vol_prediction.py reads {SYMBOL}.csv files (columns: Date,Close)
from the directory named by the EDGE_DATA env var. This script refreshes them:

  FUTURES                 -> 11 continuous futures ({SYM}_F) from Yahoo
  COMMODITY               -> GLD, SLV, USO (commodity + commodity_trail20)
  crypto_funding_carry    -> Binance funding/klines CSVs, refreshed by
                             tools/refresh_binance_carry_data.py (--crypto)

Usage:
  python tools/fetch_edge_panels.py --out data/edge --crypto
  EDGE_DATA=data/edge python tools/risk_product_ledger.py --slot futures --append

Public data only (Yahoo chart API, Binance public API); no credentials.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import urllib.request

FUTURES = ["CL", "ES", "GC", "HG", "NG", "NQ", "SI", "ZC", "ZN", "ZS", "ZW"]
COMMODITY = ["GLD", "SLV", "USO"]
UA = {"User-Agent": "Mozilla/5.0 (research; edge-panels fetch)"}


def yahoo_daily(sym, timeout=30):
    """(date_iso, close) rows for a Yahoo daily chart symbol."""
    now = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s"
           "?period1=0&period2=%d&interval=1d" % (sym, now))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        payload = json.loads(r.read().decode())
    res = payload["chart"]["result"][0]
    ts = res["timestamp"]
    close = res["indicators"]["quote"][0]["close"]
    rows = []
    for t, c in zip(ts, close):
        if c is None:
            continue
        d = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date().isoformat()
        rows.append((d, c))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.environ.get("EDGE_DATA", "data/edge"),
                    help="panel directory (default: data/edge)")
    ap.add_argument("--crypto", action="store_true",
                    help="also refresh the Binance funding/klines CSVs for crypto_funding_carry")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    targets = [(s + "_F", s + "=F") for s in FUTURES] + [(s, s) for s in COMMODITY]
    for name, ysym in targets:
        rows = yahoo_daily(ysym)
        if len(rows) <= 400:
            print("%s: only %d rows - skipped" % (name, len(rows)))
            continue
        with open(os.path.join(a.out, name + ".csv"), "w") as fh:
            fh.write("Date,Close\n")
            for d, c in rows:
                fh.write("%s,%s\n" % (d, c))
        print("%s: %d rows, last %s" % (name, len(rows), rows[-1][0]))

    if a.crypto:
        here = os.path.dirname(os.path.abspath(__file__))
        subprocess.run([sys.executable, os.path.join(here, "refresh_binance_carry_data.py")],
                       check=True)


if __name__ == "__main__":
    main()
