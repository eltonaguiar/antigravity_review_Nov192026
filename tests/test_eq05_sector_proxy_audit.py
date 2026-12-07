#!/usr/bin/env python3
"""Acceptance cases for tools/eq05_sector_proxy_audit.py -- the EQ-05 re-scope gate.

The defect this covers: a row named sector_relative_strength (SPDR sector rotation) whose
evidence came from QQQ vs SPY, a growth-vs-market rule. The cases below pin both halves
of the repair and, just as important, prove the gate fails when a regression is introduced.

Panel-dependent cases skip cleanly when data/cache/hub_scan is absent (it is git-ignored,
so CI has the published files but not the bars). The claim/consistency cases always run.

    python tests/test_eq05_sector_proxy_audit.py    # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import eq05_sector_proxy_audit as audit  # noqa: E402


def _artifact():
    return json.load(open(audit.ARTIFACT, encoding="utf-8"))


def _panel_available():
    try:
        audit.load_panel("SPY")
        audit.load_panel("XLK")
        audit.load_panel("QQQ")
        return True
    except audit.PanelMissing:
        return False


# --------------------------------------------------------------- always-run cases
def test_restart_verdict_is_supported_by_its_own_grid():
    art = _artifact()
    r = art["restart"]
    assert r["verdict"] == "NO-EXCESS-VS-SPY", r["verdict"]
    cells = r["grid"]
    assert len(cells) == len(audit.TOPN_GRID) * len(audit.ABS_GRID), sorted(cells)
    for key, cell in cells.items():
        ex = cell["excess_vs_spy"]
        assert ex["mean_pct"] < 0, (key, ex)
        assert ex["t"] < 2.0, (key, ex)
        # the equal-weight sector basket is the harder control: losing to it means the
        # ranking adds nothing beyond sector beta
        assert cell["excess_vs_ew9"]["mean_pct"] < 0, (key, cell["excess_vs_ew9"])


def test_published_surfaces_agree_with_the_artifact():
    problems = audit.verify_claims()
    assert problems == [], problems


def test_gate_catches_every_regression_it_claims_to_catch():
    ok, results, clean = audit.self_test()
    assert ok, [r for r in results if not r[1]]
    assert clean == [], clean


def test_restated_series_excludes_the_pre_qqq_tail():
    rep = _artifact()["proxy_reproduction"]
    assert rep["hub_row_n"] == 405
    assert rep["exact_matches"] == rep["reproduced_by_the_rule"] == 328
    assert rep["mismatch_count"] == 0
    tail = rep["pre_signal_tail"]
    assert tail["n"] == 77 and tail["symbols"] == ["SPY"]
    rest = rep["restated_evidence"]
    assert rest["n"] == 328
    # the correction that matters: the published t 3.76 does not survive on the rule's
    # own trades, and 2.84 is below the 3.69 bar the row was credited with
    assert rest["net"]["t"] < 3.69
    assert abs(rest["net"]["t"] - 2.84) <= 0.02


# ------------------------------------------------------------- panel-dependent cases
def test_spdr_rule_reproduces_the_published_table():
    if not _panel_available():
        print("      skip: panel absent (data/cache/hub_scan)")
        return
    art = _artifact()
    fresh = audit.spdr_rotations(*audit.HEADLINE)
    net = [r["net_pct"] for r in fresh]
    cell = art["restart"]["grid"]["top2"]
    assert len(net) == cell["net"]["n"]
    assert abs(sum(net) / len(net) - cell["net"]["mean_pct"]) <= 0.01
    t = statistics.mean(net) / (statistics.stdev(net) / len(net) ** 0.5)
    assert abs(t - cell["net"]["t"]) <= 0.02


def test_no_cell_beats_spy_on_a_fresh_measure():
    if not _panel_available():
        print("      skip: panel absent (data/cache/hub_scan)")
        return
    for topn in audit.TOPN_GRID:
        for absf in audit.ABS_GRID:
            rows = audit.spdr_rotations(topn, absf)
            excess = [r["net_pct"] - r["spy_pct"] for r in rows]
            t = statistics.mean(excess) / (statistics.stdev(excess) / len(excess) ** 0.5)
            assert statistics.mean(excess) < 0, (topn, absf, statistics.mean(excess))
            assert t < 2.0, (topn, absf, t)


def test_cost_is_charged_per_leg_and_scales_with_exposure():
    if not _panel_available():
        print("      skip: panel absent (data/cache/hub_scan)")
        return
    rows = audit.spdr_rotations(2, True)   # absolute-momentum filter leaves cash slots
    assert all(r["cost_pct"] <= audit.COST_BPS_RT / 100.0 + 1e-9 for r in rows)
    partial = [r for r in rows if len(r["picks"]) < 2]
    if partial:
        assert all(r["cost_pct"] < audit.COST_BPS_RT / 100.0 for r in partial), partial[:2]
    full = audit.spdr_rotations(2, False)
    assert all(abs(r["cost_pct"] - audit.COST_BPS_RT / 100.0) < 1e-9 for r in full)


def test_hindsight_selection_would_inflate_the_result():
    """Negative control: picking on the realised hold-window return must differ sharply.

    If a refactor ever leaked the exit price into the ranking, the posted mean would jump
    toward this hindsight figure. The gap is the harness's sensitivity to lookahead.
    """
    if not _panel_available():
        print("      skip: panel absent (data/cache/hub_scan)")
        return
    maps = {s: audit.load_panel(s) for s in audit.SECTORS}
    by_date = {s: {r[0]: r for r in rows} for s, rows in maps.items()}
    cal = audit.common_calendar(by_date)
    hindsight = []
    i = audit.LOOKBACK
    while i + audit.HOLD + 1 < len(cal):
        realised = sorted(((by_date[s][cal[i + audit.HOLD + 1]][1]
                            / by_date[s][cal[i + 1]][1] - 1.0, s) for s in audit.SECTORS), reverse=True)
        picks = [s for _, s in realised[:2]]
        hindsight.append(sum(0.5 * (by_date[s][cal[i + audit.HOLD + 1]][1]
                                    / by_date[s][cal[i + 1]][1] - 1.0) * 100.0
                            for s in picks) - audit.COST_BPS_RT / 100.0)
        i += audit.HOLD
    honest = [r["net_pct"] for r in audit.spdr_rotations(2, False)]
    n = min(len(hindsight), len(honest))
    gap = statistics.mean(hindsight[:n]) - statistics.mean(honest[:n])
    assert gap > 1.0, gap     # a harness that cannot see lookahead cannot police it


CASES = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]


def main():
    failures = []
    for case in CASES:
        try:
            case()
            print(f"  PASS  {case.__name__}")
        except AssertionError as exc:
            failures.append((case.__name__, exc))
            print(f"  FAIL  {case.__name__}: {exc}")
        except Exception as exc:                      # noqa: BLE001 - surface, don't hide
            failures.append((case.__name__, exc))
            print(f"  ERROR {case.__name__}: {type(exc).__name__}: {exc}")
    print(f"{len(CASES) - len(failures)}/{len(CASES)} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
