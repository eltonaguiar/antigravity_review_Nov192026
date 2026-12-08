#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate the dispersion pin docs/dsr_sensitivity.json records.

A survivor count's disclosure is only as good as the measurement behind it, and
docs/dsr_sensitivity.json cites docs/dsr_dispersion_measurement.json for its
cross-sectional V/SD.  That citation used to be a file sha256
(dispersion_measurement_sha256), which is inherently unstable:
tools/measure_dsr_dispersion.py stamps generated_at on every run, so a
byte-identical measurement re-emitted one second later hashes differently, and the
pin went stale the moment the measurement was regenerated (measured 2026-12-08:
the artifact pinned 1d186453 while the committed measurement was 9c4502f2).

The pin is therefore the measurement's SEMANTIC content -- sd, v, rows_eligible and
the input sha256 -- and this checker validates that content against the measurement
on disk.  The file sha and generated_at are still recorded, marked advisory: they
are reported when they move and never fail the check.

Usage:
  python tools/check_dsr_pins.py            # exit 0 in sync, 1 drift, 2 cannot evaluate
  python tools/check_dsr_pins.py --repo X
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

SENSITIVITY = "docs/dsr_sensitivity.json"
MEASUREMENT = "docs/dsr_dispersion_measurement.json"
REL_TOL = 1e-12


def sha256_lf(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    args = ap.parse_args(argv)
    repo = os.path.abspath(args.repo)

    sens_path = os.path.join(repo, SENSITIVITY)
    meas_path = os.path.join(repo, MEASUREMENT)
    for p in (sens_path, meas_path):
        if not os.path.exists(p):
            print("check_dsr_pins: CANNOT EVALUATE - missing %s" % os.path.relpath(p, repo))
            return 2

    sens = load(sens_path)
    meas = load(meas_path)
    pin = (sens.get("inputs") or {}).get("dispersion_measurement_pin")
    if not isinstance(pin, dict):
        print("check_dsr_pins: DRIFT - %s records no inputs.dispersion_measurement_pin; "
              "the disclosure cites a measurement it does not pin" % SENSITIVITY)
        return 1
    name = pin.get("measurement") or "canonical_ledger"
    m = (meas.get("measurements") or {}).get(name)
    if not isinstance(m, dict):
        print("check_dsr_pins: DRIFT - %s publishes no measurement %r, which the pin names"
              % (MEASUREMENT, name))
        return 1

    problems = []

    def same_float(label, got, want):
        try:
            got_f, want_f = float(got), float(want)
        except (TypeError, ValueError):
            problems.append("%s: pin has %r, measurement has %r" % (label, got, want))
            return
        if abs(got_f - want_f) > REL_TOL * max(abs(want_f), 1e-12):
            problems.append("%s: pin %r != measurement %r" % (label, got, want))

    same_float("sd", pin.get("sd"), m.get("sd"))
    same_float("v", pin.get("v"), m.get("v"))
    if int(pin.get("rows_eligible") or 0) != int(m.get("rows_eligible") or 0):
        problems.append("rows_eligible: pin %r != measurement %r"
                        % (pin.get("rows_eligible"), m.get("rows_eligible")))
    pin_inputs = pin.get("inputs_sha256")
    meas_inputs = (m.get("inputs") or {}).get("sha256")
    if pin_inputs != meas_inputs:
        problems.append("inputs.sha256: pin %r != measurement %r" % (pin_inputs, meas_inputs))

    # the disclosure block must point at the pin it says it uses
    basis = sens.get("survivor_count_basis") or {}
    ref = basis.get("source_pin_ref")
    if ref != "inputs.dispersion_measurement_pin":
        problems.append("survivor_count_basis.source_pin_ref is %r, expected "
                        "'inputs.dispersion_measurement_pin'" % (ref,))
    if basis.get("source_sha256") not in (None, pin.get("file_sha256")):
        problems.append("survivor_count_basis.source_sha256 %r != pin file_sha256 %r"
                        % (basis.get("source_sha256"), pin.get("file_sha256")))

    # the measurement must not contradict itself (v = sd^2), or every citation of it is void
    try:
        sd_f, v_f = float(m.get("sd")), float(m.get("v"))
        if abs(v_f - sd_f * sd_f) > 0.01 * max(v_f, 1e-12):
            problems.append("measurement %s: v %r is not sd^2 (%r)" % (name, v_f, sd_f * sd_f))
    except (TypeError, ValueError):
        problems.append("measurement %s: sd/v are not numeric" % name)

    # advisory: the bytes and the stamp may move without the content changing
    current_sha = sha256_lf(meas_path)
    if pin.get("file_sha256") != current_sha:
        print("check_dsr_pins: note - advisory file sha moved (pin %s..., file %s...); "
              "the measurement content is what this check validates"
              % (str(pin.get("file_sha256"))[:12], current_sha[:12]))
    if pin.get("generated_at") != meas.get("generated_at"):
        print("check_dsr_pins: note - advisory generated_at moved (pin %r, file %r)"
              % (pin.get("generated_at"), meas.get("generated_at")))

    if problems:
        print("check_dsr_pins: DRIFT - %s pins a measurement it no longer matches:" % SENSITIVITY)
        for p in problems:
            print("  - %s" % p)
        print("Fix: rebuild with tools/build_dsr_sensitivity.py (never hand-edit the artifact).")
        return 1

    print("check_dsr_pins: OK - %s pins %s:%s at sd %.10g, v %.10g, rows %s, inputs %s"
          % (SENSITIVITY, MEASUREMENT, name, float(pin["sd"]), float(pin["v"]),
             pin.get("rows_eligible"), str(pin.get("inputs_sha256"))[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
