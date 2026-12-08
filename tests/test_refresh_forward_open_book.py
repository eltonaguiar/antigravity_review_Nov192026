#!/usr/bin/env python3
"""Acceptance cases for the open-book disclosure on the forward-test table.

The defect these pin: docs/strategies.html listed an open forward leg as
`EURUSD=X LONG` and nothing else, while docs/forward_progress.json measured that
leg's mark and unrealized return. KYT-05 carried SIX open legs averaging -4.4%
(worst -6.1%, oldest 169 days) beside a closed-trade gate that cannot see any of
them. A rule that only closes winners therefore reads clean on the page.

The renderer must publish, for every row that holds an open leg: the book's mean and
worst unrealized return, the oldest leg's age, the mark date, and each leg's own
return and age - or UNKNOWN where the artifact carries no number, never 0.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import refresh_forward_tables as R  # noqa: E402


def _leg(symbol, side, entry, mark_date, m, unreal):
    return {"symbol": symbol, "side": side, "entry_ts": entry, "mark_date": mark_date,
            "mark": m, "unrealized_pct": unreal}


def _test(tid, opens):
    return {"id": tid, "family": "z_fade", "params": {"lookback": 200, "threshold": 1.0},
            "forward_start": "2026-12-03",
            "gate": {"min_n": 100, "pf_min": 1.2, "t_min": 2.24},
            "realized": {"n": 0, "mean_net_pct": None, "t": None, "pf": None,
                         "open_positions": opens},
            "verdict": "INSUFFICIENT_N (0/100 closed forward trades)"}


def test_open_book_aggregates_measured_legs():
    """A: mean/worst/oldest come from the legs' own measured fields."""
    opens = [_leg("EURUSD=X", "LONG", "2026-09-17", "2026-12-08", 1.0866, -5.2646),
             _leg("GBPUSD=X", "LONG", "2026-12-01", "2026-12-08", 1.2983, -2.2085)]
    book = R.open_book(opens)
    assert book["n"] == 2
    assert abs(book["mean_unrealized_pct"] - (-3.73655)) < 1e-9
    assert book["worst_unrealized_pct"] == -5.2646
    assert book["oldest_age_days"] == 82      # 2026-09-17 -> 2026-12-08
    assert book["mark_date"] == "2026-12-08"
    assert book["incomplete"] == 0


def test_open_cell_publishes_return_and_age_per_leg():
    """B: the cell a reader sees names the return and the age, not just the ticker."""
    cell = R.open_cell("KYT-05", [_leg("NZDUSD=X", "LONG", "2026-09-16", "2026-12-08",
                                       0.540278, -6.0598)])
    assert "data-open-book='KYT-05'" in cell
    assert "-6.060%" in cell
    assert "83d" in cell
    assert "NZDUSD=X LONG" in cell
    assert "2026-12-08" in cell


def test_missing_mark_is_unknown_not_zero():
    """C: an unmeasured leg prints UNKNOWN and is named - it is never counted as flat."""
    opens = [{"symbol": "EURUSD=X", "side": "LONG", "entry_ts": "2026-09-17"}]
    book = R.open_book(opens)
    assert book["mean_unrealized_pct"] is None and book["incomplete"] == 1
    cell = R.open_cell("T1", opens)
    assert "UNKNOWN" in cell
    assert "0.000%" not in cell
    warnings = R.open_book_warnings([_test("T1", opens)])
    assert warnings and "printed UNKNOWN, not 0" in warnings[0]


def test_block_refuses_to_hide_an_open_leg():
    """D: a block that lists open legs without the book line is refused, not published."""
    tests = [_test("T1", [_leg("EURUSD=X", "LONG", "2026-09-17", "2026-12-08", 1.08, -5.2)])]
    fp = {"generated_at": "2026-12-08T00:00:00Z", "caveats": []}
    good = R.block_a(fp, tests, {})
    assert "data-open-book='T1'" in good

    saved = R.table_a_rows
    try:
        R.table_a_rows = lambda tests, bars: "<tr><td>T1</td><td>EURUSD=X LONG</td></tr>"
        try:
            R.block_a(fp, tests, {})
        except SystemExit as e:
            assert "open-book disclosure missing" in str(e)
        else:
            raise AssertionError("block_a published a row's open leg without the book line")
    finally:
        R.table_a_rows = saved


def test_published_page_carries_the_measured_open_book():
    """E: the shipped artifact's open legs are on the page with their measured numbers."""
    fp = R.load(R.FP)
    registry = R.load_registry(R.KPR)
    skip = R.superseded_ids(registry)
    tests = [t for t in (fp.get("tests") or []) if t.get("id") not in skip]
    bars = R.family_bars(registry)
    block = R.block_a(fp, tests, bars)
    for t in tests:
        book = R.open_book((t.get("realized") or {}).get("open_positions"))
        if not book["n"]:
            continue
        marker = "data-open-book='%s'" % t["id"]
        assert marker in block, marker
        assert R._fmt_pct(book["mean_unrealized_pct"]) in block
        if book["oldest_age_days"] is not None:
            assert R._fmt_age(book["oldest_age_days"]) in block
