#!/usr/bin/env python3
"""The published surface must carry the FIXED horizon, and the kill must fire at it.

`docs/FORWARD_CLAIM_RULES.md` names an evidence kill "at the fixed horizon". No test
filed one until 2026-12-08, so the rule was unevaluable and the page's only date was
`progress.eta_date` -- extrapolated from REALIZED pace, i.e. a deadline a stalling test
keeps pushing out.

Cases
  A registry      -- the mirror's blocks reproduce from their own filed in-sample data
  B registry gap  -- a test with no block is a problem, not a silent pass
  C artifact gap  -- a missing artifact block is a NAMED pending state, and becomes
                     fatal under --require-upstream-horizon (the flip-on posture)
  D artifact moved-- an artifact horizon that disagrees with the registry fails
  E evidence kill -- past the horizon with too few closed trades, INSUFFICIENT_N is a
                     defect: the filed rule requires the kill verdict
  F page          -- the rendered row prints the filed date, and UNKNOWN when absent
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import forward_horizon as FH  # noqa: E402
import forward_progress_parity as FP  # noqa: E402
import refresh_forward_tables as R  # noqa: E402

REGISTRY = os.path.join(ROOT, "docs", "kyt_preregistrations.json")


def _reg(tid="T-1", end="2027-01-01", days=395):
    t = {"id": tid, "forward_start": "2026-12-03",
         "gate": {"min_closed_trades": 100},
         "in_sample": {"n": 60, "first": "2025-09-01", "last": "2026-10-06"}}
    t["horizon"] = FH.derive(t, declared_at="2026-12-08T00:00:00Z")
    t["horizon"]["end_date"] = t["horizon"]["end_date"]   # arithmetic already asserted
    return {"tests": [t]}


def _row(tid="T-1", n=0, verdict="INSUFFICIENT_N (0/100 closed forward trades)",
         horizon="copy", state=None, block=None):
    t = {"id": tid, "n": n, "verdict": verdict, "forward_start": "2026-12-03"}
    if horizon == "copy":
        t["horizon"] = {"end_date": "2030-01-01", "horizon_days": 100,
                        "min_closed_trades": 100}
    elif horizon == "match":
        b = dict(block or _reg()["tests"][0]["horizon"])
        if state is not None:
            b["horizon_state"] = state
        t["horizon"] = b
    return {"tests": [t]}


def test_a_live_registry_blocks_reproduce():
    reg = json.load(open(REGISTRY, encoding="utf-8"))
    assert FH.check(reg) == []
    for t in reg["tests"]:
        assert (t.get("horizon") or {}).get("end_date"), "%s files no horizon" % t["id"]


def test_b_registry_without_a_block_is_a_problem():
    problems, _ = FP.check_horizons(_row(horizon=None), {"tests": [{"id": "T-1"}]},
                                    "2026-12-08")
    assert any("no horizon block" in p for p in problems), problems


def test_c_missing_artifact_block_is_pending_then_fatal():
    reg = _reg()
    row = _row(horizon="none")
    row["tests"][0].pop("horizon", None)
    problems, notes = FP.check_horizons(row, reg, "2026-12-08")
    assert problems == []
    assert any(n.startswith("PENDING") and "T-1" in n for n in notes), notes
    problems2, _ = FP.check_horizons(row, reg, "2026-12-08", require_artifact=True)
    assert any("publishes no fixed horizon" in p for p in problems2), problems2


def test_d_artifact_horizon_must_equal_the_registry():
    problems, _ = FP.check_horizons(_row(horizon="copy"), _reg(), "2026-12-08")
    assert any("artifact horizon.end_date" in p for p in problems), problems


def test_e_past_the_horizon_insufficient_n_is_a_defect():
    reg = _reg()
    block = reg["tests"][0]["horizon"]
    row = _row(n=0, horizon="match", state="PRE_HORIZON", block=block)
    problems, _ = FP.check_horizons(row, reg, "2029-06-01")
    assert any("evidence kill" in p for p in problems), problems
    # ... and the same row with the kill verdict is accepted
    ok = _row(n=0, horizon="match", state="EVIDENCE_KILL", block=block,
              verdict=FH.kill_verdict(block, 0))
    problems_ok, _ = FP.check_horizons(ok, reg, "2029-06-01")
    assert problems_ok == [], problems_ok


def test_f_page_prints_the_filed_horizon():
    t = {"id": "T-1", "n": 0, "_horizon": {"end_date": "2031-10-15", "horizon_days": 1777,
                                          "method": "rate_derived",
                                          "min_closed_trades": 100},
         "_now": "2026-12-08"}
    cell = R.horizon_cell(t)
    assert "2031-10-15" in cell and "1777" in cell and "PRE_HORIZON" in cell
    unknown = R.horizon_cell({"id": "T-2", "n": 0})
    assert "UNKNOWN" in unknown and "no filed horizon" in unknown
