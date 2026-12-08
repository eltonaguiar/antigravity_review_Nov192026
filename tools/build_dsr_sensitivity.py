#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_dsr_sensitivity.py

DSR sensitivity report -- TWO bases, both published, one of them gating.

The two surfaces of this project had been deflating at different dispersions, so the same
row could read DSR 0.95 on one and 0.4 on the other:

  * the row-variance basis the hub itself publishes (evidence.dsr / evidence.dsr_sr0):
      sr0(N) = sqrt(1/n) * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))]
      DSR    = Phi((sr - sr0) * sqrt(n-1) / denom)
      denom  = sqrt(1 - skew*sr + (kurt-1)/4 * sr^2)
    i.e. every row is deflated against the variance of its OWN Sharpe estimator
    (V_row = 1/n at the hub's population-moment convention).  This is the basis of record
    for the PBO/DSR promotion gate (tools/pbo_dsr_policy.py): a gate that judges a hub row
    must use the number the hub publishes for that row.

  * the cross-sectional basis (survivors, sr0_at_each_N, sd_cross_sectional):
      sr0(N) = SD_cs * bracket(N), SD_cs = sample sd of per-trade Sharpe across eligible rows.
    Kept unchanged as the sensitivity surface the published pages cite.

Output blocks (docs/dsr_sensitivity.json):

  rows                 cross-sectional table, one entry per row with >= --min-cross-n dated
                       trades; fields and values keep their published meaning (per-trade
                       Sharpe uses the sample sd, ddof=1)
  rows_row_basis       gate table, one entry per row with >= --min-row-n dated trades, on the
                       hub's own conventions (population sd ddof=0; sr0 = bracket(N)/sqrt(n));
                       gate_basis.field names this array
  survivors            cross-sectional counts (unchanged key, unchanged meaning)
  survivors_row_basis  per-row-basis counts at the same N grid
  gate_basis           declaration: which table the promotion gate must read, and why
  row_variance         the V/SD/N/construction disclosure for the per-row survivor counts
  reconciliation       how many rows' published evidence.dsr the gate table reproduces, with
                       every residual row named

Usage:
    python tools/build_dsr_sensitivity.py                 # regenerate docs/dsr_sensitivity.json
    python tools/build_dsr_sensitivity.py --no-write      # compute + validate, write nothing
    python tools/build_dsr_sensitivity.py --ledger X.json # cross-sectional table from a given ledger
"""

import argparse
import hashlib
import importlib.util as _ilu
import json
import math
import os
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone

def sha256_lf(path):
    """sha256 of a file's CONTENT with line endings folded to LF.

    The checkout writes CRLF when core.autocrlf=true, so hashing raw bytes bakes a
    platform-specific sha into a published artifact (measured: the same hub hashed
    d773ca3e on a Windows checkout and 9cf42cf4 on an LF one).  Every input
    fingerprint in this artifact is content, not checkout.
    """
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))   # was referenced but never defined:
                                                    # the E6 dispersion gate silently disabled itself
                                                    # in the except-branch on every run
HUB = os.path.join(REPO, "docs", "strategies_hub.json")
TRADES = os.path.join(REPO, "docs", "all_trades_canonical.json")
OUT = os.path.join(REPO, "docs", "dsr_sensitivity.json")
sys.path.insert(0, HERE)
import dsr_disclosure as rule_dsr  # noqa: E402  (the disclosure rule of record)
import dsr_v2 as canon  # noqa: E402  (the single DSR implementation, dsr-v2.0.0)

_ap = argparse.ArgumentParser(description="Rebuild docs/dsr_sensitivity.json")
_ap.add_argument("--hub", default=HUB, help="hub JSON carrying evidence.trades per row")
_ap.add_argument("--ledger", default=TRADES,
                 help="canonical flat ledger for the cross-sectional table (a derived, untracked "
                      "artifact); when absent the cross-sectional table is computed from the hub's "
                      "embedded ledgers")
_ap.add_argument("--min-cross-n", type=int, default=30,
                 help="dated-trade floor for the cross-sectional sensitivity population")
_ap.add_argument("--min-row-n", type=int, default=10,
                 help="dated-trade floor for the per-row gate table (10 is the hub's own "
                      "deflated_sharpe floor, below which the hub publishes no DSR at all)")
_ap.add_argument("--no-write", action="store_true",
                 help="compute and validate everything, write nothing (used to exercise the guards)")
_ARGS = _ap.parse_args()

MIN_N = _ARGS.min_cross_n   # kept: docs/pages refer to the 30-trade cross-sectional floor
G = 0.5772156649          # Euler-Mascheroni constant
E = math.e                 # Euler's number
DSR_THRESHOLD = 0.95
#: Must contain the gate's own trial counts. 110 = distinct evidence payloads (E7);
#: 296 = the published hub row count. tools/pbo_dsr_policy.py enforces both.
GATE_TRIAL_COUNTS = (110, 296)
N_VALUES = [46, 100, 110, 296, 522, 702, 1009, 48577]  # 110 = distinct evidence payloads (E7)

# ---------------- canonical primitives (tools/dsr_v2.py) ----------------
# This file used to carry its own copy of phi/phinv/bracket/row_stats. The
# copies agreed to 1e-9, which was enough for the two surfaces to disagree
# about a verdict on the same row. They now delegate, so there is one body.
phi = canon.norm_cdf
phinv = canon.norm_ppf
bracket = canon.bracket
DSR_IMPL = canon.IMPL_VERSION
Z_95 = phinv(0.95)


def row_stats(vals, ddof):
    """Per-trade Sharpe and shape moments, from the canonical implementation.

    ddof=0 is the hub convention; ddof=1 is the published cross-sectional
    sensitivity table's convention. Both are stated in the artifact.
    """
    return canon.row_stats(vals, ddof=ddof)


def dsr_row_basis(st, n_trials):
    """The hub's published convention: sr0 = bracket(N)/sqrt(n), population moments."""
    sr0 = bracket(n_trials) * math.sqrt(1.0 / st["n"])
    return phi((st["sr"] - sr0) * math.sqrt(st["n"] - 1) / st["denom"])


def dsr_cross_sectional(st, sd_cs_value, n_trials):
    """The published sensitivity convention: sr0 = SD_cs * bracket(N)."""
    return phi((st["sr"] - sd_cs_value * bracket(n_trials))
               * math.sqrt(st["n"] - 1) / st["denom"])


# ---------------- load the hub: the surface of record for a row's own ledger ----------------
with open(_ARGS.hub, "r", encoding="utf-8") as _fh:
    _HUB_DOC = json.load(_fh)

_hub_series = {}          # id -> (net_pct list, evidence dict)
for _r in (_HUB_DOC.get("strategies") or []):
    _ev = _r.get("evidence") or {}
    _vals = [float(t["net_pct"]) for t in (_ev.get("trades") or [])
             if isinstance(t, dict) and t.get("net_pct") is not None]
    if _vals:
        _hub_series[str(_r.get("id"))] = (_vals, _ev)


# ---------------- cross-sectional table (the sensitivity surface) ----------------
_ledger_path = _ARGS.ledger
_ledger_present = bool(_ledger_path) and os.path.exists(_ledger_path)
_cross_source = ("docs/all_trades_canonical.json" if _ledger_present
                 else "hub-embedded evidence.trades (ledger absent)")

per_strat = defaultdict(list)
if _ledger_present:
    with open(_ledger_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    for r in (data.get("trades") or []):
        if not r.get("entry_ts") or not r.get("exit_ts"):
            continue
        v = r.get("net_pct")
        if v is None:
            continue
        per_strat[r["strategy_id"]].append(float(v))
else:
    for sid, (vals, _ev) in _hub_series.items():
        per_strat[sid].extend(vals)

rows = []
for sid, vals in per_strat.items():
    if len(vals) < MIN_N:
        continue
    st = row_stats(vals, ddof=1)
    if st is None:
        continue
    rows.append({"strategy_id": sid, "n": st["n"], "sr": st["sr"], "skew": st["skew"],
                 "kurt": st["kurt"], "all_equal": False})
    rows[-1]["_st"] = st
rows.sort(key=lambda x: (-x["sr"], x["strategy_id"]))

sr_values = [r["sr"] for r in rows]
sd_cs = statistics.stdev(sr_values) if len(sr_values) > 1 else 0.0

# ---------------- dispersion guards (E6): the live dispersion must be measured, not assumed
_spec = _ilu.spec_from_file_location("dispersion_gate", os.path.join(HERE, "dispersion_gate__e6a1.py"))
_gate = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_gate)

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
MEASUREMENT_PATH = os.path.join(REPO, "docs", "dsr_dispersion_measurement.json")
MEASUREMENT_SHA = sha256_lf(MEASUREMENT_PATH)
#: The pin a citation actually depends on is the measurement's SEMANTIC content (the sd, the
#: eligible-row count and the input shas).  The file sha cannot serve as that pin:
#: tools/measure_dsr_dispersion.py stamps generated_at on every run, so a byte-identical
#: measurement re-emitted a second later has a different file sha.  The file sha is recorded
#: marked advisory, and tools/check_dsr_pins.py validates the semantic pin against the
#: measurement instead of demanding the bytes never move.
MEASUREMENT_PIN = {
    "artifact": "docs/dsr_dispersion_measurement.json",
    "measurement": "canonical_ledger",
    "generated_at": _meas_canon.get("generated_at") or _meas.get("generated_at"),
    "sd": float(_meas_canon["sd"]),
    "v": float(_meas_canon["v"]),
    "rows_eligible": int(_meas_canon.get("rows_eligible") or 0),
    "inputs_sha256": (_meas_canon.get("inputs") or {}).get("sha256"),
    "file_sha256": MEASUREMENT_SHA,
    "file_sha256_is_advisory": True,
    "pin_rule": ("a citation depends on sd / v / rows / input shas, not on the file bytes: "
                 "generated_at moves the file sha on every run, so file_sha256 and generated_at "
                 "are advisory (tools/check_dsr_pins.py reports them, never fails on them)"),
}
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
                     "in %s; independent measurement: "
                     "docs/dsr_dispersion_measurement.json:canonical_ledger (rows_eligible %d)"
                     % (len(rows), MIN_N, _cross_source,
                        int(_meas_canon.get("rows_eligible") or 0))),
    "source": "docs/dsr_dispersion_measurement.json:canonical_ledger",
    "source_sha256": MEASUREMENT_SHA,
    "source_sha256_is_advisory": True,
    "source_pin_ref": "inputs.dispersion_measurement_pin",
}
rule_dsr.require_basis(SURVIVOR_BASIS, context="DSR survivor count (docs/dsr_sensitivity.json, cross-sectional)")
print(rule_dsr.basis_line(SURVIVOR_BASIS))

