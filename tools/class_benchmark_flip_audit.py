#!/usr/bin/env python3
"""Audit the verdicts the class-baseline restore moved - and the count it claimed.

The restore's commit message says the panel-less regen "flipped 46 verdicts". That
number is not derivable from the shipped artifacts without stating the basis, so this
tool recomputes the comparison three ways from the committed panels and the published
hub, and publishes the per-row ledger:

  current   each row's verdict as published (its own class buy-and-hold)
  full_spy  the same window measured against the FULL SPY panel (26 years)
  10y_spy   the same window against the 10-year SPY proxy the defective run used
  options   OPTIONS rows whose verdict is now suppressed (no class series)

`flips_vs_10y_spy` + `options_suppressed` is the reconstruction of the claimed count;
a difference of one is the cutoff-date choice (yfinance "10y" starts on its own bar).

    python tools/class_benchmark_flip_audit.py            # write the artifact
    python tools/class_benchmark_flip_audit.py --check    # exit 1 if the file is stale

The artifact is docs/review_2026-12-08/class_benchmark_verdict_flips.json.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
PANEL_DIR = os.path.join(ROOT, "docs", "strategy_hub", "class_benchmarks")
OUT = os.path.join(ROOT, "docs", "review_2026-12-08",
                   "class_benchmark_verdict_flips.json")
CLAIMED = 46  # "flipped 46 verdicts" in the restore commit message


def _panel(name):
    p = os.path.join(PANEL_DIR, name)
    out = {}
    if not os.path.exists(p):
        return out
    with open(p, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                out[str(r["Date"])[:10]] = float(r["Close"])
            except (KeyError, ValueError, TypeError):
                continue
    return out


def _ann(series, a, b):
    ks = sorted(k for k in series if a <= k <= b)
    if len(ks) < 2:
        return None
    d0 = datetime.date.fromisoformat(ks[0])
    d1 = datetime.date.fromisoformat(ks[-1])
    yrs = max((d1 - d0).days / 365.25, 1.0 / 365.25)
    return ((series[ks[-1]] / series[ks[0]]) ** (1 / yrs) - 1) * 100


def _verdict(strat, bench):
    return "LAGS_BENCHMARK" if strat < bench else "BEATS_BENCHMARK"


def audit(hub, spy_last=None):
    panels = {n: _panel(n) for n in ("SPY_1d.csv",)}
    spy = panels["SPY_1d.csv"]
    if spy_last is None:
        spy_last = max(spy) if spy else None
    cutoff = None
    if spy_last:
        cutoff = (datetime.date.fromisoformat(spy_last)
                  - datetime.timedelta(days=3652)).isoformat()
    ten_y = {k: v for k, v in spy.items() if cutoff and k >= cutoff}
    rows = hub.get("strategies") or []
    flips_full, flips_ten, suppressed, unchanged = [], [], [], 0
    for r in rows:
        b = r.get("benchmark") or {}
        w = str(b.get("window") or "")
        if " to " not in w:
            continue
        a, z = w.split(" to ", 1)
        v = b.get("verdict")
        if v not in ("BEATS_BENCHMARK", "LAGS_BENCHMARK"):
            if (v is None and b.get("bench_series") is None
                    and b.get("bench_suppressed")):
                suppressed.append({"id": r.get("id"),
                                   "class": str(r.get("asset_class") or "").upper(),
                                   "reason": b.get("bench_suppressed"),
                                   "strat_ann_pct": b.get("strat_ann_pct")})
            continue
        strat = b.get("strat_ann_pct")
        if strat is None:
            continue
        full = _ann(spy, a, z)
        if full is not None and _verdict(strat, full) != v:
            flips_full.append({"id": r.get("id"),
                               "class": str(r.get("asset_class") or "").upper(),
                               "series": b.get("bench_series"),
                               "strat_ann_pct": strat,
                               "class_ann_pct": b.get("bench_ann_pct"),
                               "spy_ann_pct": round(full, 1),
                               "verdict": v, "spy_verdict": _verdict(strat, full)})
        proxy = _ann(ten_y, a, z)
        if proxy is not None and _verdict(strat, proxy) != v:
            flips_ten.append({"id": r.get("id"),
                              "class": str(r.get("asset_class") or "").upper(),
                              "series": b.get("bench_series"),
                              "strat_ann_pct": strat,
                              "class_ann_pct": b.get("bench_ann_pct"),
                              "spy10y_ann_pct": round(proxy, 1),
                              "verdict": v, "spy_verdict": _verdict(strat, proxy)})
        else:
            unchanged += 1
    by_class = {}
    for f in flips_ten:
        by_class.setdefault(f["class"], 0)
        by_class[f["class"]] += 1
    reproduced = len(flips_ten) + len(suppressed)
    return {
        "schema": "review-evidence/class-benchmark-flips/v1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                          .isoformat(timespec="seconds"),
        "inputs": {"hub": "docs/strategies_hub.json",
                   "hub_generated_at": hub.get("generated_at"),
                   "panels_dir": "docs/strategy_hub/class_benchmarks",
                   "spy_last_bar": spy_last,
                   "spy_10y_cutoff": cutoff},
        "claim": {"text": "the panel-less 2026-12-08 regen flipped 46 verdicts",
                  "claimed_flips": CLAIMED},
        "reproduced": {
            "flips_vs_10y_spy_proxy": len(flips_ten),
            "options_verdicts_suppressed": len(suppressed),
            "sum": reproduced,
            "delta_vs_claim": reproduced - CLAIMED,
            "boundary_note": ("a one-row difference is the 10-year cutoff bar: "
                              "the proxy run's series started on the first bar its "
                              "fetch returned, not on spy_last - 3652 days"),
            "flips_vs_full_spy": len(flips_full),
            "unchanged_verdict_vs_10y": unchanged,
            "by_class": by_class},
        "flips": flips_ten,
        "options_suppressed": suppressed,
        "flips_full_spy": flips_full,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true",
                    help="compare the shipped artifact with a fresh recompute; write nothing")
    a = ap.parse_args(argv)
    with open(a.hub, encoding="utf-8") as fh:
        hub = json.load(fh)
    fresh = audit(hub)
    body = json.dumps(fresh, indent=1, ensure_ascii=False) + "\n"
    if a.check:
        if not os.path.exists(a.out):
            print("STALE: artifact missing at %s" % a.out)
            return 1
        old = json.load(open(a.out, encoding="utf-8"))
        keys = ("flips", "options_suppressed", "reproduced", "claim")
        drift = [k for k in keys if old.get(k) != fresh.get(k)]
        print("flip audit: %s" % ("STALE keys %s" % drift if drift else "IN SYNC"))
        return 0 if not drift else 1
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    r = fresh["reproduced"]
    print("flips vs 10y SPY proxy: %d" % r["flips_vs_10y_spy_proxy"])
    print("OPTIONS verdicts suppressed: %d" % r["options_verdicts_suppressed"])
    print("reproduced %d vs claimed %d (delta %+d)" % (r["sum"], CLAIMED, r["delta_vs_claim"]))
    print("flips vs FULL SPY: %d (the class-basis effect alone)" % r["flips_vs_full_spy"])
    print("wrote %s" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
