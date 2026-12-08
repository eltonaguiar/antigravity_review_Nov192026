#!/usr/bin/env python3
"""Acceptance cases for the forward-table renderer's Bonferroni bar.

The defect these pin: docs/strategies.html published z_fade's bar as 2.24 --
exactly bonferroni_t(2), the hurdle for TWO filed trials -- while the registry had
five z_fade trials (bonferroni_t(5) = 2.58) and KYT-06 had filed 2.87. A bar that
low flatters every z_fade row: a forward t = 2.30 reads as a pass against 2.24 and
a fail against 2.58.

The renderer must therefore compute the bar from the registry's own denominator
every time, and must publish UNKNOWN -- never a number -- when that denominator is
missing.

Cases
  A bar = formula   -- for every family in the mirror, the published bar is
                       max(bonferroni_t(family_trials), max filed t_min), with the
                       actual registry numbers (z_fade 2.87 over 5 trials, whose
                       bonferroni floor is 2.58; kyt_breakout 3.02 over 4)
  B no stale bar    -- the rendered block never prints 2.24 as a hurdle, and each
                       row prints the gate the runner enforces (2.58 for the PR
                       rows that filed 2.24, 2.87 for KYT-06)
  C UNKNOWN         -- a registry with multiple_testing removed renders
                       "z_fade UNKNOWN - multiple_testing block absent from
                       registry", prints no bar, and exits non-zero
  D drift           -- a scratch registry whose denominator is 5 publishes 2.58 and
                       whose denominator is 4 publishes 2.50; a renderer that
                       inherited or hardcoded the number fails both
  E superseded      -- KYT-05R is a superseded re-registration with
                       counts_in_bonferroni_denominator, is not a live test, and is
                       never written to the page
  F page current    -- the committed docs/strategies.html is a fresh render

Runs standalone (python tests/test_refresh_forward_tables_bar.py) and under pytest.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import refresh_forward_tables as R  # noqa: E402


def _real():
    registry = R.load_registry(R.KPR)
    fp = R.load(R.FP)
    skip = R.superseded_ids(registry)
    tests = [t for t in (fp.get("tests") or []) if t.get("id") not in skip]
    return registry, fp, tests


def _scratch(registry):
    """Write a scratch registry copy and return its path (caller owns the dir)."""
    d = tempfile.mkdtemp(prefix="bar_test_")
    path = os.path.join(d, "kyt_preregistrations.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(registry, fh, indent=1)
    return path


def _scratch_page():
    """A copy of the published page, so a write-mode run cannot touch docs/."""
    d = tempfile.mkdtemp(prefix="bar_page_")
    path = os.path.join(d, "strategies.html")
    shutil.copyfile(R.PAGE, path)
    return path


def _block(registry, fp=None, tests=None):
    if fp is None:
        _r, fp, tests = _real()
    bars = R.family_bars(registry)
    return R.block_a(fp, tests, bars), bars


def test_published_bar_equals_the_formula():
    """A: every family's bar is max(bonferroni_t(trials), max filed t_min)."""
    registry, fp, tests = _real()
    bars = R.family_bars(registry)
    trials = R.family_trials(registry)
    assert trials, "the mirror lost multiple_testing.family_trials"
    for fam, rec in bars.items():
        filed = [R.filed_t_min(t.get("gate")) for t in registry["tests"]
                 if t.get("family") == fam]
        filed = [v for v in filed if v is not None]
        want = max([R.bonferroni_t(trials[fam])] + filed)
        assert rec["status"] == "OK", rec
        assert rec["trials"] == trials[fam], (fam, rec)
        assert abs(rec["bar"] - want) < 1e-9, (fam, rec["bar"], want)
    zf = bars["z_fade"]
    assert (zf["trials"], zf["bonferroni"], zf["filed"], zf["bar"]) == (5, 2.58, 2.87, 2.87), zf
    assert bars["kyt_breakout"]["bar"] == 3.02, bars["kyt_breakout"]


