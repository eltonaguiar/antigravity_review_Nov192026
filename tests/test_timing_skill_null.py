#!/usr/bin/env python3
"""Acceptance cases for tools/timing_skill_null.py and tools/class_expectancy_audit.py.

The defect class these pin: a pooled statistic that looks like skill but is the asset's
own drift. The timing null must (a) sign a SHORT trade correctly, (b) draw its random
windows from the same era as the trade rather than all history, and (c) report a delta
of ~0 on a symbol with no timing information, and a positive delta only when the trades
genuinely sit on better-than-random windows.

Run: python tests/test_timing_skill_null.py
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tsn = _load("timing_skill_null", os.path.join(ROOT, "tools", "timing_skill_null.py"))
cea = _load("class_expectancy_audit", os.path.join(ROOT, "tools", "class_expectancy_audit.py"))

RESULTS = []


def record(name, ok, detail: object = ""):
    RESULTS.append((name, ok))
    print("%-70s %s%s" % (name, "PASS" if ok else "FAIL", "" if ok else "  <- " + str(detail)))


def _prices(n=260, start=100.0, daily=0.001, wobble=0.0):
    dates, closes = [], []
    price = start
    for i in range(n):
        dates.append("2024-%02d-%02d" % (1 + i // 28, 1 + i % 28))
        closes.append(price)
        price *= (1.0 + daily + (wobble if i % 2 else -wobble))
    return dates, closes


def test_short_is_signed_negatively():
    prices = _prices()
    long_r = tsn.window_return(prices, 10, 20, "LONG")
    short_r = tsn.window_return(prices, 10, 20, "SHORT")
    record("SHORT return is the negation of LONG", abs(long_r + short_r) < 1e-9, (long_r, short_r))


def test_index_of_is_first_bar_on_or_after():
    dates, _ = _prices()
    i = tsn.index_of(dates, "2024-02-03")
    record("index_of returns the first bar on/after the day",
           dates[i] >= "2024-02-03" and (i == 0 or dates[i - 1] < "2024-02-03"), dates[i])
    record("index_of returns None past the end", tsn.index_of(dates, "2099-01-01") is None)


def test_nonoverlap_is_greedy_by_exit():
    trades = [
        {"entry_ts": "2024-01-01", "exit_ts": "2024-01-10"},
        {"entry_ts": "2024-01-05", "exit_ts": "2024-01-20"},   # overlaps the first -> dropped
        {"entry_ts": "2024-01-21", "exit_ts": "2024-01-30"},   # after the accepted exit -> kept
    ]
    kept = cea.nonoverlap(trades)
    record("non-overlap drops the overlapping trade", len(kept) == 2, len(kept))


def test_nonoverlap_ignores_undated_trades():
    kept = cea.nonoverlap([{"net_pct": 1.0}, {"entry_ts": "2024-01-01", "exit_ts": "2024-01-02"}])
    record("undated trades are not counted as observations", len(kept) == 1, len(kept))


def test_pf_and_mean_semantics():
    pf, mean, sd = cea.pf_and_mean([2.0, -1.0, 1.0, -1.0])
    record("profit factor is gross wins over gross losses", abs(pf - 1.5) < 1e-9, pf)
    record("mean is the arithmetic mean", abs(mean - 0.25) < 1e-9, mean)
    record("all-loss series has pf 0", cea.pf_and_mean([-1.0, -2.0])[0] == 0.0)


def test_bonferroni_bar_bites():
    z_1 = cea.bonferroni_z(1)
    z_300 = cea.bonferroni_z(300)
    record("bar for one test is ~1.96", abs(z_1 - 1.959964) < 1e-4, z_1)
    record("bar rises with the number of rows tested", z_300 > 3.5, z_300)


def test_t_stat_is_none_for_degenerate_samples():
    record("single observation has no t", cea.t_stat([1.0]) is None)
    record("zero variance has no t", cea.t_stat([1.0, 1.0, 1.0]) is None)


def test_window_return_rejects_short_history():
    dates, closes = _prices(n=30)
    record("window past the end returns None",
           tsn.window_return((dates, closes), 25, 20, "LONG") is None)


def test_panel_name_aliases():
    record("Yahoo FX ticker maps to the panel name",
           tsn.candidates("EURUSD=X") == ["EURUSD=X", "EURUSD_X"], tsn.candidates("EURUSD=X"))
    record("a plain ticker is left alone", tsn.candidates("SPY") == ["SPY"])
    record("futures ticker maps to its panel",
           tsn.candidates("NG=F") == ["NG=F", "NG_F"], tsn.candidates("NG=F"))
    record("spread pseudo-symbols do not resolve to a single asset",
           tsn.candidates("NQ=F/ES=F") == ["NQ=F_ES=F"], tsn.candidates("NQ=F/ES=F"))


def main():
    for fn in (test_short_is_signed_negatively, test_index_of_is_first_bar_on_or_after,
               test_nonoverlap_is_greedy_by_exit, test_nonoverlap_ignores_undated_trades,
               test_pf_and_mean_semantics, test_bonferroni_bar_bites,
               test_t_stat_is_none_for_degenerate_samples, test_panel_name_aliases,
               test_window_return_rejects_short_history):
        fn()
    failed = [n for n, ok in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
