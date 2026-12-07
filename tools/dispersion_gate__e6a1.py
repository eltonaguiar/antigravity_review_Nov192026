#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dispersion sanity gate for DSR publication (enhancement E6).

Compares the cross-sectional SD actually used to compute SR0 (``sd_used``)
against an independently measured cross-sectional SD (``sd_measured``).

    ratio = sd_used / sd_measured

The gate passes when |ratio - 1| <= tol (default 0.25).  publish_guard()
prints both values and raises SystemExit(2) when the gate fails, so a
caller (e.g. build_dsr_sensitivity.py) can refuse to publish.

Nonce: e6a1.
"""

from __future__ import annotations

DEFAULT_TOL = 0.25
EXIT_BLOCKED = 2


def check(sd_used, sd_measured, tol=DEFAULT_TOL):
    """Return (ok, ratio) for the dispersion gate.

    ok is True iff |sd_used/sd_measured - 1| <= tol.  A zero
    sd_measured is undefined for the ratio and raises ValueError.
    """
    if sd_measured == 0:
        raise ValueError("sd_measured must be non-zero")
    ratio = sd_used / sd_measured
    ok = abs(ratio - 1.0) <= tol
    return ok, ratio


def publish_guard(sd_used, sd_measured, tol=DEFAULT_TOL):
    """Print the two SD values and block with SystemExit(2) when out of tol.

    Returns (ok, ratio) when the gate passes.
    """
    ok, ratio = check(sd_used, sd_measured, tol=tol)
    print("dispersion gate: sd_used=%r sd_measured=%r ratio=%.6f tol=%s"
          % (sd_used, sd_measured, ratio, tol))
    if not ok:
        print("DISPERSION GATE BLOCKED: |ratio-1|=%.6f > tol=%s"
              % (abs(ratio - 1.0), tol))
        raise SystemExit(EXIT_BLOCKED)
    return ok, ratio


if __name__ == "__main__":
    import sys
    # CLI: python dispersion_gate__e6a1.py <sd_used> <sd_measured> [tol]
    if len(sys.argv) < 3:
        print("usage: dispersion_gate__e6a1.py <sd_used> <sd_measured> [tol]")
        raise SystemExit(2)
    sd_used = float(sys.argv[1])
    sd_measured = float(sys.argv[2])
    tol = float(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_TOL
    publish_guard(sd_used, sd_measured, tol=tol)
