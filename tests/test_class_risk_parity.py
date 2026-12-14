"""Regression pins for the cross-class books (tools/class_risk_parity.py).

Three defects shipped with the 2026-12-13 "inverse-vol does not dominate equal weight" note:

  A. MAX_CLASS_W was not enforced. inv_vol_weights() clipped at 0.40 and then divided by the
     row sum, which rescales the clipped weights straight back above 0.40 - so the "no class
     above 40%" sentence next to the table could not be guaranteed by the code that produced
     it. Measured on the repo's own panel: 1173/1732 rows over 0.40, max 56.3%.

  B. The books and the benchmark were not the same bet, and renormalising the book over the
     sleeves that happened to have a bar made the single printing sleeve 100% of the book -
     above the cap - on every date a market was closed. Matching an H.mean(axis=1) benchmark
     that way requires selling every closed sleeve and rebuying it next session, at prices a
     closed market never printed.

  C. Costs were charged on the nominal weight change only, so those daily reallocations were
     free: turnover was understated on exactly the dates the policy did the most trading.

The policy is now HOLD_THROUGH_ABSENCE: an absent bar means the position is held and marked
at its last price (return 0, weight not redistributed), the benchmark uses the same rule, and
costs are charged on the weights actually held. RENORMALIZE_PRESENT keeps the old behaviour
for cross-checks only and is labelled NON_TRADABLE; no reported book uses it.

These pins use only the module's own helpers, no panel, no network.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.class_risk_parity import (HOLD_THROUGH_ABSENCE, MAX_CLASS_W, MISSING_POLICY,
                                     NON_TRADABLE, REBAL_COST, RENORMALIZE_PRESENT,
                                     book_returns, cap_weights, cap_weights_row, eval_window,
                                     inv_vol_weights)

CAP = MAX_CLASS_W


def test_old_clip_then_normalise_could_exceed_the_cap():
    """The shipped method, kept verbatim, violates the documented cap on this input."""
    w = pd.DataFrame([[0.97, 0.02, 0.01]], columns=["a", "b", "c"])
    old = w.div(w.sum(axis=1), axis=0).clip(upper=CAP)
    old = old.div(old.sum(axis=1), axis=0)
    assert float(old.to_numpy().max()) > CAP + 1e-9, "fixture no longer exercises the defect"


def test_cap_is_enforced_when_it_binds():
    fixed, feasible = cap_weights_row([0.97, 0.02, 0.01], CAP)
    assert feasible is True
    assert abs(float(fixed.max()) - CAP) < 1e-9, fixed
    assert abs(float(fixed.sum()) - 1.0) < 1e-9, fixed


def test_cap_leaves_a_non_binding_row_alone():
    fixed, feasible = cap_weights_row([1.0, 1.0, 1.0], CAP)
    assert feasible is True
    assert np.allclose(fixed, [1 / 3, 1 / 3, 1 / 3])


def test_infeasible_cap_falls_back_to_equal_weight_and_says_so():
    """Two classes with a 0.40 cap cannot sum to 1: say so instead of violating the cap."""
    fixed, feasible = cap_weights_row([0.9, 0.1], CAP)
    assert feasible is False
    assert np.allclose(fixed, [0.5, 0.5])


def test_cap_infeasibility_is_reported_not_hidden():
    """Feasibility must survive into the output, not only into a helper's return value."""
    out = cap_weights(pd.DataFrame([[0.9, 0.1], [0.6, 0.4]], columns=["A", "B"]), CAP)
    assert out.attrs["cap_feasible"] is False
    assert out.attrs["cap_infeasible_rows"] == 2
    assert out.attrs["cap_infeasible_first"] == "0"
    assert out.attrs["min_classes_per_row"] == 2
    ok = cap_weights(pd.DataFrame([[1.0, 1.0, 1.0]], columns=list("abc")), CAP)
    assert ok.attrs["cap_feasible"] is True
    assert ok.attrs["cap_infeasible_rows"] == 0


