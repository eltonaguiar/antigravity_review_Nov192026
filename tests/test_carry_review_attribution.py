"""The mirror must not drop review-side instrument attribution when it adopts upstream's fill.

Upstream's copy of a price-attributed row names no instrument at all (the review side
resolved it with tools/symbol_engine_attribution.py). Adopting that copy used to drop
symbol/symbol_role/symbol_source, which made 1,196 fills unjoinable on 2026-12-09.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.mirror_upstream_ledger import carry_review_attribution  # noqa: E402


def _t(**kw):
    base = {"strategy_id": "R1", "side": "LONG", "entry_ts": "2024-01-02", "exit_ts": "2024-01-09",
            "entry_px": 10.0, "exit_px": 11.0, "net_pct": 10.0}
    base.update(kw)
    return base


def test_same_fill_carries_attribution():
    upstream = _t()
    review = _t(symbol="IEF", symbol_source="price_containment", symbol_role="engine_traded")
    assert carry_review_attribution([upstream], [review]) == 1
    assert upstream["symbol"] == "IEF"
    assert upstream["symbol_source"] == "price_containment"
    assert upstream["symbol_role"] == "engine_traded"


def test_moved_price_is_never_guessed():
    upstream = _t(exit_px=12.0)
    review = _t(exit_px=11.0, symbol="IEF", symbol_source="price_containment")
    assert carry_review_attribution([upstream], [review]) == 0
    assert "symbol" not in upstream


def test_ambiguous_identity_is_left_alone():
    upstream = _t()
    review = [_t(symbol="IEF", symbol_source="price_containment"),
              _t(symbol="TLT", symbol_source="price_containment")]
    assert carry_review_attribution([upstream], review) == 0
    assert "symbol" not in upstream


def test_upstream_copy_that_names_its_symbol_is_untouched():
    upstream = _t(symbol="SPY", symbol_source="engine")
    review = _t(symbol="IEF", symbol_source="price_containment")
    assert carry_review_attribution([upstream], [review]) == 0
    assert upstream["symbol"] == "SPY"
