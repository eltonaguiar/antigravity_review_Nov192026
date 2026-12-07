#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acceptance tests for tools/dispersion_gate__e6a1.py (E6).

Run:  python tests/test_dispersion_gate__e6a1.py
Prints one PASS/FAIL line per case and exits 1 if any case fails.
"""

from __future__ import annotations
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
MODULE = os.path.join(TOOLS, "dispersion_gate__e6a1.py")

sys.path.insert(0, TOOLS)
from dispersion_gate__e6a1 import check, publish_guard, EXIT_BLOCKED

RESULTS = []


def record(name, passed):
    RESULTS.append((name, passed))
    print("%-58s %s" % (name, "PASS" if passed else "FAIL"))


def run_guard(sd_used, sd_measured, tol=0.25):
    """Run publish_guard in a subprocess; return (returncode, stdout)."""
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from dispersion_gate__e6a1 import publish_guard; "
        "publish_guard(%r, %r, tol=%r)"
        % (TOOLS, sd_used, sd_measured, tol)
    )
    p = subprocess.run([sys.executable, "-c", code],
                       capture_output=True, text=True)
    return p.returncode, p.stdout


def case_exact_match_passes():
    sd = 0.166585783827532
    ok, ratio = check(sd, sd)
    record("exact match: check returns ok, ratio=1.0",
           ok and abs(ratio - 1.0) < 1e-12)
    rc, out = run_guard(sd, sd)
    record("exact match: publish_guard exits 0", rc == 0)


def case_4x_mismatch_blocks():
    rc, out = run_guard(0.042, 0.179)
    record("4x mismatch (0.042 vs 0.179): exit code 2",
           rc == EXIT_BLOCKED)
    record("4x mismatch: prints sd_used 0.042", "0.042" in out)
    record("4x mismatch: prints sd_measured 0.179", "0.179" in out)
    ok, ratio = check(0.042, 0.179)
    record("4x mismatch: check reports not ok", not ok)


def case_20pct_mismatch_passes():
    ok, ratio = check(0.12, 0.10)   # ratio 1.2 -> |0.2| <= 0.25
    record("20% mismatch (ratio 1.2): check passes",
           ok and abs(ratio - 1.2) < 1e-12)
    ok, ratio = check(0.08, 0.10)   # ratio 0.8 -> |0.2| <= 0.25
    record("20% mismatch (ratio 0.8): check passes",
           ok and abs(ratio - 0.8) < 1e-12)
    rc, _ = run_guard(0.12, 0.10)
    record("20% mismatch: publish_guard exits 0", rc == 0)


def case_40pct_mismatch_blocks():
    ok, ratio = check(0.06, 0.10)   # ratio 0.6 -> |0.4| > 0.25
    record("40% mismatch (ratio 0.6): check blocks",
           (not ok) and abs(ratio - 0.6) < 1e-12)
    rc, _ = run_guard(0.06, 0.10)
    record("40% mismatch: publish_guard exit code 2",
           rc == EXIT_BLOCKED)


def main():
    case_exact_match_passes()
    case_4x_mismatch_blocks()
    case_20pct_mismatch_passes()
    case_40pct_mismatch_blocks()
    failed = [name for name, ok in RESULTS if not ok]
    print()
    print("TOTAL %d  PASS %d  FAIL %d"
          % (len(RESULTS), len(RESULTS) - len(failed), len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
