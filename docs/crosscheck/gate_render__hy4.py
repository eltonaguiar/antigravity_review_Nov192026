#!/usr/bin/env python3
"""Second-layer, fail-closed render gate for the action plan.

Layer 1 is tools/verify_action_plan.py, which regenerates
docs/action_status.json. CI can be bypassed by an admin merge, so this layer
re-reads the artifacts at render time and refuses to let a failing state be
published as a promoted strategy row.

Rules (every violation is an exit-1):
  * any P0 check in state FAIL;
  * T6 (DSR) or T8 (regime) in state FAIL while docs/strategies.json still
    marks any row CANDIDATE or PROVEN;
  * missing, unreadable or structurally invalid inputs (exit 2 also fails the
    workflow, since CI treats any nonzero exit as failure).

MANUAL is not a failure: the action-plan verifier uses the same convention.

    python tools/gate_render__hy4.py [--root ROOT] [--stamp]

--stamp writes docs/gate_stamp__hy4.json (pass AND fail runs carry the
explicit "pass" flag and exit code, so a stamp is never a bare pass token).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(HERE)

PROMOTED_STATUSES = {"CANDIDATE", "PROVEN"}
VALID_STATES = {"PASS", "FAIL", "MANUAL"}
# T6 = "DSR at honest N", T8 = "Regime gates" in docs/action_plan.json.
GATE_TASK_IDS = {"T6": "dsr", "T8": "regime"}
EXPLICIT_GATE_KINDS = {"dsr", "regime", "dsr/regime", "dsr+regime"}


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        raise ValueError("cannot load %s: %s" % (path, exc))


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def normalize_checks(status):
    checks = status.get("checks") if isinstance(status, dict) else None
    if not isinstance(checks, list) or not checks:
        raise ValueError("action status has no checks list")
    out, seen = [], set()
    for raw in checks:
        if not isinstance(raw, dict):
            raise ValueError("action status check is not an object")
        cid = str(raw.get("id") or raw.get("task") or raw.get("name") or "").strip().upper()
        if not cid:
            raise ValueError("action status check without id")
        if cid in seen:
            raise ValueError("duplicate check id: %s" % cid)
        seen.add(cid)
        state = str(raw.get("state") or "").strip().upper()
        if state not in VALID_STATES:
            raise ValueError("check %s has unknown state %r" % (cid, state))
        priority = str(raw.get("priority") or raw.get("pri") or "").strip().upper()
        kind = GATE_TASK_IDS.get(cid)
        explicit = str(raw.get("gate") or raw.get("gate_kind") or "").strip().lower()
        if explicit in EXPLICIT_GATE_KINDS:
            kind = "regime" if explicit == "regime" else "dsr"
        out.append({"id": cid, "priority": priority, "state": state,
                    "gate": kind, "evidence": raw.get("evidence")})
    if not any(c["priority"] == "P0" for c in out):
        raise ValueError("action status contains no P0 checks")
    return out


def threshold_snapshot(thresholds):
    if not isinstance(thresholds, dict):
        raise ValueError("gate_thresholds.json is not an object")
    dsr = thresholds.get("dsr") or {}
    value = dsr.get("threshold") if isinstance(dsr, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError("gate_thresholds.json dsr.threshold is missing or invalid")
    regime = thresholds.get("regime") if isinstance(thresholds.get("regime"), dict) else {}
    return {"schema": thresholds.get("schema"),
             "frozen_at": thresholds.get("frozen_at"),
             "dsr_threshold": value,
             "regime_status": regime.get("status"),
             "regime_promotion_rule": regime.get("promotion_rule"),
             "nonoverlap_floor": (thresholds.get("nonoverlap") or {}).get("floor")
             if isinstance(thresholds.get("nonoverlap"), dict) else None}


def evaluate(status, strategies, thresholds, sources):
    checks = normalize_checks(status)
    snap = threshold_snapshot(thresholds)
    p0_failures = [{"id": c["id"], "evidence": c["evidence"]}
                   for c in checks if c["priority"] == "P0" and c["state"] == "FAIL"]
    gate_failures = [{"id": c["id"], "gate": c["gate"]}
                     for c in checks if c["gate"] and c["state"] == "FAIL"]

    rows = strategies.get("rows") if isinstance(strategies, dict) else None
    if rows is None and isinstance(strategies, dict):
        rows = strategies.get("strategies")
    if not isinstance(rows, list) or not rows:
        raise ValueError("strategies.json has no rows list")
    promoted = [{"id": r.get("id"), "name": r.get("name"), "status": r.get("status")}
                for r in rows if isinstance(r, dict)
                and str(r.get("status") or "").strip().upper() in PROMOTED_STATUSES]

    violations = []
    for f in p0_failures:
        violations.append("P0 task %s is FAIL" % f["id"])
    for f in gate_failures:
        violations.append("%s gate task %s is FAIL" % (f["gate"], f["id"]))
    if gate_failures and promoted:
        sample = ", ".join(str(p["id"]) for p in promoted[:5])
        violations.append("render of %d CANDIDATE/PROVEN row(s) [%s] while the DSR/regime gate is FAIL"
                          % (len(promoted), sample))

    report = {
        "schema": "gate-render-stamp/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "pass": not violations,
        "violations": violations,
        "p0_failures": p0_failures,
        "gate_failures": gate_failures,
        "promoted_rows": promoted,
        "counts": {"checks": len(checks), "p0": sum(1 for c in checks if c["priority"] == "P0"),
                   "rows": len(rows), "promoted": len(promoted)},
        "thresholds": snap,
        "sources": sources,
    }
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=DEFAULT_ROOT, help="repository root (default: parent of tools/)")
    ap.add_argument("--status", default=None, help="override docs/action_status.json")
    ap.add_argument("--strategies", default=None, help="override docs/strategies.json")
    ap.add_argument("--thresholds", default=None, help="override docs/gate_thresholds.json")
    ap.add_argument("--stamp", action="store_true", help="write docs/gate_stamp__hy4.json")
    ap.add_argument("--stamp-path", default=None, help="override the stamp output path")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    paths = {
        "status": os.path.abspath(args.status or os.path.join(root, "docs", "action_status.json")),
        "strategies": os.path.abspath(args.strategies or os.path.join(root, "docs", "strategies.json")),
        "thresholds": os.path.abspath(args.thresholds or os.path.join(root, "docs", "gate_thresholds.json")),
        "stamp": os.path.abspath(args.stamp_path or os.path.join(root, "docs", "gate_stamp__hy4.json")),
    }
    try:
        status = load_json(paths["status"])
        strategies = load_json(paths["strategies"])
        thresholds = load_json(paths["thresholds"])
        sources = {"status": os.path.relpath(paths["status"], root),
                   "status_sha256": sha256_file(paths["status"]),
                   "strategies": os.path.relpath(paths["strategies"], root),
                   "strategies_sha256": sha256_file(paths["strategies"]),
                   "thresholds": os.path.relpath(paths["thresholds"], root)}
        report = evaluate(status, strategies, thresholds, sources)
    except (ValueError, OSError) as exc:
        print("RENDER GATE ERROR: %s" % exc, file=sys.stderr)
        return 2

    if args.stamp:
        try:
            parent = os.path.dirname(paths["stamp"])
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            with open(paths["stamp"], "w", encoding="utf-8", newline="\n") as fh:
                json.dump(report, fh, indent=1, sort_keys=True)
                fh.write("\n")
            print("render gate: stamp written to %s" % paths["stamp"])
        except OSError as exc:
            print("RENDER GATE ERROR: cannot write stamp: %s" % exc, file=sys.stderr)
            return 2

    if report["pass"]:
        print("RENDER GATE PASS: %d checks, %d rows, %d promoted" %
              (report["counts"]["checks"], report["counts"]["rows"], report["counts"]["promoted"]))
        return 0
    print("RENDER GATE FAIL", file=sys.stderr)
    for violation in report["violations"]:
        print(" - %s" % violation, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
