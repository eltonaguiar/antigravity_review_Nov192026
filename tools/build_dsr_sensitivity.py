#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_dsr_sensitivity.py

DSR sensitivity report.

For every strategy with >=30 dated trades in docs/all_trades_canonical.json:
  per-trade Sharpe sr = mean(net_pct)/sd(net_pct), n = #trades
Deflated Sharpe threshold (Bailey & Lopez de Prado):
  SR0(N) = sd_cs * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))]
  g = 0.5772156649 (Euler-Mascheroni), e = Euler's number
  sd_cs = cross-sectional sample sd of per-trade Sharpe across eligible strategies
DSR = Phi( (sr - SR0) * sqrt(n-1) )   # DSR >= 0.95 clears
Power: P( a strategy with true annual Sharpe 0.5 at 25 trades/yr
         (true per-trade Sharpe 0.1) clears DSR 0.95 ) at n=100 and n=300,
         using Lo (2002) SE = sqrt((1 + 0.5*sr_true^2)/(n-1)).
Writes docs/dsr_sensitivity.json (only new file).
"""

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))   # was referenced but never defined:
                                                    # the E6 dispersion gate silently disabled itself
                                                    # in the except-branch on every run
TRADES = os.path.join(REPO, "docs", "all_trades_canonical.json")
OUT = os.path.join(REPO, "docs", "dsr_sensitivity.json")
sys.path.insert(0, HERE)
import dsr_disclosure as rule_dsr  # noqa: E402  (the disclosure rule of record)

_ap = argparse.ArgumentParser(description="Rebuild docs/dsr_sensitivity.json")
_ap.add_argument("--no-write", action="store_true",
                 help="compute and validate everything, write nothing (used to exercise the guards)")
_ARGS = _ap.parse_args()

MIN_N = 30
G = 0.5772156649          # Euler-Mascheroni constant
E = math.e                 # Euler's number
DSR_THRESHOLD = 0.95
N_VALUES = [46, 100, 110, 296, 522, 702, 1009, 48577]  # 110 = distinct evidence payloads (E7)  # SENSITIVITY: label count, DB names, enumerated, reported
Z_95 = None  # filled below

# ---------------- normal CDF (erf) and inverse CDF (Acklam) ----------------
def phi(x):
    """Standard normal CDF via math.erf."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def phinv(p):
    """Standard normal inverse CDF (Acklam's approximation, ~1e-9)."""
    a = [-39.69683028665376, 220.9460984245205, -275.9285104469687,
         138.3577518672690, -30.66479806614716, 2.506628277459239]
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866,
         66.80131188771972, -13.28068155288572]
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838,
         -2.549732539343734, 4.374664141464968, 2.938163982698783]
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996,
         3.754408661907416]
    plow = 0.02425
    phigh = 1.0 - plow
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5])
        den = ((((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
        return num / den
    if p <= phigh:
        q = p - 0.5
        r = q * q
        num = (((((a[0]*r + a[1])*r + a[2])*r + a[3])*r + a[4])*r + a[5]) * q
        den = (((((b[0]*r + b[1])*r + b[2])*r + b[3])*r + b[4])*r + 1.0)
        return num / den
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    num = (((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5])
    den = ((((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
    return -(num / den)

Z_95 = phinv(0.95)

# ---------------- load trades ----------------
with open(TRADES, "r", encoding="utf-8") as f:
    data = json.load(f)
trades = data["trades"]

# group by strategy_id (dated == has entry_ts & exit_ts; all rows have both)
from collections import defaultdict
per_strat = defaultdict(list)
for r in trades:
    if not r.get("entry_ts") or not r.get("exit_ts"):
        continue
    v = r.get("net_pct")
    if v is None:
        continue
    per_strat[r["strategy_id"]].append(float(v))

# per-trade Sharpe for strategies with >= MIN_N dated trades
rows = []
for sid, vals in per_strat.items():
    n = len(vals)
    if n < MIN_N:
        continue
    m = statistics.mean(vals)
    sd = statistics.stdev(vals)   # sample sd (n-1)
    if sd == 0.0:
        continue  # sr undefined
    sr = m / sd
    z = [(v - m) / sd for v in vals]
    skew = sum(x ** 3 for x in z) / n
    kurt = sum(x ** 4 for x in z) / n     # non-excess kurtosis, normal = 3
    rows.append({"strategy_id": sid, "n": n, "sr": sr, "skew": skew, "kurt": kurt,
                 "all_equal": False})

rows.sort(key=lambda x: (-x["sr"], x["strategy_id"]))

# cross-sectional sample sd of per-trade Sharpe across eligible strategies
sr_values = [r["sr"] for r in rows]
sd_cs = statistics.stdev(sr_values) if len(sr_values) > 1 else 0.0

# ---------------- dispersion guards (E6): the live dispersion must be measured, not assumed
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("dispersion_gate", os.path.join(HERE, "dispersion_gate__e6a1.py"))
_gate = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_gate)

# (a) self-consistency: the sd written must be the sd the emitted rows imply.  This catches a
#     hardcoded/stale sd_cs, which is how one seat's V ends up in another seat's count.
_recomputed = statistics.stdev([r["sr"] for r in rows]) if len(rows) > 1 else sd_cs
_gate.publish_guard(sd_cs, _recomputed, tol=1e-6)

# (b) measurement: the sd must agree with the published, independently generated measurement of
#     this same row set (docs/dsr_dispersion_measurement.json).  A missing measurement is a hard
#     stop, not a warning: without it the count has no citable dispersion and must not ship.
_meas = rule_dsr.load_measurements(REPO)
if not _meas or not (_meas.get("measurements") or {}).get("canonical_ledger"):
    print("DISPERSION GATE BLOCKED: no docs/dsr_dispersion_measurement.json (canonical_ledger) - "
          "run tools/measure_dsr_dispersion.py before publishing any survivor count")
    raise SystemExit(2)
_meas_canon = _meas["measurements"]["canonical_ledger"]
_gate.publish_guard(sd_cs, float(_meas_canon["sd"]), tol=0.25)

# ---------------- disclosure rule: a survivor count is not emitted without its basis
MEASUREMENT_SHA = rule_dsr.sha256_file(os.path.join(REPO, "docs", "dsr_dispersion_measurement.json"))
SURVIVOR_BASIS = {
    "v": sd_cs ** 2,
    "sd": sd_cs,
    "n": list(N_VALUES),
    "construction": "cross-sectional",
    "construction_text": ("SR0(N) = SD_cs * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))], g = %.10f; "
                          "DSR = Phi((sr - SR0) * sqrt(n-1) / denom), "
                          "denom = sqrt(1 - skew*sr + (kurt-1)/4 * sr^2)" % G),
    "v_definition": ("cross-sectional sample variance (ddof=1) of per-trade Sharpe "
                     "(mean(net_pct)/stdev(net_pct)) across %d strategy rows with >= %d dated trades "
                     "in docs/all_trades_canonical.json; independent measurement: "
                     "docs/dsr_dispersion_measurement.json:canonical_ledger (rows_eligible %d)"
                     % (len(rows), MIN_N, int(_meas_canon.get("rows_eligible") or 0))),
    "source": "docs/dsr_dispersion_measurement.json:canonical_ledger",
    "source_sha256": MEASUREMENT_SHA,
}
rule_dsr.require_basis(SURVIVOR_BASIS, context="DSR survivor count (docs/dsr_sensitivity.json)")
print(rule_dsr.basis_line(SURVIVOR_BASIS))

# SR0 per N
def sr0(n_trials):
    return sd_cs * ((1.0 - G) * phinv(1.0 - 1.0 / n_trials)
                    + G * phinv(1.0 - 1.0 / (n_trials * E)))

sr0_map = {N: sr0(N) for N in N_VALUES}

# DSR per strategy per N
for r in rows:
    r["dsr_at_each_N"] = {}
    n1 = r["n"] - 1
    # Full Bailey / Lopez de Prado denominator. The normal-returns shortcut (denominator 1)
    # flatters positively skewed strategies, which is most of this hub, so it is kept only
    # as a comparison field and never used for the gate.
    denom = math.sqrt(max(1e-9, 1.0 - r["skew"] * r["sr"]
                          + (r["kurt"] - 1.0) / 4.0 * r["sr"] ** 2))
    r["dsr_simplified"] = {}
    for N in N_VALUES:
        raw = (r["sr"] - sr0_map[N]) * math.sqrt(n1)
        r["dsr_at_each_N"][str(N)] = phi(raw / denom)
        r["dsr_simplified"][str(N)] = phi(raw)

# survivors: DSR >= 0.95
survivors = {}
for N in N_VALUES:
    survivors[str(N)] = sum(1 for r in rows if r["dsr_at_each_N"][str(N)] >= DSR_THRESHOLD)

# ---------------- power ----------------
# true annual Sharpe 0.5 at 25 trades/yr => true per-trade Sharpe 0.1
TRUE_ANNUAL = 0.5
TRADES_PER_YEAR = 25.0
TRUE_SR = TRUE_ANNUAL / math.sqrt(TRADES_PER_YEAR)  # 0.1

def power_at(n_trades, n_trials):
    """P(sr_hat >= SR0 + z_95/sqrt(n-1)) with sr_hat ~ N(TRUE_SR, SE)."""
    se = math.sqrt((1.0 + 0.5 * TRUE_SR * TRUE_SR) / (n_trades - 1.0))
    cutoff = sr0_map[n_trials] + Z_95 / math.sqrt(n_trades - 1.0)
    return phi((TRUE_SR - cutoff) / se)

power = {
    "params": {
        "true_annual_sharpe": TRUE_ANNUAL,
        "trades_per_year": TRADES_PER_YEAR,
        "true_per_trade_sharpe": TRUE_SR,
        "dsr_threshold": DSR_THRESHOLD,
        "z_0p95": Z_95,
    },
    "n_100": {str(N): power_at(100, N) for N in N_VALUES},
    "n_300": {str(N): power_at(300, N) for N in N_VALUES},
}

# ---------------- write json ----------------
report = {
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "tool": "tools/build_dsr_sensitivity.py",
    "inputs": {
        "trades": "docs/all_trades_canonical.json",
        "trades_sha256": rule_dsr.sha256_file(TRADES),
        "dispersion_measurement": "docs/dsr_dispersion_measurement.json",
        "dispersion_measurement_sha256": MEASUREMENT_SHA,
        "min_dated_trades": MIN_N,
        "dscr_threshold": DSR_THRESHOLD,
        "g": G,
    },
    "sd_cross_sectional": sd_cs,
    "strategies_evaluated": len(rows),
    "n_values": N_VALUES,
    "sr0_at_each_N": {str(N): sr0_map[N] for N in N_VALUES},
    "rows": rows,
    "survivors": survivors,
    "survivor_count_basis": SURVIVOR_BASIS,
    "power": power,
}

if _ARGS.no_write:
    print("--no-write: guards passed; docs/dsr_sensitivity.json not rewritten")
else:
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
if not _ARGS.no_write:
    os.chmod(OUT, 0o644) if os.name != "nt" else None

# ---------------- summary table ----------------
def fmt(x):
    return f"{x:.4f}"

print(f"DSR sensitivity report")
print(f"  strategies with >= {MIN_N} dated trades: {len(rows)}")
print(f"  sd_cross_sectional (sample, ddof=1): {fmt(sd_cs)}")
print(f"  SR0 per N: " + ", ".join(f"N={N}: {fmt(sr0_map[N])}" for N in N_VALUES))
print()
hdr = f"{'strategy_id':26s} {'n':>6s} {'sr':>8s} " + " ".join(f"DSR@{N:<5d}" for N in N_VALUES)
print(hdr)
print("-" * len(hdr))
for r in rows:
    line = f"{r['strategy_id']:26s} {r['n']:6d} {fmt(r['sr']):>8s} "
    line += " ".join(f"{fmt(r['dsr_at_each_N'][str(N)]):>10s}" for N in N_VALUES)
    print(line)
print()
print("Survivors (DSR >= 0.95):")
for N in N_VALUES:
    print(f"  N={N:<6d} survivors={survivors[str(N)]:<4d}  ({survivors[str(N)]/len(rows)*100:.1f}% of {len(rows)} evaluated)")
print()
print("Power: true annual Sharpe 0.5 @ 25 trades/yr (per-trade 0.1) clearing DSR 0.95")
print(f"  {'n':>6s} " + " ".join(f"N={N:<5d}" for N in N_VALUES))
for n in (100, 300):
    print(f"  {n:6d} " + " ".join(f"{fmt(power[f'n_{n}'][str(N)]):>8s}" for N in N_VALUES))
print()
print(("--no-write: nothing written" if _ARGS.no_write else f"Wrote {OUT}"))
