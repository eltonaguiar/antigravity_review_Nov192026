"""Regression pins for the cross-class books (tools/class_risk_parity.py).

Two defects shipped with the 2026-12-13 "inverse-vol does not dominate equal weight" note:

  A. MAX_CLASS_W was not enforced. inv_vol_weights() clipped at 0.40 and then divided
     by the row sum, which rescales the clipped weights straight back above 0.40 - so the
     "no class above 40%" sentence next to the table could not be guaranteed by the code
     that produced it. Measured on the repo's own panel: 1173/1732 rows over 0.40, max 56.3%.

  B. The books and the benchmark were not the same bet. The benchmark is H.mean(axis=1),
     the mean over the classes that have a bar that row; the books were (wmat * R).sum(axis=1),
     which skips a missing class without renormalising. A date where only crypto prints is
     100% crypto for the benchmark and w_crypto for the book. Missing-bar policy is now
     explicit: a row is renormalised over the weights that have a bar.

These pins use only the module's own helpers, no panel, no network.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.class_risk_parity import (MAX_CLASS_W, REBAL_COST, book_returns, cap_weights,
                                     cap_weights_row, inv_vol_weights)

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


def test_sparse_row_is_the_benchmark_bet_not_a_partial_one():
    """A date where one class has no bar must not silently de-lever the book."""
    idx = pd.bdate_range("2024-01-01", periods=4)
    R = pd.DataFrame({"A": [0.01, 0.01, 0.01, 0.01],
                      "B": [0.00, np.nan, 0.00, np.nan]}, index=idx)
    w = pd.DataFrame({"A": [0.5] * 4, "B": [0.5] * 4}, index=idx)
    net, gross, turn, exposure = book_returns(w, R, rebal_cost=0.0)
    bench = R.mean(axis=1)                      # the PR's benchmark: mean over available
    assert np.allclose(gross.to_numpy(), bench.to_numpy()), (gross.tolist(), bench.tolist())
    # the second row is B-missing: exposure is 0.5, and the return must be A's 1%, not 0.5%
    assert abs(float(exposure.iloc[1]) - 0.5) < 1e-12
    assert abs(float(gross.iloc[1]) - 0.01) < 1e-12


def test_fully_present_row_is_unchanged():
    """Where every class has a bar this must equal the old (wmat * R).sum(axis=1)."""
    idx = pd.bdate_range("2024-01-01", periods=3)
    R = pd.DataFrame({"A": [0.01, -0.02, 0.03], "B": [0.00, 0.04, -0.01]}, index=idx)
    w = pd.DataFrame({"A": [0.6, 0.6, 0.6], "B": [0.4, 0.4, 0.4]}, index=idx)
    net, gross, _t, _e = book_returns(w, R, rebal_cost=0.0)
    assert np.allclose(gross.to_numpy(), (w * R).sum(axis=1).to_numpy())


def test_a_row_with_no_bars_returns_zero_not_nan():
    idx = pd.bdate_range("2024-01-01", periods=2)
    R = pd.DataFrame({"A": [0.01, np.nan], "B": [0.02, np.nan]}, index=idx)
    w = pd.DataFrame({"A": [0.5, 0.5], "B": [0.5, 0.5]}, index=idx)
    net, gross, _t, _e = book_returns(w, R, rebal_cost=0.0)
    assert not gross.isna().any()
    assert float(gross.iloc[1]) == 0.0


def test_rebalance_cost_is_charged_on_nominal_weight_turnover():
    idx = pd.bdate_range("2024-01-01", periods=2)
    R = pd.DataFrame({"A": [0.0, 0.0], "B": [0.0, 0.0]}, index=idx)
    w = pd.DataFrame({"A": [0.5, 1.0], "B": [0.5, 0.0]}, index=idx)
    net, _g, turn, _e = book_returns(w, R, rebal_cost=REBAL_COST)
    assert abs(float(turn.iloc[1]) - 1.0) < 1e-12
    assert abs(float(net.iloc[1]) + REBAL_COST) < 1e-12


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
