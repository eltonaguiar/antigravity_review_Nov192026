"""Does the meme reversion rule hold on a clean, independent price feed?

The local SHIB file is 68% unchanged closes (91% of the last 90 bars), so its
one-bar bounce may be a stale-print artifact. This pulls SHIB-USD, DOGE-USD and
WIF-USD from yfinance, checks the stale share first, and reruns rev5_1d at 40,
120 and 200 bp on the clean series.

If the edge is real it shows up on a series that prints every day. If it only
shows up on the frozen file, the lead was a data defect.

Writes results/altfeed_check.json.
"""
from __future__ import annotations

import json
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
from sweep import families, net_returns
from challenger import pf_wr, OOS_FRACTION

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
RULE = "rev5_1d"
TICKERS = {"SHIB": "SHIB-USD", "DOGE": "DOGE-USD", "WIF": "WIF-USD"}
COSTS = (40.0, 120.0, 200.0)


def trades(s: pd.Series, w: pd.Series, cost: float) -> list[float]:
    net = net_returns(w, s.pct_change(), cost).fillna(0.0)
    held = w.shift(1).fillna(0.0)
    out, acc = [], None
    for h, r in zip(held.to_numpy(), net.to_numpy()):
        if h > 0:
            acc = 1.0 if acc is None else acc
            acc *= 1 + r
        elif acc is not None:
            out.append(acc - 1)
            acc = None
    if acc is not None:
        out.append(acc - 1)
    return out


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rule": RULE, "source": "yfinance", "symbols": {}}
    for sym, tkr in TICKERS.items():
        s = yf_series(tkr)
        if s is None or len(s) < 300:
            print(f"{sym} ({tkr}): no data from yfinance")
            out["symbols"][sym] = {"error": "no data"}
            continue
        stale = float((s.diff().fillna(1.0) == 0).mean())
        cut = int(len(s) * (1 - OOS_FRACTION))
        w = families(s)[RULE]
        rows = {}
        for c in COSTS:
            allst = pf_wr(trades(s, w, c))
            oos_w = w.copy()
            oos_w.iloc[:cut] = 0.0
            oos = pf_wr(trades(s, oos_w, c))
            rows[f"{c:g}"] = {"all": allst, "oos": oos}
        out["symbols"][sym] = {
            "ticker": tkr, "bars": int(len(s)),
            "start": str(s.index[0].date()), "end": str(s.index[-1].date()),
            "stale_share": round(stale, 3),
            "oos_from": str(s.index[cut].date()),
            "by_cost": rows,
        }
        b = out["symbols"][sym]
        print(f"\n{sym} {tkr}  {b['start']} -> {b['end']}  {b['bars']} bars  stale {stale:.1%}")
        for c, v in rows.items():
            print(f"  {c:>3s} bp  all n={v['all']['n']:4d} pf={v['all']['pf']} | "
                  f"oos n={v['oos']['n']:3d} pf={v['oos']['pf']} mean={v['oos']['mean_pct']}%")

    path = os.path.join(RESULTS, "altfeed_check.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)


if __name__ == "__main__":
    main()
