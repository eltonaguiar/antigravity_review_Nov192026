#!/usr/bin/env python3
"""Three acceptance cases for tools/gate_render.py, run against fixture files."""
from __future__ import annotations
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GATE = os.path.join(ROOT, "tools", "gate_render.py")

def write(d, **files):
    paths = {}
    for name, obj in files.items():
        p = os.path.join(d, name)
        json.dump(obj, open(p, "w", encoding="utf-8"))
        paths[name] = p
    return paths

def run(paths):
    cmd = [sys.executable, GATE, "--status", paths["status.json"],
           "--thresholds", paths["thresholds.json"], "--strategies", paths["strategies.json"],
           "--dsr", paths["dsr.json"]]
    return subprocess.run(cmd, capture_output=True, text=True).returncode

def case():
    base_status = {"generated_at": "2026-12-06T00:00:00Z", "summary": {"pass": 1, "fail": 0},
                   "checks": [{"id": "T2", "priority": "P0", "state": "PASS", "evidence": "ok"}]}
    thr = {"frozen_at": "2026-12-06T00:00:00Z", "dsr": {"threshold": 0.95}}
    clean_strat = {"rows": [{"id": "S1", "status": "ELIMINATED"}]}
    dsr = {"rows": [{"strategy_id": "S1", "dsr_at_each_N": {"296": 0.10}}]}
    results = []

    with tempfile.TemporaryDirectory() as d:
        p = write(d, **{"status.json": base_status, "thresholds.json": thr,
                        "strategies.json": clean_strat, "dsr.json": dsr})
        results.append(("clean status exits 0", run(p) == 0))

    with tempfile.TemporaryDirectory() as d:
        bad = json.loads(json.dumps(base_status))
        bad["checks"].append({"id": "T1", "priority": "P0", "state": "FAIL", "evidence": "registry empty"})
        p = write(d, **{"status.json": bad, "thresholds.json": thr,
                        "strategies.json": clean_strat, "dsr.json": dsr})
        results.append(("P0 FAIL exits 1", run(p) == 1))

    with tempfile.TemporaryDirectory() as d:
        lying = {"rows": [{"id": "S9", "status": "CANDIDATE"}]}
        p = write(d, **{"status.json": base_status, "thresholds.json": thr,
                        "strategies.json": lying, "dsr.json": dsr})
        results.append(("unsupported CANDIDATE exits 1", run(p) == 1))
    return results

if __name__ == "__main__":
    ok = True
    for name, passed in case():
        print("%-34s %s" % (name, "PASS" if passed else "FAIL"))
        ok = ok and passed
    sys.exit(0 if ok else 1)
