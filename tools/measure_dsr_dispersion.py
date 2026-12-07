#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Publish the measured cross-sectional dispersion of per-trade Sharpe.

Every published DSR survivor count depends on V, the dispersion of trial
Sharpes that sets the hurdle (SR0 = SD * bracket(N) under the cross-sectional
conventions).  This tool measures that dispersion from the trade ledgers and
writes docs/dsr_dispersion_measurement.json with full provenance, so a page can
cite a reproducible number instead of inventing or inheriting one.

Two denominators are measured, because they legitimately differ:

  canonical_ledger    docs/all_trades_canonical.json -- deduped, dated, one row
                      per (strategy, trade).  This is what
                      tools/build_dsr_sensitivity.py reads.
  tracked_flat_ledger docs/all_trades.json -- the flat export the hub ships
                      (includes rows the canonical book quarantines).

A count computed on one denominator is not comparable with a count computed on
the other; the measurement record names both and pages must cite which one they
used.

  SD  = sample standard deviation (ddof=1) of per-trade Sharpe across eligible
        rows, Sharpe = mean(net_pct) / stdev(net_pct)
  V   = SD^2
  row eligibility: >= MIN_TRADES dated trades with a net_pct, stdev > 0

A third, construction-different measurement is published for the row-variance
convention (each row's own skew/kurt/n sets its variance):

  canonical_row_variance_median
        V_row = (1 - skew*sr + (kurt-1)/4*sr^2) / (n-1) per eligible row;
        the entry records the MEDIAN V_row (sd = sqrt(median V_row)) because the
        convention itself has no single shared variance.  A page quoting a
        row-variance survivor count cites this entry and says "median".

Usage:
  python tools/measure_dsr_dispersion.py            # write the artifact
  python tools/measure_dsr_dispersion.py --check    # exit 1 if drift, 2 if input missing
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import statistics
import sys
from datetime import datetime, timezone

MIN_TRADES = 30
OUT_PATH = "docs/dsr_dispersion_measurement.json"
CONSTRUCTION = "cross-sectional"
CONSTRUCTION_TEXT = ("SR0(N) = SD_cs * [(1 - g) * PhiInv(1 - 1/N) + g * PhiInv(1 - 1/(N*e))], "
                     "g = 0.5772156649; DSR = Phi((sr - SR0) * sqrt(n - 1) / denom), "
                     "denom = sqrt(1 - skew*sr + (kurt - 1)/4 * sr^2)")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def per_trade_sharpe(path, require_dates):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    trades = doc["trades"] if isinstance(doc, dict) else doc
    per = collections.defaultdict(list)
    skipped_undated = 0
    for t in trades:
        if require_dates and not (t.get("entry_ts") and t.get("exit_ts")):
            skipped_undated += 1
            continue
        v = t.get("net_pct")
        if v is None:
            continue
        per[t.get("strategy_id")].append(float(v))
    srs = {}
    for sid, vals in per.items():
        if len(vals) < MIN_TRADES or len(vals) < 2:
            continue
        sd = statistics.stdev(vals)
        if sd <= 0:
            continue
        srs[sid] = statistics.mean(vals) / sd
    return srs, len(trades), skipped_undated


def row_variance_median(path):
    """Median per-row variance V_row under the row-variance (own skew/kurt/n) convention.

    V_row = (1 - skew*sr + (kurt-1)/4 * sr^2) / (n-1) with n, sr, skew and kurt
    computed from the row's own dated net_pct values.  The convention has no single
    shared variance, so the median is published as the representative scale and the
    row count is published with it.
    """
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    trades = doc["trades"] if isinstance(doc, dict) else doc
    per = collections.defaultdict(list)
    skipped_undated = 0
    for t in trades:
        if not (t.get("entry_ts") and t.get("exit_ts")):
            skipped_undated += 1
            continue
        v = t.get("net_pct")
        if v is None:
            continue
        per[t.get("strategy_id")].append(float(v))
    vs = []
    for sid, vals in per.items():
        n = len(vals)
        if n < MIN_TRADES or n < 2:
            continue
        sd = statistics.stdev(vals)
        if sd <= 0:
            continue
        m = statistics.mean(vals)
        sr = m / sd
        z = [(v - m) / sd for v in vals]
        skew = sum(x ** 3 for x in z) / n
        kurt = sum(x ** 4 for x in z) / n
        vs.append(max(1e-12, (1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr) / (n - 1)))
    if len(vs) < 2:
        raise SystemExit("measure_dsr_dispersion: %s has %d row variances; need >= 2" % (path, len(vs)))
    med = statistics.median(vs)
    return {
        "label": "canonical_row_variance_median (row-variance convention; median per-row V)",
        "inputs": {
            "path": os.path.relpath(path, REPO).replace("\\", "/"),
            "sha256": sha256_file(path),
            "bytes": os.path.getsize(path),
            "trades": len(trades),
            "undated_trades_skipped": skipped_undated,
        },
        "row_rule": "strategy rows with >= %d dated trades and stdev(net_pct) > 0" % MIN_TRADES,
        "rows_eligible": len(vs),
        "sharpe_definition": "mean(net_pct) / stdev(net_pct) per strategy row (per trade, not annualised)",
        "construction": "row-variance",
        "construction_text": ("V_row = (1 - skew*sr + (kurt-1)/4 * sr^2) / (n-1); "
                              "SR0(N) = sqrt(V_row) * bracket(N); the entry is the median V_row"),
        "v": med,
        "sd": med ** 0.5,
        "v_definition": "median of the per-row variances V_row over the eligible rows",
    }


def measure(path, require_dates, label):
    srs, n_trades, skipped = per_trade_sharpe(path, require_dates)
    vals = list(srs.values())
    if len(vals) < 2:
        raise SystemExit("measure_dsr_dispersion: %s has %d eligible rows; need >= 2" % (path, len(vals)))
    sd = statistics.stdev(vals)
    return {
        "label": label,
        "inputs": {
            "path": os.path.relpath(path, REPO).replace("\\", "/"),
            "sha256": sha256_file(path),
            "bytes": os.path.getsize(path),
            "trades": n_trades,
            "undated_trades_skipped": skipped,
        },
        "row_rule": "strategy rows with >= %d dated trades and stdev(net_pct) > 0" % MIN_TRADES,
        "rows_eligible": len(vals),
        "sharpe_definition": "mean(net_pct) / stdev(net_pct) per strategy row (per trade, not annualised)",
        "sd": sd,
        "v": sd * sd,
        "sr_min": min(vals),
        "sr_max": max(vals),
        "sr_median": statistics.median(vals),
    }


def build():
    measurements, missing = {}, []
    for key, rel, dates, label in (
        ("canonical_ledger", "docs/all_trades_canonical.json", True,
         "canonical_ledger (deduped, dated)"),
        ("tracked_flat_ledger", "docs/all_trades.json", False,
         "tracked_flat_ledger (flat export, includes quarantined rows)"),
    ):
        path = os.path.join(REPO, rel)
        if not os.path.exists(path):
            # docs/all_trades_canonical.json is gitignored (derived, 29 MB): a fresh CI
            # checkout has the tracked export only. Record the gap, do not fail the run.
            missing.append({"key": key, "path": rel,
                            "reason": "input absent (derived artifact; regenerate with tools/canonicalize_ledger.py)"})
            continue
        measurements[key] = measure(path, dates, label)
    canon = os.path.join(REPO, "docs/all_trades_canonical.json")
    if os.path.exists(canon):
        measurements["canonical_row_variance_median"] = row_variance_median(canon)
    return {
        "schema": "dsr-dispersion-measurement/v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "tools/measure_dsr_dispersion.py",
        "purpose": ("Reproducible measurement of V, the dispersion of trial Sharpes that sets the "
                    "deflated-Sharpe hurdle. A survivor count is only comparable across seats when "
                    "published with this dispersion (see docs/DSR_PBO_CONTRACT.md, Disclosure)."),
        "construction": CONSTRUCTION,
        "construction_text": CONSTRUCTION_TEXT,
        "min_trades": MIN_TRADES,
        "measurements": measurements,
        "missing_inputs": missing,
        "recommended": "canonical_ledger",
        "note": ("The two denominators differ by the rows the canonical book quarantines, and V moves "
                 "with them: V is not a constant of nature, it is a measurement of a named row set. "
                 "Quote the measurement you used, with its row count."),
    }


def canonical(obj):
    import copy
    o = copy.deepcopy(obj)
    o.pop("generated_at", None)
    for m in (o.get("measurements") or {}).values():
        m.get("inputs", {}).pop("bytes", None)
    return o


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    global REPO
    REPO = os.path.abspath(args.repo)
    if not os.path.exists(os.path.join(REPO, "docs/all_trades.json")):
        print("measure_dsr_dispersion: missing docs/all_trades.json (the tracked ledger) - "
              "cannot measure any dispersion")
        return 2
    art = build()
    out = os.path.join(REPO, OUT_PATH)
    if args.check:
        if not os.path.exists(out):
            print("measure_dsr_dispersion: %s is missing - regenerate it" % OUT_PATH)
            return 1
        disk = json.load(open(out, encoding="utf-8"))
        drift = []
        for k, m in art["measurements"].items():
            d = (disk.get("measurements") or {}).get(k) or {}
            if (d.get("inputs") or {}).get("sha256") != (m.get("inputs") or {}).get("sha256"):
                drift.append("%s: input sha changed (rows %s -> %s, sd %s -> %s)"
                             % (k, d.get("rows_eligible"), m["rows_eligible"], d.get("sd"), m["sd"]))
        for mi in art["missing_inputs"]:
            if (disk.get("measurements") or {}).get(mi["key"]):
                print("measure_dsr_dispersion: note - %s not re-checked (%s)" % (mi["key"], mi["reason"]))
        if drift:
            print("measure_dsr_dispersion: DRIFT - %s no longer matches the ledgers:" % OUT_PATH)
            for d in drift:
                print("  " + d)
            print("  regenerate deliberately: python tools/measure_dsr_dispersion.py")
            return 1
        print("measure_dsr_dispersion: OK - %s matches the ledgers" % OUT_PATH)
        return 0
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh, indent=2)
        fh.write("\n")
    for k, m in art["measurements"].items():
        print("  %-22s rows=%d  SD=%.6f  V=%.6f" % (k, m["rows_eligible"], m["sd"], m["v"]))
    print("wrote %s" % OUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
