"""Does the SHIB lead survive the stale-price problem in its own file?

The SHIB daily file has 717 of 1,069 rows since 2024 with an unchanged close
(67%). A liquid pair does not print the same close two days in three. So most
"daily" returns in that file are 0.0, and a bottom-decile 5-day drop can be a
pocket of stale prints followed by one catch-up jump — a distribution artifact
that looks exactly like the one-bar bounce the rule is credited with.

Two checks, cost 120 bp per round trip:
  A. compress the series to rows where the close actually changes, then rerun
  B. rerun on the unchanged-close rows removed but keeping gaps as real days

Also prints the stale share per year, so the reader can see when the file was
trustworthy.

Writes results/stale_check.json.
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

from class_scorecard import load_series
from sweep import families, net_returns
from challenger import pf_wr
from robustness import trades_with_dates

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
COST_BPS = 120.0
BARS = {"DOGE": "data/meme-coin/DOGE_USD.csv", "SHIB": "data/meme-coin/SHIB_USD.csv",
        "WIF": "data/meme-coin/WIF_USD.csv"}


def stale_share(s: pd.Series) -> dict:
    out = {}
    chg = s.diff()
    for y, grp in s.groupby(s.index.year):
        c = chg.reindex(grp.index)
        out[str(y)] = {"rows": int(len(grp)),
                       "unchanged": int((c == 0).sum()),
                       "share": round(float((c == 0).mean()), 3)}
    return out


def pf_of(s: pd.Series, rule: str = "rev5_1d") -> dict:
    w = families(s)[rule]
    tr = trades_with_dates(s, w)
    st = pf_wr([t["ret"] for t in tr]) if tr else {"n": 0, "pf": None, "wr": None, "mean_pct": None}
    return {"n": st["n"], "pf": st["pf"], "wr": st["wr"], "mean_pct": st["mean_pct"]}


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rule": "rev5_1d", "cost_bps_round_trip": COST_BPS, "symbols": {}}
    for sym, fp in BARS.items():
        s = load_series(fp)
        if s is None or len(s) < 400:
            continue
        keep = s.diff().fillna(1.0) != 0
        moved = s[keep]
        out["symbols"][sym] = {
            "rows": int(len(s)), "rows_price_changed": int(keep.sum()),
            "stale_share_all": round(float(1 - keep.mean()), 3),
            "by_year": stale_share(s),
            "as_recorded": pf_of(s),
            "changed_rows_only": pf_of(moved),
        }
        b = out["symbols"][sym]
        print(f"\n{sym}: {b['rows']} rows, {b['rows_price_changed']} with a changed close "
              f"(stale {b['stale_share_all']:.1%})")
        print(f"  as recorded        n={b['as_recorded']['n']:4d} pf={b['as_recorded']['pf']} "
              f"mean={b['as_recorded']['mean_pct']}%")
        print(f"  changed rows only  n={b['changed_rows_only']['n']:4d} "
              f"pf={b['changed_rows_only']['pf']} mean={b['changed_rows_only']['mean_pct']}%")
        for y, v in b["by_year"].items():
            print(f"    {y}  rows={v['rows']:4d} stale={v['share']:.1%}")

    path = os.path.join(RESULTS, "stale_check.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)


if __name__ == "__main__":
    main()
