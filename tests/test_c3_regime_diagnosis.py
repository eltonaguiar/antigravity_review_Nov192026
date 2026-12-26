#!/usr/bin/env python3
"""Acceptance: the C3 holdout diagnosis reproduces the published screen, and its
verdict arithmetic is the arithmetic the page states.

The page docs/review_2026-12-08/C3_HOLDOUT_REGIME_DIAGNOSIS.md makes four claims
that a reader cannot check by eye:

  * every figure in docs/review_2026-12-08/strategy_candidates.json -> C3 is
    reproduced from docs/strategy_hub/class_benchmarks/SPY_1d.csv;
  * the holdout cut is the exit date of the 157th of 224 trades - the tool reads
    it from the data and does not move it;
  * the published DSR is cited with the N at which it fails, under both DSR
    conventions in the estate;
  * the "60 percent more trades" line in the screen is wrong arithmetic (60
    percent more trades is t 1.77; the 60 percent belongs to the mean).

Each case pins one of those. If the panel, the rule or the split changes, the
page and the JSON are stale and this test says so.

    python tests/test_c3_regime_diagnosis.py     # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

results = []


def check(name, fn):
    try:
        fn()
    except AssertionError as exc:
        results.append((False, name, str(exc)))
    except Exception as exc:  # noqa: BLE001 - report, do not mask
        results.append((False, name, "%s: %s" % (type(exc).__name__, exc)))
    else:
        results.append((True, name, ""))


def tool():
    spec = importlib.util.spec_from_file_location(
        "c3_regime_diagnosis", os.path.join(ROOT, "tools", "c3_regime_diagnosis.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = tool()
REP = MOD.diagnose()
TRADES = MOD.find_trades(*MOD.load_panel())
IN_T, OUT_T, CUT = MOD.split_trades(TRADES)


def case_published_numbers_reproduce():
    bad = REP["reproduction"]["mismatches_vs_published"]
    assert not bad, "mismatches vs the published screen: %r" % (bad,)
    r = REP["reproduction"]
    assert r["n_trades"] == 224 and r["n_trades_holdout"] == 67, r
    assert abs(r["t_all"] - 3.607) < 0.005, r["t_all"]
    assert abs(r["t_holdout"] - 1.400) < 0.005, r["t_holdout"]
    assert abs(r["dsr_n3"] - 0.98255) < 1e-5, r["dsr_n3"]
    assert abs(r["dsr_n146"] - 0.61838) < 1e-5, r["dsr_n146"]
    assert abs(r["max_dd_pct"] - (-26.32)) < 0.005, r["max_dd_pct"]


def case_holdout_cut_is_not_moved():
    # the cut is the exit date of the last in-sample trade, read from the data
    assert CUT == "2014-12-18", CUT
    assert IN_T[-1]["exit"] == CUT, IN_T[-1]["exit"]
    assert len(IN_T) == 157 and len(OUT_T) == 67, (len(IN_T), len(OUT_T))
    assert OUT_T[0]["exit"] > CUT, (OUT_T[0]["exit"], CUT)
    # and 70/30 is what produced it: no trade exit sits on the wrong side
    assert all(t["exit"] <= CUT for t in IN_T)
    assert all(t["exit"] > CUT for t in OUT_T)


def case_rule_has_no_lookahead():
    r = MOD.rolling_return(MOD.load_panel()[1])
    for t in TRADES:
        assert r[t["entry_i"]] is not None and r[t["entry_i"]] <= MOD.THRESHOLD, t
        assert t["exit_i"] > t["entry_i"], t
        assert t["days_held"] <= MOD.MAX_HOLD, t
        # exit condition: first day the 5-day return is positive, or the hold cap
        if t["days_held"] < MOD.MAX_HOLD:
            assert r[t["exit_i"]] > 0.0, t
            for j in range(t["entry_i"] + 1, t["exit_i"]):
                assert r[j] <= 0.0, ("exited early", t, j)


def case_one_position_at_a_time():
    for a, b in zip(TRADES, TRADES[1:]):
        assert b["entry_i"] > a["exit_i"], (a, b)


def case_dsr_breakeven_is_quoted():
    be = REP["trial_count"]["breakeven_n"]
    # the published 0.983 is a pass at N=3 and a fail a handful of trials later
    assert 2 <= be["screen_daily_all"] <= 20, be
    assert 2 <= be["hub_row_variance_all"] <= 20, be
    # the holdout fails even undeflated
    assert be["screen_daily_holdout"] == 1, be
    assert REP["trial_count"]["screen_daily_all"]["3"] >= MOD.DSR_THRESHOLD
    assert REP["trial_count"]["screen_daily_all"]["146"] < MOD.DSR_THRESHOLD


def case_two_dsr_conventions_are_not_interchangeable():
    tc = REP["trial_count"]
    site_146 = tc["screen_daily_all"]["146"]
    hub_146 = tc["hub_row_variance_all"]["146"]
    assert abs(site_146 - hub_146) > 0.1, (site_146, hub_146)
    # both agree that a wide N kills it
    assert site_146 < MOD.DSR_THRESHOLD and hub_146 < MOD.DSR_THRESHOLD


def case_the_sixty_percent_line_is_corrected():
    p = REP["power"]
    # 60 percent more trades at the same mean and sd is NOT t 2.24
    assert p["t_at_107_trades_same_mean_sd"] < MOD.MIN_T, p
    assert abs(p["t_at_107_trades_same_mean_sd"] - 1.77) < 0.02, p
    # the 60 percent belongs to the mean
    assert 55.0 <= p["required_mean_uplift_pct"] <= 65.0, p
    # and the honest trade count is the required_n figure
    assert 160.0 <= p["required_n_at_holdout_effect"] <= 185.0, p


def case_t_decomposition_is_exact():
    d = REP["t_decomposition"]
    parts = sum(d["parts_dlog_t"].values())
    assert abs(parts - d["dlog_t_total"]) < 1e-4, (parts, d["dlog_t_total"])
    # counterfactuals recomputed from the raw moments
    seg = REP["segments"]
    t_cf = seg["holdout"]["mean_pct"] / (seg["in_sample"]["sd_pct"] / math.sqrt(seg["holdout"]["n"]))
    assert abs(t_cf - d["counterfactual_t_holdout_mean_and_n_at_in_sd"]) < 1e-3, (t_cf, d)


def case_power_matches_a_direct_simulation():
    # the page's power number must be what a 67-trade draw from the in-sample
    # distribution actually gives: check it against the normal form
    p = REP["power"]
    seg = REP["segments"]
    mu, sd, n = seg["in_sample"]["mean_pct"], seg["in_sample"]["sd_pct"], seg["holdout"]["n"]
    expected = MOD.normal_power(mu, sd, n)
    assert abs(p["power_at_in_sample_effect"] - expected) < 1e-3, (p, expected)
    # a 67-trade holdout of a real effect this size is a coin flip, not a verdict
    assert 0.4 <= p["power_at_in_sample_effect"] <= 0.7, p


def case_vol_split_offers_no_stable_filter():
    v = REP["vol_regime_split"]["cohorts"]
    hi_in, hi_out = v["high_entry_vol"]["in_sample"], v["high_entry_vol"]["holdout"]
    lo_in, lo_out = v["low_entry_vol"]["in_sample"], v["low_entry_vol"]["holdout"]
    # the ordering inverts between segments - which is why no vol filter is proposed
    assert hi_in["mean_pct"] > lo_in["mean_pct"], (hi_in, lo_in)
    assert hi_out["mean_pct"] < lo_out["mean_pct"], (hi_out, lo_out)


def case_artifacts_are_current():
    rc = MOD.main(["--check"])
    assert rc == 0, "tools/c3_regime_diagnosis.py --check says the artifacts are stale"


CASES = [
    ("published C3 numbers reproduce from the panel", case_published_numbers_reproduce),
    ("holdout cut is read from the data and not moved", case_holdout_cut_is_not_moved),
    ("the rule uses no future data", case_rule_has_no_lookahead),
    ("one position at a time", case_one_position_at_a_time),
    ("DSR is quoted with the N at which it fails", case_dsr_breakeven_is_quoted),
    ("the two DSR conventions are not interchangeable", case_two_dsr_conventions_are_not_interchangeable),
    ("the '60 percent more trades' line is corrected", case_the_sixty_percent_line_is_corrected),
    ("the t decomposition is exact", case_t_decomposition_is_exact),
    ("the power figure is the normal-form power", case_power_matches_a_direct_simulation),
    ("the vol split offers no stable filter", case_vol_split_offers_no_stable_filter),
    ("the committed artifacts match a fresh run", case_artifacts_are_current),
]

def run_case(name, fn):
    check(name, fn)
    ok, _, err = results[-1]
    assert ok, err


if __name__ == "__main__":
    # Direct run: PASS/FAIL per case, exit 1 on any fail.
    for name, fn in CASES:
        run_case(name, fn)
    fails = [r for r in results if not r[0]]
    for ok, name, err in results:
        print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  -- " + err))
    print("\n%d/%d passed" % (len(results) - len(fails), len(results)))
    sys.exit(1 if fails else 0)
else:
    # Imported by pytest: one collected test per case instead of sys.exit at import.
    import pytest

    @pytest.mark.parametrize(("name", "fn"), CASES, ids=[c[0] for c in CASES])
    def test_case(name, fn):
        run_case(name, fn)
