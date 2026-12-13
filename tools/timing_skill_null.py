#!/usr/bin/env python3
"""Does a class's ledger beat a random window on the same asset? (timing-skill null)

Every class in this estate is dominated by one direction on a handful of symbols
(CRYPTO: 11,414 of 17,511 fills on BTC-USD; EQUITY: SPY/AAPL/MSFT/NVDA; ETF: SPY/QQQ/IWM).
Over a rising sample, a long-biased rule earns money with no skill at all. A positive
mean net_pct is therefore not evidence of anything — the question is whether these
trades beat RANDOM windows of the same length on the same asset in the same era.

The test, per trade:
  window_ret  the symbol's own return over the trade's [entry, exit] window, signed by
              the trade's side (a SHORT earns -window_ret)
  null        K random start dates in the same symbol's history, each held for the same
              number of bars, signed the same way -> per-trade null mean / sd
  delta       window_ret - null_mean, and z = delta / null_sd

Aggregated per asset class this reports mean delta and its t-statistic. Mean delta ~ 0
means the rules time nothing and the return is the asset's drift (beta). A class also
reports what share of its trades beat the null at z > 1.96, and what share of the
recorded return is explained by the asset's own move over the same window
(beta_share = mean window_ret / mean recorded return).

Honest limits, reported in the artifact:
  * only symbols with a local daily CSV are measured; FOREX/FUTURES/COMMODITY have ~0%
    coverage and are reported as unmeasured, never as zero.
  * the null uses the same symbol and the same era, so it removes asset drift and
    sample-period drift but NOT cross-sectional correlation between the class's rules;
    a class can still look significant because all its rules hold the same asset at
    the same time.
  * ledger prices are close-to-close daily; an intrabar ordering advantage is invisible.

Usage
    python tools/timing_skill_null.py                      # print
    python tools/timing_skill_null.py --write              # + docs/timing_skill_null.json
    python tools/timing_skill_null.py --sample 800 --k 25
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import statistics
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
DATA = os.environ.get("EDGE_DATA", r"C:/Users/zerou/diag/edge/data")
OUT = os.path.join(DOCS, "timing_skill_null.json")

_CACHE = {}


def candidates(symbol):
    """Panel filenames to try for a hub symbol.

    The hub names FX pairs the Yahoo way (``EURUSD=X``) while the panels store them as
    ``EURUSD_X``. Without this the whole FOREX class reads as 0% coverage and gets reported
    "unmeasured" when the data is sitting on disk under another name.
    """
    if "/" in symbol:                      # spread pseudo-symbols are not a single asset
        return [symbol.replace("/", "_")]
    out = [symbol]
    if "=" in symbol:                      # Yahoo style -> panel style: EURUSD=X, NG=F
        out.append(symbol.replace("=", "_"))
    return out


def load_prices(symbol):
    """Date list + close list for one symbol, or None if no local CSV."""
    if symbol in _CACHE:
        return _CACHE[symbol]
    out = None
    path = None
    for cand in candidates(symbol):
        attempt = os.path.join(DATA, cand + ".csv")
        if os.path.exists(attempt):
            path = attempt
            break
    if path and os.path.exists(path):
        dates, closes = [], []
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                try:
                    closes.append(float(row["Close"]))
                    dates.append(row["Date"][:10])
                except (KeyError, TypeError, ValueError):
                    continue
        if len(closes) > 30:
            out = (dates, closes)
    _CACHE[symbol] = out
    return out


def index_of(dates, day):
    """First bar on/after ``day`` (bisect over an ISO-sorted date list)."""
    lo, hi = 0, len(dates) - 1
    if day <= dates[0]:
        return 0
    if day > dates[-1]:
        return None
    while lo < hi:
        mid = (lo + hi) // 2
        if dates[mid] < day:
            lo = mid + 1
        else:
            hi = mid
    return lo


def window_return(prices, i0, length, side):
    dates, closes = prices
    i1 = i0 + length
    if i1 >= len(closes) or closes[i0] <= 0:
        return None
    raw = 100.0 * (closes[i1] / closes[i0] - 1.0)
    return raw if side != "SHORT" else -raw


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--sample", type=int, default=700, help="max trades measured per class")
    ap.add_argument("--k", type=int, default=200, help="null draws per trade")
    ap.add_argument("--seed", type=int, default=20261213)
    ap.add_argument("--era-days", type=int, default=365,
                    help="draw null windows within +/- this many days of the trade (0 = whole history)")
    a = ap.parse_args(argv)

    rng = random.Random(a.seed)
    hub = json.load(open(a.hub, encoding="utf-8"))
    by_class = {}
    for row in hub.get("strategies") or []:
        cls = str(row.get("asset_class") or "UNCLASSIFIED").upper()
        for t in (row.get("evidence") or {}).get("trades") or []:
            if isinstance(t, dict):
                t["_row"] = row.get("id")
                by_class.setdefault(cls, []).append(t)

    board = []
    for cls in sorted(by_class):
        trades = by_class[cls]
        usable = []
        for t in trades:
            sym = str(t.get("symbol") or "")
            prices = load_prices(sym)
            if not prices:
                continue
            entry = str(t.get("entry_ts") or "")[:10]
            exit_ = str(t.get("exit_ts") or "")[:10]
            if not entry or not exit_:
                continue
            i0 = index_of(prices[0], entry)
            if i0 is None:
                continue
            # Length in BARS, not calendar days: a 7-calendar-day equity trade spans ~5
            # bars, and using 7 inflates the recorded window return and the beta ratio.
            i_exit = index_of(prices[0], exit_)
            if i_exit is None or i_exit <= i0:
                continue
            usable.append((t, prices, i0, i_exit - i0))
        measured = 0
        deltas, betas, zs, recs, wrs = [], [], [], [], []
        step = max(1, len(usable) // a.sample) if usable else 1
        for t, prices, i0, length in usable[::step][:a.sample]:
            side = str(t.get("side") or "").upper()
            side = "SHORT" if "SHORT" in side else "LONG"
            wr = window_return(prices, i0, length, side)
            if wr is None:
                continue
            n_dates, n_closes = prices
            lo, hi = 5, len(n_closes) - length - 2
            if hi <= lo:
                continue
            # Era-matched null: an all-history null compares a recent bull-era trade with
            # 2008 windows, which manufactures a delta. Restrict the draws to windows that
            # START within +/- era_days of this trade's own start.
            if a.era_days:
                base = datetime.fromisoformat(n_dates[i0])
                cand = [j for j in range(lo, hi + 1)
                        if abs((datetime.fromisoformat(n_dates[j]) - base).days) <= a.era_days]
            else:
                cand = list(range(lo, hi + 1))
            if len(cand) < 8:
                continue
            # Per-trade deterministic seed: a shared RNG stream makes every class's result
            # depend on which OTHER classes were measured in the same run. That is not a
            # result, it is a test-ordering artifact.
            trade_rng = random.Random("%d:%s:%s:%s" % (a.seed, cls, t.get("symbol"), entry))
            draws = []
            for _ in range(a.k):
                j = trade_rng.choice(cand)
                v = window_return(prices, j, length, side)
                if v is not None:
                    draws.append(v)
            if len(draws) < 8:
                continue
            nm = statistics.fmean(draws)
            nsd = statistics.pstdev(draws)
            rec = t.get("net_pct")
            rec = float(rec) if isinstance(rec, (int, float)) else None
            measured += 1
            deltas.append(wr - nm)
            if nsd > 0:
                zs.append((wr - nm) / nsd)
            wrs.append(wr)
            # The ratio is meaningless when the recorded return is ~0; a -36x "beta" is
            # denominator noise. Only keep ratios with a real base.
            if rec is not None and abs(rec) >= 0.05:
                betas.append(wr / rec)
            if rec is not None:
                recs.append(rec)

        def tstat(xs):
            if len(xs) < 3:
                return None
            sd = statistics.stdev(xs)
            return (statistics.fmean(xs) / (sd / math.sqrt(len(xs)))) if sd else None

        board.append({
            "asset_class": cls,
            "fills": len(trades),
            "measured": measured,
            "coverage_pct": round(100.0 * len(usable) / len(trades), 1) if trades else 0.0,
            "mean_recorded_net_pct": round(statistics.fmean(recs), 4) if recs else None,
            "mean_window_ret_pct": round(statistics.fmean(wrs), 4) if wrs else None,
            "mean_delta_pct": round(statistics.fmean(deltas), 4) if deltas else None,
            "t_delta": (round(tstat(deltas), 2) if tstat(deltas) is not None else None),
            "share_beating_null": (round(100.0 * sum(1 for z in zs if z > 1.96) / len(zs), 1)
                                   if zs else None),
            "mean_z": round(statistics.fmean(zs), 3) if zs else None,
            "beta_share": (round(statistics.fmean(betas), 3) if betas else None),
        })

    board.sort(key=lambda r: -(r["measured"] or 0))
    hdr = ("class", "fills", "meas", "cov%", "rec%", "delta%", "t", "beat%", "z", "beta")
    print("%-11s %7s %6s %6s %8s %8s %7s %6s %7s %6s" % hdr)
    for r in board:
        print("%-11s %7d %6d %6s %8s %8s %7s %6s %7s %6s" % (
            r["asset_class"], r["fills"], r["measured"], r["coverage_pct"],
            r["mean_recorded_net_pct"], r["mean_delta_pct"], r["t_delta"],
            r["share_beating_null"], r["mean_z"], r["beta_share"]))
    print("\ndelta% = trade window return minus the mean of K random same-length windows on the "
          "same symbol; t is over trades.\nbeta = mean ratio of the asset's own window return to "
          "the recorded net return (1.0 = the entire return is the asset's move).")

    if a.write:
        doc = {"schema": "timing_skill_null/v1",
               "generated_at": datetime.now().replace(microsecond=0).isoformat(),
               "k_null_draws": a.k, "seed": a.seed, "sample_cap": a.sample,
               "data_dir": DATA, "classes": board,
               "unmeasured_classes": [r["asset_class"] for r in board if not r["measured"]],
               "limits": [
                   "symbols without a local daily CSV are unmeasured, never zero",
                   "the null removes asset and era drift but not cross-sectional correlation "
                   "between a class's rules (all may hold the same asset at once)",
                   "close-to-close daily; intrabar ordering is invisible",
               ]}
        with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
        print("wrote " + OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
