"""Tests for the composite / pair fill convention (tools/composite_symbols.py).

The convention exists because 675 canonical fills carry a spread symbol
("NQ=F/ES=F", "GLD/SLV", "ETH/BTC (pair LONG SHORT)") and used to leave the
containment denominator as "no_price_file", indistinguishable from an unknown
ticker. These tests pin the parser, every classification branch, and the two
failure modes that would silently hide fills again: a leg with no panel and a
stamp that sits on no recoverable basis.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import composite_symbols as cs  # noqa: E402


@pytest.mark.parametrize("sym,legs", [
    ("NQ=F/ES=F", ("NQ=F", "ES=F")),
    ("GLD/SLV", ("GLD", "SLV")),
    ("ETH/BTC (pair LONG SHORT)", ("ETH", "BTC")),
    ("BTC / ETH", ("BTC", "ETH")),
])
def test_split_composite_parses_pairs(sym, legs):
    assert cs.split_composite(sym) == legs


@pytest.mark.parametrize("sym", [None, "", "n/a", "NONE", "-", "ABCD12", "A/B/C", "(pair X)"])
def test_split_composite_rejects_non_pairs(sym):
    assert cs.split_composite(sym) is None


@pytest.mark.parametrize("sym,placeholder", [
    ("n/a", True), (" N/A ", True), ("none", True), (None, True), ("", True),
    ("SPY", False), ("NQ=F/ES=F", False),
])
def test_placeholder_detection(sym, placeholder):
    assert cs.is_placeholder(sym) is placeholder


def _bars(dates, closes):
    return [(d, c, c, c, c) for d, c in zip(dates, closes)]


DATES = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]


def _panel_a_b(close_a, close_b):
    def bars_for(sym, panel):
        if panel != "adj":
            return None
        if sym == "LEGA":
            return _bars(DATES, close_a)
        if sym == "LEGB":
            return _bars(DATES, close_b)
        return None
    return bars_for


def _row(sym, i, j, gross, entry_px=None, exit_px=None):
    return {"strategy_id": "S", "symbol": sym, "entry_ts": DATES[i], "exit_ts": DATES[j],
            "entry_px": entry_px, "exit_px": exit_px, "gross_pct": gross}


def test_diff_convention_is_verified_when_gross_is_the_leg_difference():
    a = [100.0, 102.0, 104.0, 106.0]
    b = [50.0, 50.5, 51.0, 51.5]
    rows = []
    for i in range(3):
        j = i + 1
        gross = ((a[j] / a[i] - 1) - (b[j] / b[i] - 1)) * 100.0
        rows.append(_row("LEGA/LEGB", i, j, gross, entry_px=a[i], exit_px=a[j]))
    cell = cs.classify_cell(rows, _panel_a_b(a, b))
    assert cell["composite"] is True
    assert cell["return_convention"] == "diff_verified"
    assert cell["best_convention"] == "diff"
    assert cell["price_basis"] == "legA"
    assert cell["direction"] == "longA_shortB"
    assert cell["containment_applicable"] is True
    assert "composite_return_not_reproducible" not in cell["reasons"]


def test_ratio_basis_is_named_when_the_stamp_is_the_spread_level():
    a = [100.0, 101.0, 102.0, 103.0]
    b = [50.0, 50.5, 51.0, 51.5]
    rows = [_row("LEGA/LEGB", i, i + 1, 7.0, entry_px=a[i] / b[i], exit_px=a[i + 1] / b[i + 1])
            for i in range(3)]
    cell = cs.classify_cell(rows, _panel_a_b(a, b))
    assert cell["price_basis"] == "ratio"
    assert cell["containment_applicable"] is True
    assert cell["return_convention"] == "not_reproducible"


def test_alternating_direction_is_unstamped_not_guessed():
    a = [100.0, 103.0, 100.0, 103.0]
    b = [50.0, 50.0, 50.0, 50.0]
    rows = []
    for i in range(3):
        j = i + 1
        d = (a[j] / a[i] - 1) * 100.0
        gross = d if i % 2 == 0 else -d
        rows.append(_row("LEGA/LEGB", i, j, gross, entry_px=a[i], exit_px=a[j]))
    cell = cs.classify_cell(rows, _panel_a_b(a, b))
    assert cell["direction"] == "unstamped"
    assert "composite_direction_unstamped" in cell["reasons"]


def test_missing_leg_panel_is_a_named_reason_not_a_silent_drop():
    def bars_for(sym, panel):
        if sym == "LEGA":
            return _bars(DATES, [100.0, 101.0, 102.0, 103.0])
        return None
    rows = [_row("LEGA/LEGB", 0, 1, 1.0)]
    cell = cs.classify_cell(rows, bars_for)
    assert cell["legs_available"] == 0
    assert cell["return_convention"] == "unmeasurable"
    assert cell["price_basis"] == "none"
    assert "composite_leg_unavailable" in cell["reasons"]
    assert cell["containment_applicable"] is False


def test_missing_bars_are_counted_not_dropped():
    a = [100.0, 101.0, 102.0, 103.0]
    rows = [_row("LEGA/LEGB", 0, 3, 1.0), dict(_row("LEGA/LEGB", 0, 3, 1.0), exit_ts="2099-01-01")]
    cell = cs.classify_cell(rows, _panel_a_b(a, [50.0, 50.5, 51.0, 51.5]))
    assert cell["fills"] == 2
    assert cell["n_missing_bars"] == 1
    assert cell["n_measurable"] == 1
    assert "composite_bars_missing" in cell["reasons"]


def test_non_composite_symbol_is_marked_not_composite():
    cell = cs.classify_cell([_row("SPY", 0, 1, 1.0)], _panel_a_b([1, 2, 3, 4], [1, 2, 3, 4]))
    assert cell == {"composite": False}


def test_basis_needs_at_least_three_fills():
    """A two-fill cell must not mint a price basis: the median would be two numbers."""
    a = [100.0, 101.0, 102.0, 103.0]
    rows = [_row("LEGA/LEGB", 0, 1, 1.0, entry_px=a[0], exit_px=a[1]),
            _row("LEGA/LEGB", 1, 2, 1.0, entry_px=a[1], exit_px=a[2])]
    cell = cs.classify_cell(rows, _panel_a_b(a, [50.0, 50.5, 51.0, 51.5]))
    assert cell["price_basis"] == "none"
    assert cell["containment_applicable"] is False


def test_verified_convention_must_bound_its_tail():
    """Ninety percent exact plus one wild miss is not a reproduced convention."""
    a = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]
    b = [50.0] * 6
    dates = ["2024-01-%02d" % (d + 2) for d in range(6)]

    def bars_for(sym, panel):
        if panel != "adj":
            return None
        if sym == "LEGA":
            return _bars(dates, a)
        if sym == "LEGB":
            return _bars(dates, b)
        return None

    rows = []
    for i in range(5):
        gross = (a[i + 1] / a[i] - 1) * 100.0
        if i == 4:
            gross += 25.0  # one fill far outside the tail bound
        rows.append({"strategy_id": "S", "symbol": "LEGA/LEGB", "entry_ts": dates[i],
                     "exit_ts": dates[i + 1], "entry_px": a[i], "exit_px": a[i + 1],
                     "gross_pct": gross})
    cell = cs.classify_cell(rows, bars_for)
    assert cell["conventions"]["diff"]["share_within_tol"] == 0.8
    assert cell["return_convention"] != "diff_verified"


def test_ambiguous_basis_is_published():
    """Proportional legs make both leg bases fit; the ambiguity must be named."""
    a = [100.0, 102.0, 104.0, 106.0]
    b = [100.5, 102.5, 104.5, 106.5]   # within 2 percent of leg A, so both bases fit
    rows = [_row("LEGA/LEGB", i, i + 1, 1.0, entry_px=a[i], exit_px=a[i + 1]) for i in range(3)]
    cell = cs.classify_cell(rows, _panel_a_b(a, b))
    assert cell["price_basis"] in ("legA", "legB")
    assert len(cell["bases_fitting"]) >= 2
    assert "composite_basis_ambiguous" in cell["reasons"]