sr0_map = {N: sd_cs * bracket(N) for N in N_VALUES}

for r in rows:
    st = r.pop("_st")
    r["dsr_at_each_N"] = {str(N): dsr_cross_sectional(st, sd_cs, N) for N in N_VALUES}
    # Full Bailey / Lopez de Prado denominator. The normal-returns shortcut (denominator 1)
    # flatters positively skewed strategies, which is most of this hub, so it is kept only
    # as a comparison field and never used for a gate.
    r["dsr_simplified"] = {str(N): phi((st["sr"] - sr0_map[N]) * math.sqrt(st["n"] - 1))
                           for N in N_VALUES}

survivors = {str(N): sum(1 for r in rows if r["dsr_at_each_N"][str(N)] >= DSR_THRESHOLD)
             for N in N_VALUES}

# ---------------- per-row table (the GATE basis): the hub's own dispersion convention -------
gate_rows = []
for sid, (vals, ev) in _hub_series.items():
    st = row_stats(vals, ddof=0)
    if st is None or st["n"] < _ARGS.min_row_n:
        continue
    sr0_row = {str(N): bracket(N) * math.sqrt(1.0 / st["n"]) for N in N_VALUES}
    table = {str(N): dsr_row_basis(st, N) for N in N_VALUES}
    entry = {
        "strategy_id": sid,
        "n": st["n"],
        "v": 1.0 / st["n"],
        "sd": math.sqrt(1.0 / st["n"]),
        "dsr_impl": DSR_IMPL,
        "sr": st["sr"],
        "skew": st["skew"],
        "kurt": st["kurt"],
        "denom": st["denom"],
        "sr0_at_each_N": sr0_row,
        "dsr_at_each_N": table,
        "source": "docs/strategies_hub.json:strategies[].evidence.trades",
    }
    pub, pub_n = ev.get("dsr"), ev.get("dsr_trials")
    if isinstance(pub, (int, float)) and not isinstance(pub, bool) and isinstance(pub_n, int):
        # The hub deflates at its own trial count (237 board variants today), which is not one of
        # the published sensitivity N values - so recompute it here rather than looking it up.
        got = table[str(pub_n)] if str(pub_n) in table else dsr_row_basis(st, pub_n)
        entry["published"] = {
            "dsr": pub,
            "n_trials": pub_n,
            "dsr_sr0": ev.get("dsr_sr0"),
            "recomputed": round(got, 6),
            "delta": round(got - float(pub), 6),
        }
    gate_rows.append(entry)
