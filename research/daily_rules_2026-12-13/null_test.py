"""Null test: does a rule beat random entries of the same length and count?

The challenger table looks strong because every rule is long-only and the test
window trends up. Profit factor alone cannot separate skill from drift. So each
class's top rule is compared with a null: random long entries, same number of
trades, same average holding period, same cost, same out-of-sample window, 300
draws. If the rule's PF sits inside that null, the rule is drift with a nicer
name.

Writes results/null_test.json.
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
from challenger import trades_from_weights, pf_wr, CONSERVATIVE, OOS_FRACTION

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
DRAWS = 300
rng = np.random.default_rng(7)


def rule_trades(s: pd.Series, rule: str, cost_bps: float):
    r1 = s.pct_change()
    w = families(s)[rule]
    cut = int(len(s) * (1 - OOS_FRACTION))
    net = net_returns(w, r1, cost_bps).iloc[cut:]
    ww = w.iloc[cut:]
    tr = trades_from_weights(net, ww)
    held = ww.shift(1).fillna(0.0).to_numpy()
    # average run length of a long stretch
    runs, cur = [], 0
    for v in held:
        if v > 0:
            cur += 1
        elif cur:
            runs.append(cur)
            cur = 0
    if cur:
        runs.append(cur)
    return tr, (float(np.mean(runs)) if runs else 0.0), r1.iloc[cut:], cut


def random_pfs(r1: pd.Series, n_trades: int, hold: int, cost_bps: float, draws: int) -> list[float]:
    r = r1.fillna(0.0).to_numpy()
    n = len(r)
    hold = max(1, int(round(hold)))
    out = []
    cost = cost_bps / 1e4
    for _ in range(draws):
        tr = []
        for _t in range(n_trades):
            if n <= hold + 1:
                break
            i = int(rng.integers(0, n - hold - 1))
            seg = r[i + 1:i + 1 + hold]
            acc = float(np.prod(1 + seg)) * (1 - 2 * cost) - 1
            tr.append(acc)
        st = pf_wr(tr)
        if st["pf"] not in (None, float("inf")):
            out.append(st["pf"])
    return out


def main() -> None:
    chal_path = os.path.join(RESULTS, "challenger.json")
    chal = json.load(open(chal_path, encoding="utf-8"))
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "draws": DRAWS, "classes": {}}
    pools = dict(LOCAL)
    for cls in YF:
        pools[cls] = [(t, None) for t in YF[cls]]
    for cls, info in chal["classes"].items():
        rule = info["best_rule"]
        if not rule:
            continue
        pfs, nulls = [], []
        for sym, fp in pools.get(cls, []):
            s = load_series(fp) if fp else yf_series(sym)
            if s is None or len(s) < 800:
                continue
            tr, hold, r1, _cut = rule_trades(s, rule, CONSERVATIVE[cls])
            st = pf_wr(tr)
            if st["pf"] in (None, float("inf")) or st["n"] < 5:
                continue
            pfs.append(st["pf"])
            nulls.extend(random_pfs(r1, st["n"], hold, CONSERVATIVE[cls], DRAWS))
        if not pfs:
            continue
        null = np.array(nulls, dtype=float)
        rule_pf = float(np.median(pfs))
        p = float((null >= rule_pf).mean()) if null.size else 1.0
        out["classes"][cls] = {
            "rule": rule, "rule_pf_median": round(rule_pf, 3),
            "null_pf_p05": round(float(np.percentile(null, 5)), 3) if null.size else None,
            "null_pf_p50": round(float(np.percentile(null, 50)), 3) if null.size else None,
            "null_pf_p95": round(float(np.percentile(null, 95)), 3) if null.size else None,
            "p_value": round(p, 3),
            "beats_null": bool(p < 0.05),
        }
        c = out["classes"][cls]
        print(f"{cls:10s} {rule:14s} pf={c['rule_pf_median']:6.3f} "
              f"null p5/p50/p95={c['null_pf_p05']}/{c['null_pf_p50']}/{c['null_pf_p95']} "
              f"p={c['p_value']:.3f} {'BEATS NULL' if c['beats_null'] else 'inside null'}", flush=True)

    path = os.path.join(RESULTS, "null_test.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("\nwrote", path)


if __name__ == "__main__":
    main()
