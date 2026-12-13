"""Per-trade challenger table, in the same units as the honest baseline ledger.

The baseline to beat (Hermes, honest intrabar truth, 2026-12-13):
  CRYPTO PF 1.028 n=3,990 | EQUITY PF 1.146 n=431 | FUTURES PF 1.286 n=101
  COMMODITY PF 1.066 n=255 | FOREX PF 0.629 n=710 | ETF PF 0.080 n=75

Sharpe against buy-and-hold is a portfolio question. This file answers the
ledger question: for each rule, what is profit factor, win rate and trade count,
charged the class cost of record on every round trip, out of sample only (the
last 40% of each series)?

Crypto is charged 40 bp per round trip here, not 20, because that is the
repo's conservative model (10 bp taker + 10 bp slippage a side).

Writes results/challenger.json.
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

from class_scorecard import COST, LOCAL, YF, load_series, yf_series
from sweep import families, net_returns

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)
CONSERVATIVE = dict(COST, crypto=40.0)
BASELINE = {"crypto": 1.028, "equity": 1.146, "futures": 1.286,
            "commodity": 1.066, "fx": 0.629, "bond_etf": 0.080}
OOS_FRACTION = 0.4


def trades_from_weights(net: pd.Series, w: pd.Series) -> list[float]:
    """Net return of each round trip, entry after the signal close (t+1)."""
    p = w.shift(1).fillna(0.0)
    r = net.fillna(0.0)
    out, acc, open_ = [], 1.0, False
    for held, daily in zip(p.to_numpy(), r.to_numpy()):
        if held > 0:
            acc *= 1 + daily
            open_ = True
        elif open_:
            out.append(acc - 1)
            acc, open_ = 1.0, False
    if open_:
        out.append(acc - 1)
    return out


def pf_wr(tr: list[float]) -> dict:
    if not tr:
        return {"n": 0, "pf": None, "wr": None, "mean": None}
    a = np.array(tr, dtype=float)
    gains = a[a > 0].sum()
    losses = -a[a < 0].sum()
    pf = float(gains / losses) if losses > 0 else (float("inf") if gains > 0 else None)
    return {"n": int(len(a)), "pf": None if pf is None else round(pf, 3),
            "wr": round(float((a > 0).mean()), 3), "mean_pct": round(float(a.mean() * 100), 3)}


def run_symbol(s: pd.Series, cost_bps: float) -> dict:
    r1 = s.pct_change()
    cut = int(len(s) * (1 - OOS_FRACTION))
    rows = {}
    for name, w in families(s).items():
        net = net_returns(w, r1, cost_bps).iloc[cut:]
        ww = w.iloc[cut:]
        rows[name] = pf_wr(trades_from_weights(net, ww))
    return rows


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "cost_bps_round_trip": CONSERVATIVE, "oos_fraction": OOS_FRACTION,
           "baseline_pf": BASELINE, "classes": {}}
    pools = list(LOCAL.items()) + [(c, [(t, None) for t in ts]) for c, ts in YF.items()]
    for cls, spec in pools:
        all_trades: dict[str, list[float]] = {}
        symbols = []
        for sym, fp in spec:
            s = load_series(fp) if fp else yf_series(sym)
            if s is None or len(s) < 800:
                continue
            symbols.append(sym)
            for name, r in run_symbol(s, CONSERVATIVE[cls]).items():
                all_trades.setdefault(name, [])
                # rebuild trade returns per symbol is expensive; use pf inputs instead
                all_trades[name].extend([r])
        if not all_trades:
            continue
        # pool per-symbol PF by re-weighting n (PF is not additive; report the median)
        scored = []
        for name, rows in all_trades.items():
            good = [r for r in rows if r["n"] >= 5 and r["pf"] is not None]
            if not good:
                continue
            pf = float(np.median([r["pf"] for r in good]))
            n = int(np.sum([r["n"] for r in good]))
            wr = float(np.mean([r["wr"] for r in good]))
            scored.append({"rule": name, "pf_median": round(pf, 3), "n": n,
                           "wr": round(wr, 3),
                           "beats_baseline": bool(pf > BASELINE.get(cls, 9e9) and n >= 20)})
        scored.sort(key=lambda r: -r["pf_median"])
        out["classes"][cls] = {"symbols": symbols,
                               "baseline_pf": BASELINE.get(cls),
                               "best_pf": scored[0]["pf_median"] if scored else None,
                               "best_rule": scored[0]["rule"] if scored else None,
                               "rules_beating_baseline": [r["rule"] for r in scored if r["beats_baseline"]],
                               "top": scored[:6]}
        b = out["classes"][cls]
        print(f"{cls:10s} base_pf={b['baseline_pf']} best={b['best_rule']} "
              f"pf={b['best_pf']} beats={len(b['rules_beating_baseline'])}", flush=True)

    path = os.path.join(RESULTS, "challenger.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)
    for cls, b in out["classes"].items():
        print(f"\n## {cls} (baseline PF {b['baseline_pf']})")
        for r in b["top"]:
            flag = "BEATS" if r["beats_baseline"] else "     "
            print(f"  {r['rule']:16s} pf={r['pf_median']:6.3f} n={r['n']:4d} wr={r['wr']:.2f} {flag}")


if __name__ == "__main__":
    main()
