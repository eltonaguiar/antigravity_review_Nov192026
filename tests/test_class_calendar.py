"""Regression pins for the cross-class CALENDAR and ANNUALISATION (2026-12-14).

Two defects were still live in tools/class_risk_parity.py after the missing-bar correction:

  A. TIMING. Every sleeve's return was its own ``ret_next`` (``r.shift(-1)`` on that
     symbol's bars) and the sleeves were then unioned. On one row the equity sleeve's
     Friday cell was therefore the whole Friday->Monday gap (3 calendar days) while the
     crypto sleeve's Friday cell was Friday->Saturday (1 day). Summing those two cells as
     "the Friday return" mixes a 3-day move with a 1-day move and books the equity weekend
     on the wrong date, so the Sharpe and the drawdown path belong to a series that never
     existed.

  B. ANNUALISATION. CAGR/Sharpe/turnover used 252 observations/year while the union
     calendar carries a row per crypto weekend (~366). 366 rows read as 366/252 = 1.45
     years: CAGR comes out low and Sharpe low by sqrt(252/366) = 0.83x.

Both pins use only the module's own helpers: no panel, no network.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.class_risk_parity import (CALENDAR_POLICY, aligned_one_day,
                                     calendar_aligned_returns, may_write, perf_cal,
                                     periods_per_year)


def _prices():
    """Equity trades Mon-Fri and gaps 2% over each weekend; crypto prints all 7 days."""
    cal = pd.date_range("2022-01-03", "2022-02-28", freq="D")
    eq, px = {}, 100.0
    for d in cal:
        if d.day_of_week < 5:
            px *= 1.02 if d.day_of_week == 0 else 1.0005
            eq[d] = px
    cx, px = {}, 100.0
    for d in cal:
        px *= 1.001
        cx[d] = px
    return pd.Series(eq), pd.Series(cx), cal


def test_friday_row_carries_one_calendar_day_not_three():
    eq, cx, cal = _prices()
    R = calendar_aligned_returns({"EQUITY": eq, "CRYPTO": cx}, cal)
    fri, mon = pd.Timestamp("2022-01-07"), pd.Timestamp("2022-01-10")
    # the Friday row is ONE calendar day for both sleeves
    assert abs(float(R.loc[fri, "EQUITY"]) - 0.0005) < 1e-12
    assert abs(float(R.loc[fri, "CRYPTO"]) - 0.001) < 1e-12
    # the weekend gap is booked on MONDAY, where it happened
    assert abs(float(R.loc[mon, "EQUITY"]) - 0.02) < 1e-12
    # Sat/Sun are held, no print: 0 for equity, one day for crypto
    for d in (pd.Timestamp("2022-01-08"), pd.Timestamp("2022-01-09")):
        assert float(R.loc[d, "EQUITY"]) == 0.0
        assert abs(float(R.loc[d, "CRYPTO"]) - 0.001) < 1e-12


def test_the_old_construction_did_book_three_days_on_friday():
    """Counter-example: the shipped Friday cell equals the Fri->Mon gap, not one day."""
    eq, _, _ = _prices()
    old = eq.pct_change().shift(-1)
    fri = pd.Timestamp("2022-01-07")
    assert abs(float(old.loc[fri]) - 0.02) < 1e-12        # 3 calendar days
    assert abs(float(old.loc[fri]) - 0.0005) > 1e-6       # not 1 day


def test_every_aligned_row_is_one_calendar_day():
    eq, cx, cal = _prices()
    R = calendar_aligned_returns({"EQUITY": eq, "CRYPTO": cx}, cal)
    assert np.allclose(R["CRYPTO"].iloc[1:].to_numpy(), 0.001)
    # compounding the equity rows reproduces the price ratio exactly
    assert abs(float((1 + R["EQUITY"].fillna(0)).prod()) - eq.iloc[-1] / eq.iloc[0]) < 1e-12


def test_month_boundary_does_not_create_a_multi_day_row():
    _, cx, cal = _prices()
    R = calendar_aligned_returns({"CRYPTO": cx}, cal)
    for boundary in ("2022-01-31", "2022-02-01"):
        d = pd.Timestamp(boundary)
        if d in R.index:
            assert abs(float(R.loc[d, "CRYPTO"]) - 0.001) < 1e-12


def test_nan_before_first_print_so_absence_is_not_flat():
    cal = pd.date_range("2024-01-01", periods=5, freq="D")
    px = pd.Series({pd.Timestamp("2024-01-03"): 100.0, pd.Timestamp("2024-01-04"): 101.0,
                    pd.Timestamp("2024-01-05"): 101.0})
    r = aligned_one_day(px, cal)
    assert r.iloc[0:3].isna().all()          # did not exist / no prior price
    assert abs(float(r.iloc[3]) - 0.01) < 1e-12
    assert float(r.iloc[4]) == 0.0           # held, no print


def test_perf_annualises_on_elapsed_time_not_252():
    cal = pd.date_range("2021-01-01", "2021-12-30", freq="D")   # 364 rows, 363 days
    d = pd.Series(np.random.default_rng(11).normal(3e-4, 1e-3, len(cal)), index=cal)
    st = perf_cal(d)
    years = (cal[-1] - cal[0]).days / 365.25
    eq = float((1 + d).prod())
    want = (eq ** (1.0 / years) - 1) * 100
    assert abs(st["cagr_pct"] - round(want, 2)) < 0.02, (st["cagr_pct"], want)
    assert abs(st["cagr_pct"] - (eq ** (252.0 / len(d)) - 1) * 100) > 1.0
    assert 350 < st["periods_per_year"] < 370


def test_periods_per_year_tracks_its_calendar():
    wk = pd.bdate_range("2021-01-01", "2021-12-31")
    daily = pd.date_range("2021-01-01", "2021-12-31", freq="D")
    assert 240 < periods_per_year(wk) < 270
    assert 360 < periods_per_year(daily) < 368
    assert periods_per_year(wk) < periods_per_year(daily)


def test_a_real_trading_year_still_reports_about_252():
    days = pd.date_range("2021-01-01", "2021-12-31", freq="D")
    hol = pd.to_datetime(["2021-01-01", "2021-01-18", "2021-02-15", "2021-04-02",
                          "2021-05-31", "2021-07-05", "2021-09-06", "2021-11-25",
                          "2021-12-24"])
    cal = days[(days.day_of_week < 5) & (~days.isin(hol))]
    assert 248 <= len(cal) <= 254
    assert 248 < periods_per_year(cal) < 258


def test_sharpe_gap_is_exactly_the_sqrt_ratio():
    cal = pd.date_range("2021-01-01", "2021-12-30", freq="D")
    d = pd.Series(np.random.default_rng(12).normal(3e-4, 1e-3, len(cal)), index=cal)
    st = perf_cal(d)
    sr_252 = float(d.mean()) / float(d.std()) * np.sqrt(252.0)
    assert abs(st["sharpe"] / sr_252 - np.sqrt(st["periods_per_year"] / 252.0)) < 1e-2


def test_calendar_policy_is_named_in_the_output():
    assert CALENDAR_POLICY == "calendar_aligned_one_day_per_row"


def test_write_cannot_silently_replace_the_published_artifact():
    assert may_write(True, True, False) is False
    assert may_write(True, True, True) is True
    assert may_write(False, True, False) is True
    assert may_write(True, False, True) is False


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