def test_inv_vol_weights_respect_the_cap_on_a_low_vol_sleeve():
    """End to end through the real weighting path, including the monthly rebalance."""
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2022-01-03", periods=400)
    R = pd.DataFrame({
        "flat": rng.normal(0.0005, 0.0005, len(idx)),   # tiny vol -> wants ~all the weight
        "mid": rng.normal(0.0004, 0.010, len(idx)),
        "wild": rng.normal(0.0002, 0.030, len(idx)),
    }, index=idx)
    w = inv_vol_weights(R)
    live = w[w.sum(axis=1) > 0]
    assert len(live) > 0, "no rows were weighted"
    assert float(live.to_numpy().max()) <= CAP + 1e-9, "a class exceeded the advertised cap"
    assert np.allclose(live.sum(axis=1), 1.0, atol=1e-9)


def test_sparse_row_holds_the_position_instead_of_renormalising():
    """Absent bar = closed market: hold and mark at last price, do not move the capital."""
    idx = pd.bdate_range("2024-01-01", periods=2)
    R = pd.DataFrame({"A": [0.01, 0.02], "B": [0.00, np.nan]}, index=idx)
    w = pd.DataFrame({"A": [0.5, 0.5], "B": [0.5, 0.5]}, index=idx)

    new = book_returns(w, R, rebal_cost=0.0, policy=HOLD_THROUGH_ABSENCE)
    assert abs(float(new["gross"].iloc[1]) - 0.01) < 1e-12, new["gross"].tolist()
    assert abs(float(new["weights"].iloc[1]["A"]) - 0.5) < 1e-12
    assert abs(float(new["weights"].iloc[1]["B"]) - 0.5) < 1e-12
    assert abs(float(new["exposure"].iloc[1]) - 0.5) < 1e-12

    # the old mode reads that same row as 100% A, i.e. it liquidated a closed market
    old = book_returns(w, R, rebal_cost=0.0, policy=RENORMALIZE_PRESENT)
    assert abs(float(old["gross"].iloc[1]) - 0.02) < 1e-12
    assert abs(float(old["weights"].iloc[1]["A"]) - 1.0) < 1e-12


def test_effective_weight_cannot_exceed_the_cap_when_one_sleeve_prints():
    """The case the reviewer raised: one present sleeve must not become 100% of the book."""
    idx = pd.bdate_range("2024-01-01", periods=2)
    cols = list("ABCDEFG")
    R = pd.DataFrame({c: [0.01, (0.01 if c == "A" else np.nan)] for c in cols}, index=idx)
    w = pd.DataFrame({c: [1.0 / 7, 1.0 / 7] for c in cols}, index=idx)

    new = book_returns(w, R, rebal_cost=0.0, policy=HOLD_THROUGH_ABSENCE)
    assert float(new["weights"].to_numpy().max()) <= CAP + 1e-9
    assert abs(float(new["weights"].iloc[1].sum()) - 1.0) < 1e-12

    # and the defect the reviewer described is still demonstrable in the old mode
    old = book_returns(w, R, rebal_cost=0.0, policy=RENORMALIZE_PRESENT)
    assert float(old["weights"].to_numpy().max()) > CAP + 1e-9


def test_renormalize_mode_is_labelled_non_tradable():
    assert MISSING_POLICY == HOLD_THROUGH_ABSENCE
    assert RENORMALIZE_PRESENT in NON_TRADABLE
    assert "analytic" in NON_TRADABLE[RENORMALIZE_PRESENT].lower()


def test_benchmark_and_book_use_one_exposure_rule():
    """The benchmark is the same bet as an equal-weight book, on every date."""
    idx = pd.bdate_range("2024-01-01", periods=4)
    R = pd.DataFrame({"A": [0.01, -0.02, 0.03, np.nan],
                      "B": [0.00, 0.04, np.nan, 0.01],
                      "C": [0.02, np.nan, -0.01, 0.05]}, index=idx)
    w = pd.DataFrame(1.0 / 3, index=idx, columns=R.columns)
    res = book_returns(w, R, rebal_cost=0.0)
    bench = R.fillna(0.0).mean(axis=1)
    assert float(res["gross"].iloc[0]) == 0.0        # not invested yet on the first row
    assert np.allclose(res["gross"].iloc[1:].to_numpy(), bench.iloc[1:].to_numpy()), (
        res["gross"].tolist(), bench.tolist())


