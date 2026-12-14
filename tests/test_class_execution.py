"""Regression pins for ELIGIBILITY, EXECUTION and --write (2026-12-14, third correction).

Three defects were still live in tools/class_risk_parity.py after the calendar correction:

  A. ELIGIBILITY. ``class_series`` filled the decided weight with 0 and then applied the
     risk-free carry to it, so a symbol that had not been modelled yet - or had not listed
     yet - still emitted a plain cash return every day. That is a number, not a NaN, and
     ``eval_window`` takes its start from the first non-NaN cell per class, so an unavailable
     sleeve was counted as available and the window could open years before it existed.

  B. EXECUTION. The reported ``rebalance_timing`` said a closed-market order fills at the next
     open, but the code changed the weight on the union-calendar row and charged the trade
     there. A month-end Saturday put an equity order in on a day the equity market was shut.

  C. --write. The refusal to overwrite the published artifact printed a message and returned
     normally, so a caller or a CI step saw exit 0.

Row 0 convention: the book holds nothing before the first row, so row 0 buys the whole target
and pays for it. Every pin below is stated against that convention.
"""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.class_risk_parity import (book_returns, deferred_fill, eval_window,
                                     sleeve_returns, write_artifact)

RF = 2e-4


# ---------------------------------------------------------------- A. eligibility
def test_unmodelled_sleeve_produces_nothing_instead_of_cash():
    cal = pd.date_range("2023-01-01", periods=10, freq="D")
    w = pd.Series([np.nan] * 4 + [0.5] * 6, index=cal)   # no model row before index 4
    r = pd.Series(0.01, index=cal)                        # it DOES print prices all along
    out = sleeve_returns(w, r, pd.Series(True, index=cal), 0.0, RF)
    assert out.iloc[:5].isna().all(), out.tolist()        # nothing before it could be held
    assert not out.iloc[5:].isna().any(), out.tolist()
    assert abs(float(out.iloc[5]) - (0.5 * 0.01 + 0.5 * RF)) < 1e-15


def test_the_shipped_zero_fill_paid_cash_for_a_sleeve_that_did_not_exist():
    """Counter-example: the old construction put a number on every pre-eligibility row."""
    cal = pd.date_range("2023-01-01", periods=10, freq="D")
    w = pd.Series([np.nan] * 4 + [0.5] * 6, index=cal)
    r = pd.Series(0.01, index=cal)
    legacy_w = w.fillna(0.0)
    legacy = legacy_w * r + (1.0 - legacy_w) * RF      # w=0 -> "all cash" -> full carry
    assert abs(float(legacy.iloc[0]) - RF) < 1e-15
    out = sleeve_returns(w, r, pd.Series(True, index=cal), 0.0, RF)
    assert np.isnan(float(out.iloc[0]))


def test_a_listed_but_out_of_sample_sleeve_is_also_unavailable():
    cal = pd.date_range("2023-01-01", periods=6, freq="D")
    w = pd.Series(0.5, index=cal)
    oos = pd.Series([False, False, True, True, True, True], index=cal)
    out = sleeve_returns(w, pd.Series(0.01, index=cal), oos, 0.0, RF)
    assert out.iloc[:3].isna().all(), out.tolist()
    assert not out.iloc[3:].isna().any()


def test_eval_window_starts_at_eligibility_not_at_the_first_price():
    cal = pd.date_range("2023-01-01", periods=12, freq="D")
    oos = pd.Series(True, index=cal)
    a = sleeve_returns(pd.Series(0.5, index=cal), pd.Series(0.001, index=cal), oos, 0.0, 0.0)
    wb = pd.Series([np.nan] * 6 + [0.5] * 6, index=cal)
    b = sleeve_returns(wb, pd.Series(0.001, index=cal), oos, 0.0, 0.0)
    win, start, first = eval_window(pd.DataFrame({"A": a, "B": b}), warmup=2)
    assert first["B"] == str(cal[7].date())      # first row B can actually be held
    assert start == cal[9]                       # ... plus the 2-row warm-up
    assert len(win) == 3


