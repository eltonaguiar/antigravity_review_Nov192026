#!/usr/bin/env python3
"""Acceptance cases for tools/gate_render.py, run against fixture files.

Rule 4 (price identity) is judged against the fixture's OWN advertised rows and the
price-identity artifact beside the fixture -- never the repo's docs/ hub or artifact.
The cases pin the pass path (advertised row rated PASS -> exit 0) and every
fail-closed branch: UNEVALUABLE, PRICE_INCONSISTENT, unrated, and no artifact.
"""
from __future__ import annotations
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GATE = os.path.join(ROOT, "tools", "gate_render.py")

BASE_STATUS = {"generated_at": "2026-12-06T00:00:00Z", "summary": {"pass": 1, "fail": 0},
               "checks": [{"id": "T2", "priority": "P0", "state": "PASS", "evidence": "ok"}]}
THR = {"frozen_at": "2026-12-06T00:00:00Z", "dsr": {"threshold": 0.95}}
DSR = {"rows": [{"strategy_id": "S1", "dsr_at_each_N": {"296": 0.10}}]}


def write(d, **files):
    paths = {}
    for name, obj in files.items():
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
        paths[name] = p
    return paths


def run(paths, explicit_artifact=False):
    cmd = [sys.executable, GATE, "--status", paths["status.json"],
           "--thresholds", paths["thresholds.json"], "--strategies", paths["strategies.json"],
           "--dsr", paths["dsr.json"]]
    if explicit_artifact:
        cmd += ["--price-identity", paths["price_identity_gate.json"]]
    return subprocess.run(cmd, capture_output=True, text=True)


def case(status, strategies, price_identity=None, want_rc=0, want_text=(), explicit_artifact=False):
    """Run one fixture; pass when the exit code matches and every want_text appears."""
    with tempfile.TemporaryDirectory() as d:
        files = {"status.json": status, "thresholds.json": THR,
                 "strategies.json": strategies, "dsr.json": DSR}
        if price_identity is not None:
            files["price_identity_gate.json"] = price_identity
        paths = write(d, **files)
        r = run(paths, explicit_artifact=explicit_artifact)
        text = r.stdout + r.stderr
        ok = r.returncode == want_rc and all(s in text for s in want_text)
        return ok, text


def rating(status, **extra):
    return {"rows": {"S1": dict({"status": status}, **extra)}}


def cases():
    clean = {"rows": [{"id": "S1", "status": "ELIMINATED"}]}
    advertised = {"rows": [{"id": "S1", "status": "GATE"}]}
    bad = json.loads(json.dumps(BASE_STATUS))
    bad["checks"].append({"id": "T1", "priority": "P0", "state": "FAIL", "evidence": "registry empty"})
    lying = {"rows": [{"id": "S9", "status": "CANDIDATE"}]}
    # PC-03 is rated UNEVALUABLE by the repo's docs/price_identity_gate.json. A fixture that
    # advertises it and rates it PASS must come back CLEAN, which is only possible if the
    # fixture artifact is what got read.
    repo_row = {"rows": [{"id": "PC-03", "status": "GATE"}]}
    repo_row_pass = {"rows": {"PC-03": {"status": "PASS"}}}
    return [
        # no advertised row: rule 4 must stay out of the way; a clean fixture is CLEAN
        ("clean status exits 0", case(BASE_STATUS, clean)),
        # advertised row rated PASS by the fixture artifact (sibling default path)
        ("advertised row rated PASS exits 0",
         case(BASE_STATUS, advertised, rating("PASS"), 0, ("judged 1 advertised row",))),
        # the fixture's rating wins over the repo artifact's rating for the same row id
        ("fixture rating overrides repo rating for PC-03",
         case(BASE_STATUS, repo_row, repo_row_pass, 0)),
        ("P0 FAIL exits 1", case(bad, clean, None, 1)),
        # rule 3 still blocks an unsupported CANDIDATE
        ("unsupported CANDIDATE exits 1", case(BASE_STATUS, lying, None, 1)),
        # fail closed: UNEVALUABLE is not a pass
        ("advertised row UNEVALUABLE exits 1",
         case(BASE_STATUS, advertised, rating("UNEVALUABLE"), 1, ("S1 (GATE)", "UNEVALUABLE"))),
        ("advertised row PRICE_INCONSISTENT exits 1",
         case(BASE_STATUS, advertised, rating("PRICE_INCONSISTENT", share_pct=12.5), 1,
              ("S1 (GATE)", "PRICE_INCONSISTENT"), explicit_artifact=True)),
        # fail closed: an artifact that does not cover the advertised row is not a pass
        ("advertised row unrated exits 1",
         case(BASE_STATUS, advertised, {"rows": {}}, 1, ("no rating",))),
        # fail closed: no artifact beside the fixture -- and it must NOT fall back to the repo's
        ("advertised row with no artifact exits 1",
         case(BASE_STATUS, repo_row, None, 1, ("artifact missing",))),
    ]


if __name__ == "__main__":
    ok = True
    for name, (passed, text) in cases():
        print("%-48s %s" % (name, "PASS" if passed else "FAIL"))
        if not passed:
            for line in text.strip().splitlines()[-12:]:
                print("    " + line)
        ok = ok and passed
    sys.exit(0 if ok else 1)
