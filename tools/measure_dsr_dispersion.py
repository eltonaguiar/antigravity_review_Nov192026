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

A fourth measurement covers the hurdle that the hub actually PUBLISHED per row.
docs/dsr_cluster_neff.json keeps each row's evidence.dsr_sr0 and re-derives the
variance the hurdle was built with, V_row = (sr0_row / bracket(N))^2:

  pooled_cluster_hurdle
        V = SD_cs^2 where SD_cs is the cross-sectional sd of the CLUSTERED
        per-trade Sharpe across the same hub rows (the "same convention for every
        row" sensitivity that docs/dsr_cluster_neff.html publishes one count for).

  published_sr0_backsolved
        median V_row across the hub rows that carry a published sr0, at that
        row's published N.  This is a DIFFERENT V_row definition on a different
        row set from canonical_row_variance_median (own skew/kurt/n, canonical
        ledger rows, N=296), so the two medians are not required to agree and
        neither is "the" dispersion -- quote the entry, its row count and its N.

The artifact goes stale on its own: the tracked ledger gains trades continuously
(the 2026-12-08 regression reproduced in ~1 hour), so a human has to remember to
re-write it and a CI checkout cannot measure the gitignored canonical ledger at
all.  --couple is the CI-viable control: it asks git, not the data, whether the
commit that moved docs/all_trades.json also re-wrote this artifact.

Usage:
  python tools/measure_dsr_dispersion.py            # write the artifact
  python tools/measure_dsr_dispersion.py --check    # exit 1 if drift, 2 if input missing
  python tools/measure_dsr_dispersion.py --couple --base origin/main
                                                    # exit 1 if the diff moved the tracked
                                                    # ledger without regenerating this file
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import math
import shutil
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from statistics import NormalDist

MIN_TRADES = 30
OUT_PATH = "docs/dsr_dispersion_measurement.json"
LEDGER = "docs/all_trades.json"
CONSTRUCTION = "cross-sectional"
CLUSTER_PATH = "docs/dsr_cluster_neff.json"
G = 0.5772156649015329   # Euler-Mascheroni, the E[max] weight
_NORM = NormalDist()
CONSTRUCTION_TEXT = ("SR0(N) = SD_cs * [(1 - g) * PhiInv(1 - 1/N) + g * PhiInv(1 - 1/(N*e))], "
                     "g = 0.5772156649; DSR = Phi((sr - SR0) * sqrt(n - 1) / denom), "
                     "denom = sqrt(1 - skew*sr + (kurt - 1)/4 * sr^2)")


def normalized_bytes(path):
    """The file's content with line endings normalised to LF.

    The ledgers are stored with LF in git, but a Windows checkout with
    core.autocrlf=true materialises CRLF.  Hashing the raw working-tree bytes
    would bake a platform-specific sha into the artifact and make --check report
    drift on the other platform for a file whose content never changed (this is
    how the 2026-12-08 CI run flagged dsr_cluster_neff.json: same sd, different
    sha).  Fingerprint the normalised content instead, so the recorded input sha
    is the sha of the bytes git ships and both platforms agree.
    """
    with open(path, "rb") as fh:
        return fh.read().replace(b"\r\n", b"\n")


def sha256_file(path):
    return hashlib.sha256(normalized_bytes(path)).hexdigest()


def byte_count(path):
    return len(normalized_bytes(path))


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
            "bytes": byte_count(path),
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
            "bytes": byte_count(path),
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


def bracket(n_trials):
    """E[max Z_N] scale factor: (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))."""
    return (1.0 - G) * _NORM.inv_cdf(1.0 - 1.0 / n_trials) + G * _NORM.inv_cdf(1.0 - 1.0 / (n_trials * math.e))


def published_sr0_backsolved(path):
    """Median V_row recovered from each row's PUBLISHED hurdle sr0.

    docs/dsr_cluster_neff.json keeps each hub row's evidence.dsr_sr0 and its
    evidence.dsr_trials.  Because SR0 = sqrt(V_row) * bracket(N), the variance the
    published hurdle was built with is V_row = (sr0 / bracket(N))^2.  The median of
    those per-row variances is the dispersion a page is citing when it reuses the
    published sr0s instead of re-deriving one shared hurdle.
    """
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    rows = doc.get("rows") or []
    vs, trials = [], set()
    for r in rows:
        sr0, n = r.get("dsr_sr0"), r.get("dsr_trials")
        if sr0 is None or not n:
            continue
        trials.add(int(n))
        vs.append((float(sr0) / bracket(int(n))) ** 2)
    if len(vs) < 2:
        raise SystemExit("measure_dsr_dispersion: %s has %d rows with a published sr0; need >= 2"
                         % (path, len(vs)))
    med = statistics.median(vs)
    return {
        "label": "published_sr0_backsolved (median V_row back-solved from each row's published hurdle)",
        "inputs": {
            "path": os.path.relpath(path, REPO).replace("\\", "/"),
            "sha256": sha256_file(path),
            "bytes": byte_count(path),
            "rows": len(rows),
            "row_artifact_of": "docs/strategies_hub.json (evidence.dsr / .dsr_sr0 / .dsr_trials)",
        },
        "row_rule": ("hub rows carrying evidence.dsr_sr0 AND evidence.dsr_trials "
                     "(the rows the cluster-neff page evaluates)"),
        "rows_eligible": len(vs),
        "construction": "row-variance",
        "construction_text": ("V_row = (sr0_row / bracket(N))^2, SR0 = sqrt(V_row) * bracket(N), "
                              "bracket(N) = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e)); the entry is "
                              "the median V_row"),
        "n": sorted(trials),
        "v": med,
        "sd": med ** 0.5,
        "v_definition": ("median of the per-row V_row back-solved from each row's published sr0; "
                         "NOT a cross-sectional spread of trial Sharpes and NOT the "
                         "own-skew/kurt/n row variance published as canonical_row_variance_median"),
    }


def pooled_cluster_hurdle(path):
    """Cross-sectional sd of the clustered per-trade Sharpe (the pooled-hurdle variant).

    docs/dsr_cluster_neff.json records sr_cluster_per_trade per row; the page's
    sensitivity count re-derives ONE hurdle for every row from their spread.
    """
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    rows = doc.get("rows") or []
    vals = [float(r["sr_cluster_per_trade"]) for r in rows if r.get("sr_cluster_per_trade") is not None]
    if len(vals) < 2:
        raise SystemExit("measure_dsr_dispersion: %s has %d rows with sr_cluster_per_trade; need >= 2"
                         % (path, len(vals)))
    sd = statistics.stdev(vals)
    return {
        "label": "pooled_cluster_hurdle (one hurdle re-derived from the clustered per-trade Sharpe spread)",
        "inputs": {
            "path": os.path.relpath(path, REPO).replace("\\", "/"),
            "sha256": sha256_file(path),
            "bytes": byte_count(path),
            "rows": len(rows),
            "row_artifact_of": "docs/strategies_hub.json (entry-month clustered per-trade Sharpe)",
        },
        "row_rule": "hub rows with a clustered per-trade Sharpe (>= %d dated trades, >= 2 entry months)" % MIN_TRADES,
        "rows_eligible": len(vals),
        "construction": "cross-sectional",
        "construction_text": ("SR0(N) = SD_cs * bracket(N) for every row, SD_cs = cross-sectional sd of the "
                              "clustered per-trade Sharpe; bracket(N) = (1-g)*PhiInv(1-1/N) + "
                              "g*PhiInv(1-1/(N*e))"),
        "n": sorted({int(r["dsr_trials"]) for r in rows if r.get("dsr_trials")}) or None,
        "v": sd * sd,
        "sd": sd,
        "v_definition": ("V = SD_cs^2, the square of the cross-sectional sd of the clustered per-trade "
                         "Sharpe across the evaluated rows"),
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
    cluster = os.path.join(REPO, CLUSTER_PATH)
    if os.path.exists(cluster):
        measurements["published_sr0_backsolved"] = published_sr0_backsolved(cluster)
        measurements["pooled_cluster_hurdle"] = pooled_cluster_hurdle(cluster)
    else:
        missing.append({"key": "published_sr0_backsolved", "path": CLUSTER_PATH,
                        "reason": "input absent (regenerate with tools/build_dsr_cluster_neff.py)"})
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


def git_exe():
    """The git binary. CI resolves it from PATH; a Windows checkout may need the
    Program Files path when only MSYS' blocked shim is on PATH."""
    return os.environ.get("GIT_EXECUTABLE") or shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"


def _git(args, root):
    proc = subprocess.run([git_exe()] + args, cwd=root, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def changed_paths(base, root):
    """(paths changed, comparison commit, how) for --couple.

    Merge-base semantics first. The tracked ledger gains trades hourly, so on a
    pull_request checkout a plain two-dot diff against a moving base branch would
    attribute main's ledger commits to every open PR. Against the merge base the
    diff is the work THIS branch did.

    This repository's main, however, is a sequence of snapshot commits with no
    common ancestor (a force-pushed mirror), so merge-base legitimately fails
    there; the fallback is a tree diff of base vs HEAD, which is still a true
    answer to "did this publish change the ledger". It cannot manufacture a
    false positive from a base-side ledger move, because the drift test below
    compares the HEAD ledger against what HEAD's measurement records: a branch
    that did not touch either artifact still passes even when main moved both.
    """
    rc, out, err = _git(["rev-parse", "--verify", base + "^{commit}"], root)
    if rc != 0 or not out.strip():
        raise SystemExit("cannot resolve base %r (%s)"
                         % (base, err.strip()[:200] or "git rev-parse failed"))
    base_sha = out.strip()
    rc, out, err = _git(["merge-base", base_sha, "HEAD"], root)
    if rc == 0 and out.strip():
        compare, how = out.strip().splitlines()[0], "merge base"
    else:
        compare, how = base_sha, "tree diff (no merge base: snapshot history)"
    rc, out, err = _git(["diff", "--name-only", compare, "HEAD"], root)
    if rc != 0:
        raise SystemExit("git diff %s..HEAD failed (%s)" % (compare[:12], err.strip()[:200]))
    return {line.strip() for line in out.splitlines() if line.strip()}, compare, how


def _sd(value):
    """Shortest round-trip form (repr), so a failure quotes exactly the value the
    artifact carries (0.1734994090294762), not 17-significant-digit noise."""
    try:
        return repr(float(value))
    except (TypeError, ValueError):
        return repr(value)


def couple(base, root):
    """Fail the commit that moves the tracked ledger without re-measuring it.

    CI cannot *measure* the canonical ledger (gitignored, absent from a checkout),
    but it can see whether the tracked flat ledger moved in this commit. That is
    the whole question: does the disclosure publish the dispersion of the rows
    this commit ships? A stale measurement is not detected by check_dsr_pins.py -
    that check only proves the pin still cites the measurement on disk, i.e. that
    the disclosure is self-consistent, not that the measurement matches the
    ledger.

    Returns 0 = coupled, 1 = drift (named, with both sd values), 2 = cannot evaluate.
    A measurement-only change is allowed (a tool fix needs no ledger delta), and a
    commit that touches neither artifact is untouched.
    """
    try:
        changed, compare, how = changed_paths(base, root)
    except SystemExit as exc:
        print("measure_dsr_dispersion: COULD NOT EVALUATE - %s" % exc)
        return 2

    ledger_changed = LEDGER in changed
    measurement_changed = OUT_PATH in changed
    print("dispersion coupling: HEAD vs %s (%s %s)" % (base, how, compare[:12]))
    print("  %-38s %s" % (LEDGER, "CHANGED" if ledger_changed else "unchanged"))
    print("  %-38s %s" % (OUT_PATH, "CHANGED" if measurement_changed else "unchanged"))
    if not ledger_changed:
        print("  OK - the tracked ledger did not move, so no new dispersion was published"
              "%s" % (" (measurement-only regeneration is allowed)" if measurement_changed else ""))
        return 0

    ledger_path = os.path.join(root, LEDGER)
    if not os.path.exists(ledger_path):
        print("  COULD NOT EVALUATE - %s changed but is not in this checkout" % LEDGER)
        return 2
    try:
        now = measure(ledger_path, False, "tracked_flat_ledger")
    except SystemExit as exc:
        print("  COULD NOT EVALUATE - %s" % exc)
        return 2

    meas_path = os.path.join(root, OUT_PATH)
    if not os.path.exists(meas_path):
        print("  FAIL - %s changed and %s is missing, so the new dispersion is unpublished:" % (LEDGER, OUT_PATH))
        print("    published tracked_flat_ledger sd: absent")
        print("    the ledger now implies           : %s (%d trades, input %s)"
              % (_sd(now["sd"]), now["inputs"]["trades"], now["inputs"]["sha256"][:12]))
        print("  regenerate the measurement in the SAME commit: python tools/measure_dsr_dispersion.py")
        return 1
    with open(meas_path, encoding="utf-8") as fh:
        recorded = ((json.load(fh).get("measurements") or {}).get("tracked_flat_ledger") or {})
    rec_sd = recorded.get("sd")
    rec_sha = (recorded.get("inputs") or {}).get("sha256")
    rec_trades = (recorded.get("inputs") or {}).get("trades")

    if rec_sha == now["inputs"]["sha256"]:
        try:
            same_sd = abs(float(rec_sd) - float(now["sd"])) <= 1e-12 * max(abs(float(now["sd"])), 1e-12)
        except (TypeError, ValueError):
            same_sd = False
    else:
        same_sd = False

    if rec_sha is not None and same_sd:
        print("  OK - %s already describes the new ledger (sd %s, %s trades)"
              % (OUT_PATH, _sd(now["sd"]), now["inputs"]["trades"]))
        return 0

    print("  FAIL - %s changed but %s does not describe the new ledger:" % (LEDGER, OUT_PATH))
    print("    published tracked_flat_ledger sd: %s (%s trades, input %s)"
          % (_sd(rec_sd), rec_trades, str(rec_sha)[:12] if rec_sha else "absent"))
    print("    the ledger now implies           : %s (%d trades, input %s)"
          % (_sd(now["sd"]), now["inputs"]["trades"], now["inputs"]["sha256"][:12]))
    print("  regenerate the measurement in the SAME commit: python tools/measure_dsr_dispersion.py")
    print("  (do not hand-edit sd: the ledger, not the printed number, is the source)")
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--couple", action="store_true",
                    help="fail when this diff moves the tracked ledger without re-writing the "
                         "measurement (needs --base)")
    ap.add_argument("--base", default=None,
                    help="git ref the diff is taken against for --couple: the PR base SHA, the "
                         "pre-push SHA, or a branch (e.g. origin/main); merge-base when one "
                         "exists, tree diff otherwise")
    args = ap.parse_args(argv)
    global REPO
    REPO = os.path.abspath(args.repo)
    if args.couple:
        if not args.base:
            print("measure_dsr_dispersion: --couple needs --base REF (e.g. --base origin/main)")
            return 2
        return couple(args.base, REPO)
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
