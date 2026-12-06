#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Independent recheck of two published claims (variant f).
# Claim 1: docs/dsr_sensitivity.json says zero strategies survive DSR 0.95 at N>=296.
# Claim 2: docs/nonoverlap.json says HERMES-CRYPTO-VOLTREND20: n_total=4412, n_nonoverlap=211, mean_concurrency=21.45.
# Recomputed from docs/all_trades_canonical.json only; own Phi/PhiInv.
import json
import math
import os
import statistics
from collections import defaultdict
from datetime import date

REPO = r"C:/Users/zerou/antigravity_review_Nov192026"
CANON = os.path.join(REPO, "docs", "all_trades_canonical.json")
OUT_JSON = os.path.join(REPO, "docs", "independent_recheck__f.json")

MIN_N = 30
G = 0.5772156649
E = math.e
DSR_THRESHOLD = 0.95
N_VALUES = [296, 522]

def phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def phinv(p):
    # standard normal inverse CDF via bisection on our own Phi (robust, no derivative blowups)
    if p <= 0.0:
        return -float("inf")
    if p >= 1.0:
        return float("inf")
    lo, hi = -10.0, 10.0
    for _ in range(120):
        mid = 0.5 * (lo + hi)
        if phi(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)

assert abs(phinv(0.5) - 0.0) < 1e-12
assert abs(phinv(0.975) - 1.959963984540054) < 1e-9
assert abs(phinv(0.95) - 1.6448536269514722) < 1e-9
assert abs(phi(1.959963984540054) - 0.975) < 1e-12

with open(CANON, encoding="utf-8") as f:
    canon = json.load(f)
trades = canon["trades"]

per_strat = defaultdict(list)
for r in trades:
    if not r.get("entry_ts") or not r.get("exit_ts"):
        continue
    v = r.get("net_pct")
    if v is None:
        continue
    per_strat[r["strategy_id"]].append(float(v))

rows = []
for sid, vals in per_strat.items():
    n = len(vals)
    if n < MIN_N:
        continue
    m = statistics.mean(vals)
    sd = statistics.stdev(vals)
    if sd == 0.0:
        continue
    sr = m / sd
    z = [(v - m) / sd for v in vals]
    skew = sum(x ** 3 for x in z) / n
    kurt = sum(x ** 4 for x in z) / n
    rows.append({"strategy_id": sid, "n": n, "sr": sr, "skew": skew, "kurt": kurt})

rows.sort(key=lambda x: (-x["sr"], x["strategy_id"]))
sr_values = [r["sr"] for r in rows]
sd_cs = statistics.stdev(sr_values) if len(sr_values) > 1 else 0.0

def sr0(n_trials):
    return sd_cs * ((1.0 - G) * phinv(1.0 - 1.0 / n_trials) + G * phinv(1.0 - 1.0 / (n_trials * E)))

sr0_map = {N: sr0(N) for N in N_VALUES}
for r in rows:
    n1 = r["n"] - 1
    denom = math.sqrt(max(1e-9, 1.0 - r["skew"] * r["sr"] + (r["kurt"] - 1.0) / 4.0 * r["sr"] ** 2))
    r["denom"] = denom
    r["dsr"] = {}
    for N in N_VALUES:
        raw = (r["sr"] - sr0_map[N]) * math.sqrt(n1)
        r["dsr"][str(N)] = phi(raw / denom)

survivors = {str(N): sum(1 for r in rows if r["dsr"][str(N)] >= DSR_THRESHOLD) for N in N_VALUES}
top = sorted(rows, key=lambda r: -r["dsr"]["296"])[:8]

target = "HERMES-CRYPTO-VOLTREND20"
iv = sorted((t["entry_ts"], t["exit_ts"]) for t in trades if t["strategy_id"] == target)
n_total = len(iv)
last_exit, keep = None, 0
for a, b in iv:
    if last_exit is None or a >= last_exit:
        keep += 1
        last_exit = b
events = []
for a, b in iv:
    events.append((a, 1))
    events.append((b, -1))
events.sort(key=lambda e: (e[0], -e[1]))
cur = peak = 0
acc = 0.0
for _, d in events:
    cur += d
    peak = max(peak, cur)
    acc += cur
mean_conc_event = max(acc / len(events), 1.0) if events else 1.0

def to_d(s):
    s = s.split("T")[0]
    y, m, d = map(int, s.split("-"))
    return date(y, m, d).toordinal()
pts = []
for a, b in iv:
    oa, ob = to_d(a), to_d(b)
    if oa > ob:
        oa, ob = ob, oa
    pts.append((oa, 1))
    pts.append((ob, -1))
pts.sort(key=lambda e: (e[0], -e[1]))
cur = 0
prev_t = None
area = 0.0
for t, d in pts:
    if prev_t is not None and t > prev_t:
        area += cur * (t - prev_t)
    cur += d
    prev_t = t
total_span = pts[-1][0] - pts[0][0] if pts else 0
mean_conc_time = area / total_span if total_span > 0 else 0.0

claim1_holds = (survivors["296"] == 0) and (survivors["522"] == 0)
claim2_holds = (n_total == 4412) and (keep == 211) and (abs(mean_conc_event - 21.45) < 0.005)

report = {
    "schema": "independent_recheck/f/v1",
    "claim1": {
        "claim": "zero strategies survive DSR 0.95 at N>=296",
        "survivors": survivors,
        "n_values_computed": N_VALUES,
        "dsr_threshold": DSR_THRESHOLD,
        "g": G,
        "sd_cross_sectional": sd_cs,
        "sr0_at_each_N": {str(N): sr0_map[N] for N in N_VALUES},
        "eligible_strategies": len(rows),
        "top_by_dsr_296": [
            {"strategy_id": r["strategy_id"], "n": r["n"], "sr": r["sr"], "dsr_296": r["dsr"]["296"], "dsr_522": r["dsr"]["522"]}
            for r in top
        ],
        "claim1_holds": claim1_holds,
    },
    "claim2": {
        "target": target,
        "n_total": n_total,
        "n_nonoverlap_greedy_by_exit": keep,
        "peak_concurrency": peak,
        "mean_concurrency_event_based": mean_conc_event,
        "mean_concurrency_time_weighted": mean_conc_time,
        "claimed": {"n_total": 4412, "n_nonoverlap": 211, "mean_concurrency": 21.45},
    },
    "claim2_holds": claim2_holds,
}

with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, allow_nan=False)
print(json.dumps(report, indent=1))
