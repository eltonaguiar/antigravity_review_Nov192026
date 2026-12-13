"""Rerun the meme reversion rule on full-precision daily bars from Binance.

The SHIB file (local copy and yfinance) has 68% unchanged closes. Two different
explanations give the same number:

  a) the feed is frozen, so the series is not a market
  b) the vendor rounds SHIB to ~2 significant digits, so 0.000007 and 0.0000072
     print as the same close

(b) is harmless for the rule; (a) is fatal. This pulls unrounded SHIBUSDT and
DOGEUSDT daily klines from Binance, checks the stale share on those, and reruns
rev5_1d at 40, 120 and 200 bp. If the stale share collapses, the file was fine
and the lead stands on clean data. If the edge disappears, the lead was rounding.

Public endpoint, no key. Writes results/binance_check.json and caches the bars.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"
try:
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

import pandas as pd

from sweep import families, net_returns
from challenger import pf_wr, OOS_FRACTION

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
RULE = "rev5_1d"
SYMBOLS = ("SHIBUSDT", "DOGEUSDT")
COSTS = (40.0, 120.0, 200.0)
BASE = "https://api.binance.com/api/v3/klines?symbol={sym}&interval=1d&limit=1000"


def klines(sym: str) -> pd.Series:
    """All daily closes from the first listing, in chronological order.

    The endpoint returns the most recent bars unless told otherwise, so page
    BACKWARDS with endTime; paging forward from the last bar returns nothing.
    """
    rows, end = [], None
    while True:
        url = BASE.format(sym=sym) + (f"&endTime={end}" if end else "")
        with urllib.request.urlopen(url, timeout=30) as r:
            batch = json.loads(r.read().decode())
        if not batch:
            break
        rows = batch + rows
        if len(batch) < 1000:
            break
        end = batch[0][0] - 1
        if len(rows) > 6000:
            break
    if not rows:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([r[0] for r in rows], unit="ms")
    s = pd.Series([float(r[4]) for r in rows], index=idx)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s.index = s.index.tz_localize(None).normalize()
    return s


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
           "rule": RULE, "source": "binance klines (public)", "symbols": {}}
    for sym in SYMBOLS:
        try:
            s = klines(sym)
        except Exception as exc:
            print(f"{sym}: fetch failed {type(exc).__name__}: {exc}")
            out["symbols"][sym] = {"error": str(exc)}
            continue
        if s.empty or len(s) < 300:
            out["symbols"][sym] = {"error": "short series"}
            continue
        cache = os.path.join(RESULTS, f"{sym}_daily.csv")
        s.rename("close").to_csv(cache)
        stale = float((s.diff().fillna(1.0) == 0).mean())
        cut = int(len(s) * (1 - OOS_FRACTION))
        w = families(s)[RULE]
        rows = {}
        for c in COSTS:
            oos_w = w.copy()
            oos_w.iloc[:cut] = 0.0
            rows[f"{c:g}"] = {"all": pf_wr(trades(s, w, c)),
                              "oos": pf_wr(trades(s, oos_w, c))}
        out["symbols"][sym] = {"bars": int(len(s)),
                               "start": str(s.index[0].date()), "end": str(s.index[-1].date()),
                               "stale_share": round(stale, 4),
                               "oos_from": str(s.index[cut].date()),
                               "by_cost": rows, "cache": os.path.basename(cache)}
        b = out["symbols"][sym]
        print(f"\n{sym}  {b['start']} -> {b['end']}  {b['bars']} bars  stale {stale:.2%}")
        for c, v in rows.items():
            print(f"  {c:>3s} bp  all n={v['all']['n']:4d} pf={v['all']['pf']} | "
                  f"oos n={v['oos']['n']:3d} pf={v['oos']['pf']} mean={v['oos']['mean_pct']}%")

    path = os.path.join(RESULTS, "binance_check.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)


if __name__ == "__main__":
    main()