def test_turnover_is_not_free_when_the_allocation_changes_every_day():
    """Nominal weights unchanged, but an absent bar must not imply a costless reallocation."""
    idx = pd.bdate_range("2024-01-01", periods=4)
    R = pd.DataFrame({"A": [0.01, 0.01, 0.01, 0.01],
                      "B": [0.01, np.nan, 0.01, np.nan]}, index=idx)
    w = pd.DataFrame({"A": [0.5] * 4, "B": [0.5] * 4}, index=idx)

    hold = book_returns(w, R, rebal_cost=REBAL_COST)
    assert abs(float(hold["turnover"].iloc[1:].sum())) < 1e-12, hold["turnover"].tolist()
    assert abs(float(hold["cost"].iloc[1:].sum())) < 1e-15

    # The renormalising mode does not change the TARGET, so it must be caught on the weights
    # actually held: they move every day the roster of open markets changes, which is exactly
    # why that mode is labelled NON_TRADABLE rather than costed.
    old = book_returns(w, R, rebal_cost=REBAL_COST, policy=RENORMALIZE_PRESENT)
    held = old["weights"]
    assert float(held.diff().abs().sum(axis=1).iloc[2:].sum()) > 0.5, held.to_dict()
    # the holding mode buys once and then never moves again: an absent bar is a held position
    assert abs(float(hold["weights"].diff().abs().sum(axis=1).iloc[2:].sum())) < 1e-12


def test_rebalance_cost_is_charged_on_the_weights_actually_held():
    idx = pd.bdate_range("2024-01-01", periods=2)
    R = pd.DataFrame({"A": [0.0, 0.0], "B": [0.0, 0.0]}, index=idx)
    w = pd.DataFrame({"A": [0.5, 1.0], "B": [0.5, 0.0]}, index=idx)
    res = book_returns(w, R, rebal_cost=REBAL_COST)
    assert abs(float(res["turnover"].iloc[1]) - 1.0) < 1e-12
    assert abs(float(res["cost"].iloc[1]) - REBAL_COST) < 1e-12
    assert abs(float(res["net"].iloc[1]) + REBAL_COST) < 1e-12


def test_fully_present_row_is_unchanged():
    """Where every class has a bar the policy is a no-op: (wmat * R).sum(axis=1)."""
    idx = pd.bdate_range("2024-01-01", periods=3)
    R = pd.DataFrame({"A": [0.01, -0.02, 0.03], "B": [0.00, 0.04, -0.01]}, index=idx)
    w = pd.DataFrame({"A": [0.6, 0.6, 0.6], "B": [0.4, 0.4, 0.4]}, index=idx)
    res = book_returns(w, R, rebal_cost=0.0)
    # row 0 establishes the position from cash (nothing is held before it), so the
    # no-op claim is about the rows where the book is actually invested
    assert float(res["gross"].iloc[0]) == 0.0
    assert np.allclose(res["gross"].iloc[1:].to_numpy(), (w * R).sum(axis=1).iloc[1:].to_numpy())


def test_a_row_with_no_bars_returns_zero_not_nan():
    idx = pd.bdate_range("2024-01-01", periods=2)
    R = pd.DataFrame({"A": [0.01, np.nan], "B": [0.02, np.nan]}, index=idx)
    w = pd.DataFrame({"A": [0.5, 0.5], "B": [0.5, 0.5]}, index=idx)
    res = book_returns(w, R, rebal_cost=0.0)
    assert not res["gross"].isna().any()
    assert float(res["gross"].iloc[1]) == 0.0


def test_reported_book_starts_when_every_sleeve_exists():
    """A sleeve that had not listed must not be handed capital to earn 0."""
    idx = pd.bdate_range("2024-01-01", periods=5)
    R = pd.DataFrame({"A": [0.01] * 5,
                      "B": [np.nan, np.nan, 0.01, 0.01, 0.01]}, index=idx)
    win, start, first = eval_window(R)
    assert start == idx[2]
    assert len(win) == 3
    assert first["B"] == "2024-01-03"


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok   %s" % name)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s: %s" % (name, exc))
    print("%d failed" % fails)
    sys.exit(1 if fails else 0)
