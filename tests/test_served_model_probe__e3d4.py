#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acceptance tests for tools/served_model_probe__e3d4.py (E3).

All cases run WITHOUT network: the HTTP call is monkeypatched via the _post
parameter, so nothing ever leaves the process.

Run:  python tests/test_served_model_probe__e3d4.py
Prints one PASS/FAIL line per case and exits 1 if any case fails.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")

sys.path.insert(0, TOOLS)
from served_model_probe__e3d4 import probe, probe_batch, ProbeError

RESULTS = []


def record(name, passed):
    RESULTS.append((name, passed))
    print("%-64s %s" % (name, "PASS" if passed else "FAIL"))


def fake_post(served_by_option, latency=0.1, fail=None):
    """Build a _post stand-in. fail is option -> exception or None."""
    def _post(option, key, base, timeout):
        if fail and option in fail:
            raise fail[option]
        model = served_by_option[option]
        return model, latency
    return _post


def case_three_distinct_models():
    served = {
        "alpha": "model-a",
        "beta": "model-b",
        "gamma": "model-c",
    }
    post = fake_post(served, latency=0.05)
    report, verdict = probe_batch(list(served), _post=post)
    record("3 distinct models -> verdict distinct", verdict == "distinct")
    record("3 distinct models -> served set size == task count",
           set(report["served_models"].values()) == set(served.values()))
    record("3 distinct models -> served_models mapping correct",
           report["served_models"] == served)
    record("3 distinct models -> no shared backends",
           report["shared_backends"] == [])


def case_three_collapse_to_one():
    served = {
        "auto": "agnes-3.0-flash",
        "auto:reliable": "agnes-3.0-flash",
        "auto:more": "agnes-3.0-flash",
    }
    post = fake_post(served, latency=0.2)
    report, verdict = probe_batch(list(served), _post=post)
    record("3 options -> 1 backend -> verdict collapsed", verdict == "collapsed")
    record("collapsed -> served set smaller than task count",
           len(set(report["served_models"].values())) < len(served))
    record("collapsed -> names the shared backend",
           any(b["backend"] == "agnes-3.0-flash"
               for b in report["shared_backends"]))
    shared = report["shared_backends"][0]
    record("collapsed -> names every sharing option",
           set(shared["options"]) == set(served) and len(shared["options"]) == 3)


def case_one_failure_partial():
    served = {
        "alpha": "model-a",
        "beta": "model-b",
    }
    post = fake_post(served, fail={"beta": ProbeError("HTTP 500: boom")})
    report, verdict = probe_batch(list(served), _post=post)
    record("one failure -> verdict partial", verdict == "partial")
    record("partial -> failed lists the failing option",
           report["failed"] == ["beta"])
    record("partial -> successful option still served",
           report["served_models"] == {"alpha": "model-a"})
    record("partial -> error string recorded",
           report["options"][1]["error"] == "HTTP 500: boom")


def case_probe_tuple_shape():
    post = fake_post({"a": "model-a"}, latency=0.3)
    served, latency, error = probe("a", _post=post)
    record("probe success -> (served, latency, None)",
           served == "model-a" and latency == 0.3 and error is None)
    post_bad = fake_post({"a": "model-a"},
                         fail={"a": ProbeError("HTTP 502: oops")})
    served, latency, error = probe("a", _post=post_bad)
    record("probe failure -> (None, None, error-string)",
           served is None and latency is None and error == "HTTP 502: oops")


def main():
    case_three_distinct_models()
    case_three_collapse_to_one()
    case_one_failure_partial()
    case_probe_tuple_shape()
    failed = [name for name, ok in RESULTS if not ok]
    print()
    print("TOTAL %d  PASS %d  FAIL %d"
          % (len(RESULTS), len(RESULTS) - len(failed), len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