gate_rows.sort(key=lambda x: (-x["sr"], x["strategy_id"]))

survivors_row_basis = {str(N): sum(1 for r in gate_rows
                                   if r["dsr_at_each_N"][str(N)] >= DSR_THRESHOLD)
                       for N in N_VALUES}

_inv_n = [1.0 / r["n"] for r in gate_rows]
ROW_VAR_BASIS = {
    "v": statistics.median(_inv_n) if _inv_n else None,
    "n": list(GATE_TRIAL_COUNTS),
    "construction": "row-variance",
    "construction_text": ("SR0(N) = sqrt(1/n) * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))], "
                          "g = %.10f; DSR = Phi((sr - SR0) * sqrt(n-1) / denom), "
                          "denom = sqrt(1 - skew*sr + (kurt-1)/4 * sr^2); sr, skew and kurt are "
                          "the row's own population moments (ddof=0), exactly as the hub's "
                          "evidence.dsr is computed" % G),
    "v_definition": ("per-row variance of the Sharpe estimator, V_row = 1/n (the hub's convention: "
                     "sr0 = bracket(N)/sqrt(n)); the number reported here is the MEDIAN V_row over "
                     "the %d rows in rows_row_basis (range %.6g .. %.6g). There is no single pooled "
                     "dispersion in this construction - the hurdle is evaluated per row"
                     % (len(gate_rows),
                        min(_inv_n, default=0.0), max(_inv_n, default=0.0))),
    "source": "docs/strategies_hub.json:strategies[].evidence.trades",
    "source_sha256": sha256_lf(_ARGS.hub),
    "source_sha256_basis": "sha256 of docs/strategies_hub.json content with CRLF folded to LF",
}
ROW_VAR_BASIS["sd"] = math.sqrt(ROW_VAR_BASIS["v"]) if ROW_VAR_BASIS["v"] else None
rule_dsr.require_basis(ROW_VAR_BASIS, context="DSR survivor count (docs/dsr_sensitivity.json, per-row basis)")
print(rule_dsr.basis_line(ROW_VAR_BASIS))