def test_rows_publish_the_enforced_gate_not_the_stale_bar():
    """B: 2.24 is never a hurdle; PR rows read 2.58, KYT-06 reads 2.87."""
    registry, fp, tests = _real()
    block, bars = _block(registry, fp, tests)
    assert "2.24" not in block, "2.24 is back on the page as a bar"
    per = {t["id"]: R.test_bar(t, bars)[0] for t in tests}
    assert per["PR-2026-12-03-01"] == 2.58, per
    assert per["PR-2026-12-03-02"] == 2.58, per
    assert per["KYT-05"] == 2.58, per
    assert per["KYT-06"] == 2.87, per
    assert "z_fade 2.87 at 5 filed trials" in block, "the trial count is not stated"
    assert "bonferroni_t(5) 2.58" in block, block[:400]


def test_missing_multiple_testing_renders_unknown_and_exits_nonzero():
    """C: no denominator -> UNKNOWN, no bar, non-zero exit."""
    registry, fp, _tests = _real()
    broken = copy.deepcopy(registry)
    broken.pop("multiple_testing", None)
    path = _scratch(broken)
    page = _scratch_page()

    bars = R.family_bars(broken)
    assert bars["z_fade"]["status"] == "UNKNOWN", bars["z_fade"]
    assert bars["z_fade"]["bar"] is None, bars["z_fade"]

    rc = R.main(["--page", page, "--registry", path])
    written = open(page, encoding="utf-8").read()
    assert rc != 0, "an UNKNOWN bar exited 0"
    assert "z_fade UNKNOWN - multiple_testing block absent from registry" in written, written[-2000:]
    assert "need UNKNOWN" in written
    live, _fp, tests, _bars = None, fp, _tests, None
    for t in tests:
        hurdle, why = R.test_bar(t, bars)
        assert hurdle is None and why, (t["id"], hurdle, why)
    shutil.rmtree(os.path.dirname(path), ignore_errors=True)
    shutil.rmtree(os.path.dirname(page), ignore_errors=True)


def test_bar_tracks_the_denominator_not_a_remembered_number():
    """D: 5 trials publishes 2.58, 4 publishes 2.50 -- both computed, neither inherited."""
    base = {"schema": "strategy-hub-prereg/v1", "registered_at": "2026-12-08T00:00:00Z",
            "tests": [], "multiple_testing": {"family_trials": {"z_fade": 5}}}
    for i in range(5):
        base["tests"].append({"id": "T%d" % i, "family": "z_fade",
                              "gate": {"min_closed_trades": 100, "min_t": 2.24}})
    five = R.family_bars(base)
    assert five["z_fade"]["bonferroni"] == 2.58, five
    assert five["z_fade"]["bar"] == 2.58, five
    four = R.family_bars(dict(base, multiple_testing={"family_trials": {"z_fade": 4}}))
    assert four["z_fade"]["bar"] == 2.50, four
    # a denominator that belongs to a DIFFERENT family must not answer for this one
    other = R.family_bars(dict(base, multiple_testing={"family_trials": {"kyt_breakout": 5}}))
    assert other["z_fade"]["status"] == "UNKNOWN", other
    assert "multiple_testing.family_trials.z_fade absent" in other["z_fade"]["reason"], other


def test_superseded_reregistration_is_not_a_trial():
    """E: KYT-05R is superseded, counts in the denominator, and is not rendered."""
    registry = R.load_registry(R.KPR)
    ids = [t.get("id") for t in registry.get("tests") or []]
    assert "KYT-05R" not in ids, "KYT-05R is published as a live test again"
    sup = {e.get("id"): e for e in registry.get("superseded_entries") or []}
    assert "KYT-05R" in sup, "KYT-05R fell out of superseded_entries"
    entry = sup["KYT-05R"]
    assert entry.get("counts_in_bonferroni_denominator") is True, entry
    assert entry.get("counts_as_new_trial") is True, entry
    assert entry.get("re_registration_of") == "KYT-05", entry
    assert R.superseded_ids(registry) == {"KYT-05R"}
    _reg, _fp, tests = _real()
    assert "KYT-05R" not in [t["id"] for t in tests]
    block, _bars = _block(registry, _fp, tests)
    assert "KYT-05R" not in block
    assert R.policy_warnings(registry) == [], R.policy_warnings(registry)


def test_committed_page_is_a_fresh_render():
    """F: the shipped page came from this code, so the claim cannot drift."""
    registry, fp, tests = _real()
    bars = R.family_bars(registry)
    page = open(R.PAGE, encoding="utf-8", errors="replace").read()
    fresh = R.refresh(page, fp, tests, bars)
    assert fresh == page, ("docs/strategies.html is stale; run tools/refresh_forward_tables.py")


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-52s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-52s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
