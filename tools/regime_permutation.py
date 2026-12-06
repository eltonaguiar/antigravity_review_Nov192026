#!/usr/bin/env python3
"""Does the regime gate discriminate, or does it pass noise?

Falsification test for T8. Take each eligible strategy's (state, net_pct) pairs, shuffle the
state labels (preserving cell sizes), and re-apply the gate. If shuffled labels pass about as
often as the real ones, the gate measures nothing and must not be used to promote a strategy.

Gate under test (analytic form of the bootstrap gate, same rule):
  a strategy passes when >=2 states have n>=10 and a one-sample t against zero above 1.96
"""
from __future__ import annotations
import collections, importlib.util, json, math, os, random, statistics, sys
from bisect import bisect_left

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
BRT = os.path.join(HERE, "build_regime_table.py")
OUT = os.path.join(DOCS, "regime_permutation.json")
SHUFFLES = int(os.environ.get("SHUFFLES", "50"))

def load_build_regime():
    spec = importlib.util.spec_from_file_location("brt", BRT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def passes(cells, min_cell=10, t_min=1.96):
    hits = 0
    for vals in cells.values():
        if len(vals) < min_cell:
            continue
        mu = statistics.mean(vals)
        sd = statistics.pstdev(vals)
        if sd <= 0:
            continue
        if mu / (sd / math.sqrt(len(vals))) > t_min:
            hits += 1
    return hits >= 2

def main():
    brt = load_build_regime()
    px = brt.load_spy()
    states = brt.build_states(px)
    keys = sorted(states)
    trades = json.load(open(os.path.join(DOCS, "all_trades_canonical.json"), encoding="utf-8"))["trades"]
    per = collections.defaultdict(lambda: collections.defaultdict(list))
    for t in trades:
        s = brt.state_for(states, (t.get("entry_ts") or "")[:10], keys)
        if s:
            per[t["strategy_id"]][s].append(float(t["net_pct"]))
    elig = {k: v for k, v in per.items() if sum(len(x) for x in v.values()) >= 30}
    observed = sum(1 for c in elig.values() if passes(c))
    flat = {sid: [(s, v) for s, vals in c.items() for v in vals] for sid, c in elig.items()}
    rnd = random.Random(7)
    dist = []
    for _ in range(SHUFFLES):
        cnt = 0
        for sid, pairs in flat.items():
            labs = [p[0] for p in pairs]
            vals = [p[1] for p in pairs]
            rnd.shuffle(labs)
            cells = collections.defaultdict(list)
            for l, v in zip(labs, vals):
                cells[l].append(v)
            if passes(cells):
                cnt += 1
        dist.append(cnt)
    mu = statistics.mean(dist)
    p = (sum(1 for d in dist if d >= observed) + 1.0) / (SHUFFLES + 1.0)
    payload = {
        "schema": "regime-permutation/v1",
        "gate_under_test": ">=2 states with n>=10 and one-sample t>1.96",
        "strategies": len(elig),
        "observed_passing": observed,
        "shuffles": SHUFFLES,
        "permuted_mean": round(mu, 2),
        "permuted_max": max(dist),
        "permuted_min": min(dist),
        "p_value": round(p, 4),
        "verdict": ("GATE DOES NOT DISCRIMINATE: shuffled state labels pass about as often as the "
                    "real ones; demote to diagnostic unless the state-conditional GAP is tested"
                    if p > 0.05 else "gate discriminates: real labels beat shuffled ones"),
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps(payload, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