# ---------------- reconciliation: does this table reproduce what the hub published? ----------
published_rows = [r for r in gate_rows if r.get("published")]
TOL = 2e-4          # the hub rounds evidence.dsr to 4 dp
residual = [{"strategy_id": r["strategy_id"],
             "n_trials": r["published"]["n_trials"],
             "published": r["published"]["dsr"],
             "recomputed": r["published"]["recomputed"],
             "delta": r["published"]["delta"],
             "n": r["n"]} for r in published_rows
            if abs(r["published"]["delta"]) > TOL]
RECONCILIATION = {
    "question": ("Does the gate table's per-row basis reproduce the DSR the hub publishes for the "
                 "same row (evidence.dsr at evidence.dsr_trials)?"),
    "rows_with_published_dsr": len(published_rows),
    "rows_reproduced": len(published_rows) - len(residual),
    "tolerance": TOL,
    "residual_rows": len(residual),
    "residual": sorted(residual, key=lambda x: x["delta"]),
    "reading": ("A residual is not a basis disagreement: the formula and the n agree, and the row's "
                "ledger moved after the published number was minted (most often a cost restatement "
                "that changed net_pct without restating evidence.dsr). The gate reads this table, "
                "which is computed from the ledger the hub currently publishes."),
}

GATE_BASIS = {
    "construction": "row-variance",
    "field": "rows_row_basis",
    "dsr_impl": DSR_IMPL,
    "trial_counts": list(GATE_TRIAL_COUNTS),
    "why": ("A promotion gate that judges a hub row must deflate at the dispersion the hub itself "
            "publishes for that row (evidence.dsr / evidence.dsr_sr0); otherwise the gate and the "
            "hub disagree on the same row by construction. 'rows' (cross-sectional) stays as the "
            "sensitivity surface the published pages cite; 'rows_row_basis' is what "
            "tools/pbo_dsr_policy.py reads."),
    "construction_text": ROW_VAR_BASIS["construction_text"],
    "source": "docs/strategies_hub.json:strategies[].evidence.trades",
}

