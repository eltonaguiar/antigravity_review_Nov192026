"""Recorder and gate for FT-2026-12-13-02: QQQ volatility-target book.

The book: hold QQQ, weight = min(1, 0.15 / 20-day realised vol), decided on the
close and held next day, no leverage, T-bill yield on the uninvested part, cost
6.71 bp on turnover. It is a risk lever, not alpha, so the gate compares it with
two controls on the same forward window:

  - QQQ buy-and-hold            (the thing it must not be worse than)
  - QQQ fixed 60% weight + cash (the control that shows the gain is not just less
                                 exposure; 0.6 is the average weight of the rule)

Pass, both parts:
  Sharpe(vt) >= Sharpe(hold)  AND  maxDD(vt) <= 0.65 * maxDD(hold), at n >= 250
forward days. The fixed-weight control is reported, never gated on, because the
point of the book is drawdown, not beating a constant weight.

Forward window starts after the freeze bar (2026-12-11). Nothing before that
counts. Run daily:

    python voltarget_forward.py            # record + gate
    python voltarget_forward.py --verify   # replay the backtest window
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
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

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "daily_rules_2026-12-13")))

from class_scorecard import yf_series       # noqa: E402
from voltarget_check import weights, book, cash_yield, sharpe, maxdd  # noqa: E402

TEST_ID = "FT-2026-12-13-02"
FREEZE = pd.Timestamp("2026-12-11")
COST = 6.71


def series() -> dict[str, pd.Series]:
    qqq = yf_series("QQQ")
    if qqq is None or len(qqq) < 400:
        raise RuntimeError("QQQ data unavailable")
    cash = cash_yield(qqq.index)
    return {
        "hold": book(qqq, weights(qqq, None), cash),
        "fixed60": book(qqq, weights(qqq, -60.0), cash),
        "vt15": book(qqq, weights(qqq, 0.15), cash),
    }


def stats(r: pd.Series) -> dict:
    a = r.dropna().to_numpy()
    if a.size == 0:
        return {"n": 0, "sharpe": None, "total_pct": None, "maxdd": None}
    return {"n": int(a.size), "sharpe": round(sharpe(a, 252.0), 3),
            "total_pct": round(float((np.prod(1 + a) - 1) * 100), 2),
            "maxdd": round(maxdd(a), 4),
            "hit_days": round(float((a > 0).mean()), 3)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true",
                    help="replay the last 40 percent of history instead of the forward window")
    args = ap.parse_args()

    s = series()
    os.makedirs(STATE, exist_ok=True)
    out: dict = {"id": TEST_ID, "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "cost_bps_round_trip": COST, "freeze_last_bar": str(FREEZE.date())}
    for name, r in s.items():
        full = r.dropna()
        last_bar = str(full.index[-1].date())
        seg = full.iloc[int(len(full) * 0.6):] if args.verify else full[full.index > FREEZE]
        out[name] = stats(seg)
        out[name]["last_bar"] = last_bar

    if args.verify:
        real = {"window": "last 40% of history", **out["vt15"],
                "hold_sharpe": out["hold"]["sharpe"], "fixed60_sharpe": out["fixed60"]["sharpe"],
                "hold_maxdd": out["hold"]["maxdd"]}
        ok = (real["sharpe"] >= real["hold_sharpe"]
              and real["maxdd"] >= 0.65 * real["hold_maxdd"])   # maxdd is negative
        real["replay_matches_evidence"] = bool(ok)
        print(json.dumps({"id": TEST_ID, "replay": real}, indent=1))
        return

    n = out["vt15"]["n"] or 0
    hold_sh, vt_sh = out["hold"]["sharpe"], out["vt15"]["sharpe"]
    hold_dd, vt_dd = out["hold"]["maxdd"], out["vt15"]["maxdd"]
    if n < 250:
        verdict, why = "insufficient", f"n={n} < 250 forward days"
    elif vt_sh is None or hold_sh is None:
        verdict, why = "insufficient", "no returns yet"
    elif vt_sh < hold_sh:
        verdict, why = "fail", f"Sharpe {vt_sh} < hold {hold_sh}"
    elif vt_dd is None or hold_dd is None or vt_dd < 0.65 * hold_dd:
        verdict, why = "fail", f"drawdown {vt_dd} not at most 65% of hold {hold_dd}"
    else:
        verdict, why = "pass", (f"Sharpe {vt_sh} >= hold {hold_sh} and "
                               f"drawdown {vt_dd} <= 65% of hold {hold_dd}")
    out.update({"verdict": verdict, "why": why,
                "fixed60_control": {"sharpe": out["fixed60"]["sharpe"],
                                    "maxdd": out["fixed60"]["maxdd"],
                                    "note": "reported, not gated: the book is a risk lever"}})
    for name, r in s.items():
        seg = r.dropna()
        seg = seg[seg.index > FREEZE]
        seg.to_frame(name).to_csv(os.path.join(STATE, f"{TEST_ID}_{name}.csv"))
    path = os.path.join(STATE, "gate_latest.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"{TEST_ID}  forward days={n}  last bar={out['vt15']['last_bar']}")
    for name in ("vt15", "fixed60", "hold"):
        r = out[name]
        print(f"  {name:8s} sharpe={r['sharpe']} total={r['total_pct']}% dd={r['maxdd']}")
    print(f"  VERDICT {verdict.upper()} — {why}")


if __name__ == "__main__":
    main()
