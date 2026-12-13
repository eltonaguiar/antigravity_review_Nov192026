"""Cost sensitivity for the only rule that beat its null: 5-day reversion on meme coins.

The null test says rev5_1d is not drift at 40 bp per round trip. Meme coins are
thin, so 40 bp may be optimistic. This runs the same rule at 40, 80, 120, 200 and
400 bp, per symbol, out of sample only, and prints every cost in the output so a
reader can see the rule die (or not) as cost rises.

Writes results/meme_cost.json.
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

from class_scorecard import load_series, sharpe, maxdd
from sweep import families, net_returns
from challenger import trades_from_weights, pf_wr, OOS_FRACTION

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
SPEC = {"DOGE": "data/meme-coin/DOGE_USD.csv", "SHIB": "data/meme-coin/SHIB_USD.csv"}
COSTS = (40.0, 80.0, 120.0, 200.0, 400.0)
RULE = "rev5_1d"


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rule": RULE, "costs_bps": COSTS, "oos_fraction": OOS_FRACTION, "symbols": {}}
    for sym, fp in SPEC.items():
        s = load_series(fp)
        if s is None:
            continue
        r1 = s.pct_change()
        w = families(s)[RULE]
        cut = int(len(s) * (1 - OOS_FRACTION))
        ww, rr = w.iloc[cut:], r1.iloc[cut:]
        rows = {}
        for c in COSTS:
            net = net_returns(ww, rr, c)
            tr = trades_from_weights(net, ww)
            st = pf_wr(tr)
            r = net.dropna().to_numpy(dtype=float)
            rows[f"{c:g}"] = {"pf": st["pf"], "n": st["n"], "wr": st["wr"],
                              "mean_pct": st["mean_pct"],
                              "sharpe": round(sharpe(r), 3),
                              "total": round(float(np.prod(1 + r) - 1), 4),
                              "maxdd": round(maxdd(r), 4)}
        out["symbols"][sym] = {"start": str(s.index[cut].date()), "end": str(s.index[-1].date()),
                               "bars_oos": int(len(rr)), "by_cost": rows}
        print(f"\n{sym}  OOS {s.index[cut].date()} -> {s.index[-1].date()}  ({len(rr)} bars)")
        for c, v in rows.items():
            print(f"  cost {c:>3s} bp  pf={v['pf']}  n={v['n']:4d}  wr={v['wr']:.2f}  "
                  f"mean={v['mean_pct']:+.2f}%  sharpe={v['sharpe']:+.2f}  "
                  f"total={v['total']:+.1%}")

    path = os.path.join(RESULTS, "meme_cost.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)


if __name__ == "__main__":
    main()