# ---------------- power (unchanged: cross-sectional hurdle, Lo 2002 SE) ----------------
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
    "dsr_impl": DSR_IMPL,
    "bases": ["cross-sectional (sensitivity)",
              "row-variance (gate basis of record, mirrors the hub's evidence.dsr)"],
    "inputs": {
        "hub": "docs/strategies_hub.json",
        "hub_sha256": sha256_lf(_ARGS.hub),
        "trades": _cross_source,
        "trades_sha256": (sha256_lf(_ledger_path) if _ledger_present else None),
        "cross_sectional_source": _cross_source,
        "dispersion_measurement": "docs/dsr_dispersion_measurement.json",
        "dispersion_measurement_sha256": MEASUREMENT_SHA,
        "dispersion_measurement_sha256_is_advisory": True,
        "dispersion_measurement_pin": MEASUREMENT_PIN,
        "min_dated_trades": MIN_N,
        "min_row_basis_trades": _ARGS.min_row_n,
        "dsr_threshold": DSR_THRESHOLD,
        "dscr_threshold": DSR_THRESHOLD,
        "g": G,
    },
    "sd_cross_sectional": sd_cs,
    "strategies_evaluated": len(rows),
    "strategies_row_basis": len(gate_rows),
    "n_values": N_VALUES,
    "sr0_at_each_N": {str(N): sr0_map[N] for N in N_VALUES},
    "rows": rows,
    "survivors": survivors,
    "survivor_count_basis": SURVIVOR_BASIS,
    "rows_row_basis": gate_rows,
    "survivors_row_basis": survivors_row_basis,
    "row_variance": ROW_VAR_BASIS,
    "gate_basis": GATE_BASIS,
    "reconciliation": RECONCILIATION,
    "power": power,
}

# The gate's own required trial counts must be in the grid, or a claim could be judged against a
# number this file never computed.
_missing_gate_ns = [n for n in GATE_TRIAL_COUNTS if str(n) not in {str(x) for x in N_VALUES}]
if _missing_gate_ns:
    print("REFUSING TO WRITE: gate trial counts %s are not in n_values %s"
          % (_missing_gate_ns, N_VALUES))
    raise SystemExit(2)

if _ARGS.no_write:
    print("--no-write: guards passed; docs/dsr_sensitivity.json not rewritten")
else:
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    os.chmod(OUT, 0o644) if os.name != "nt" else None

# ---------------- summary table ----------------
def fmt(x):
    return f"{x:.4f}"

print("DSR sensitivity report")
print("  cross-sectional: %d rows with >= %d dated trades (%s)"
      % (len(rows), MIN_N, _cross_source))
print("  sd_cross_sectional (sample, ddof=1): %s" % fmt(sd_cs))
print("  per-row basis : %d rows with >= %d dated trades" % (len(gate_rows), _ARGS.min_row_n))
print("  SR0 per N (cross-sectional): "
      + ", ".join(f"N={N}: {fmt(sr0_map[N])}" for N in N_VALUES))
print()
print("Survivors (DSR >= 0.95):")
for N in N_VALUES:
    print("  N=%-6d cross-sectional=%-4d row-variance=%-4d"
          % (N, survivors[str(N)], survivors_row_basis[str(N)]))
print()
print("Reconciliation: %d/%d published evidence.dsr rows reproduced from the hub's own ledger "
      "(tol %g); %d residual"
      % (RECONCILIATION["rows_reproduced"], RECONCILIATION["rows_with_published_dsr"], TOL,
         RECONCILIATION["residual_rows"]))
for r in RECONCILIATION["residual"]:
    print("  residual %-28s N=%s published %.4f recomputed %.4f delta %+.4f"
          % (r["strategy_id"], r["n_trials"], r["published"], r["recomputed"], r["delta"]))
print()
print(("--no-write: nothing written" if _ARGS.no_write else "Wrote %s" % OUT))