# ---------------------------------------------------------------- B. execution
def _mask():
    cal = pd.date_range("2024-08-29", "2024-09-03", freq="D")   # 2024-08-31 is a Saturday
    open_mask = pd.DataFrame({"EQUITY": [True, True, False, False, True, True],
                              "CRYPTO": [True, True, True, True, True, True]}, index=cal)
    target = pd.DataFrame({"EQUITY": [0.5] * 6, "CRYPTO": [0.5] * 6}, index=cal)
    target.iloc[2:] = [0.3, 0.7]                                # decided on the Saturday
    return cal, open_mask, target


def test_month_end_saturday_cannot_trade_equity():
    cal, open_mask, target = _mask()
    filled = deferred_fill(target, open_mask)
    sat, mon = pd.Timestamp("2024-08-31"), pd.Timestamp("2024-09-02")
    assert abs(float(filled.loc[sat, "CRYPTO"]) - 0.7) < 1e-12    # crypto is open: fills
    assert abs(float(filled.loc[sat, "EQUITY"]) - 0.5) < 1e-12    # shut: still the old weight
    assert abs(float(filled.loc[mon, "EQUITY"]) - 0.3) < 1e-12    # fills at Monday's print


def test_the_cost_is_charged_where_the_fill_happens():
    cal, open_mask, target = _mask()
    R = pd.DataFrame(0.0, index=cal, columns=["EQUITY", "CRYPTO"])
    res = book_returns(target, R, open_mask=open_mask)
    turn = res["turnover"]
    assert abs(float(turn.loc["2024-08-29"]) - 1.0) < 1e-12   # buy-in of the whole book
    assert abs(float(turn.loc["2024-08-31"]) - 0.2) < 1e-12   # crypto leg only
    assert abs(float(turn.loc["2024-09-02"]) - 0.2) < 1e-12   # equity leg, on Monday
    assert abs(float(turn.loc["2024-09-01"])) < 1e-12         # Sunday: nothing traded


def test_the_shipped_union_row_charged_the_equity_leg_on_the_saturday():
    """Counter-example: cost on |target.diff()| charged every leg on every union row."""
    _, _, target = _mask()
    old_turn = target.diff().abs().sum(axis=1)
    assert abs(float(old_turn.loc["2024-08-31"]) - 0.4) < 1e-12   # both legs, shut market


def test_without_an_open_mask_the_fill_is_immediate():
    _, _, target = _mask()
    filled = deferred_fill(target, None)
    assert np.allclose(filled.to_numpy(), target.to_numpy())


def test_a_pending_order_never_fills_on_a_shut_market():
    cal = pd.date_range("2024-08-29", "2024-09-03", freq="D")
    shut = pd.Series(False, index=cal)
    shut.loc[["2024-08-31", "2024-09-01"]] = True          # the weekend is shut
    open_mask = pd.DataFrame({"EQUITY": (~shut).to_numpy()}, index=cal)
    target = pd.DataFrame({"EQUITY": [0.2, 0.2, 0.9, 0.9, 0.9, 0.9]}, index=cal)
    filled = deferred_fill(target, open_mask)
    for d in ("2024-08-31", "2024-09-01"):
        assert abs(float(filled.loc[d, "EQUITY"]) - 0.2) < 1e-12


# ---------------------------------------------------------------- C. --write
def test_write_refusal_fails_nonzero():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "class_risk_parity.json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("{}")
    try:
        write_artifact({"x": 1}, path)
    except SystemExit as exc:
        assert exc.code == 2, exc.code
    else:
        raise AssertionError("write_artifact must exit nonzero, not print and return")


def test_the_explicit_overwrite_still_writes():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "class_risk_parity.json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("{}")
    assert write_artifact({"x": 1}, path, True, True) is True
    assert json.load(open(path, encoding="utf-8")) == {"x": 1}


def test_no_write_flag_touches_nothing():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "class_risk_parity.json")
    assert write_artifact({"x": 1}, path, False, False) is False
    assert not os.path.exists(path)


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
