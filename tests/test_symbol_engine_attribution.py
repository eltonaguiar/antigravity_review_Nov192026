"""The two halves of row-level price attribution must stay in step.

tools/symbol_engine_attribution.py proves a row's instrument from its own fill
prices and records the row's ledger fingerprint. tools/symbol_attribution.py
stamps that symbol onto the fills that carry none - but only while the fingerprint
still matches, so a stale artifact cannot stamp a ledger it never measured.
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import symbol_attribution as attr          # noqa: E402
import symbol_engine_attribution as eng    # noqa: E402


def _trade(symbol=None, entry="2020-01-02", exit_="2020-01-10", ep=100.0, xp=101.0, net=1.0):
    t = {"entry_ts": entry, "exit_ts": exit_, "entry_px": ep, "exit_px": xp, "net_pct": net}
    if symbol:
        t["symbol"] = symbol
    return t


def test_fingerprint_is_stable_under_symbol_stamping():
    before = [_trade(), _trade(entry="2020-02-03", ep=200.0, xp=198.0, net=-1.0)]
    after = [dict(before[0], symbol="IEF", symbol_source="price_containment"),
             dict(before[1], symbol="IEF", symbol_source="price_containment")]
    assert eng.ledger_fingerprint(before) == eng.ledger_fingerprint(after)
    assert attr.ledger_fingerprint(before) == eng.ledger_fingerprint(before)


def test_fingerprint_moves_when_the_ledger_moves():
    base = [_trade(ep=100.0)]
    moved = [_trade(ep=100.5)]
    assert eng.ledger_fingerprint(base) != eng.ledger_fingerprint(moved)


def test_price_rule_is_last_and_a_field_wins():
    trade = {"entry_ts": "2020-01-02", "exit_ts": "2020-01-10", "entry_px": 1.0, "exit_px": 1.1}
    # no field at all -> the row-level proof applies
    assert attr.resolve(trade, row_symbol="IEF")[:2] == ("IEF", "price_containment")
    # the engine's own field always beats the inference
    assert attr.resolve(dict(trade, ticker="tlt"), row_symbol="IEF")[:2] == ("TLT", "ticker")
    # a pair label is not rescued by a row-level symbol either: it keeps both legs
    pair = {"entry_ts": "2020-01-02", "exit_ts": "2020-01-10", "position": "long_tlt_short_tip"}
    assert attr.resolve(pair, row_symbol=None)[0] is None


def test_stale_artifact_is_skipped(monkeypatch, tmp_path):
    rows = [{"id": "R1", "evidence": {"trades": [_trade()]}}]
    hub = {"strategies": rows}
    artifact = {
        "attributions": {
            "R1": {"symbol": "IEF", "proof": "price_containment", "score": 1.0,
                   "ledger_sha256": "0" * 64},
        }
    }
    path = tmp_path / "engine_symbol_attribution.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    monkeypatch.setattr(attr, "ENGINE_ATTR", str(path))
    kept, meta = attr.load_price_attributions(hub)
    assert kept == {}
    assert meta["stale_skipped"] == ["R1"]


def test_matching_artifact_is_applied(monkeypatch, tmp_path):
    trades = [_trade(), _trade(entry="2020-02-03", ep=200.0, xp=198.0, net=-1.0)]
    hub = {"strategies": [{"id": "R1", "evidence": {"trades": trades}}]}
    artifact = {
        "attributions": {
            "R1": {"symbol": "IEF", "proof": "price_containment", "score": 1.0,
                   "ledger_sha256": eng.ledger_fingerprint(trades)},
        }
    }
    path = tmp_path / "engine_symbol_attribution.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    monkeypatch.setattr(attr, "ENGINE_ATTR", str(path))
    kept, meta = attr.load_price_attributions(hub)
    assert kept == {"R1": "IEF"}
    assert meta["applied"] == 1 and meta["stale_skipped"] == []


def test_missing_artifact_degrades_to_no_attribution(monkeypatch, tmp_path):
    monkeypatch.setattr(attr, "ENGINE_ATTR", str(tmp_path / "absent.json"))
    kept, meta = attr.load_price_attributions({"strategies": []})
    assert kept == {} and meta["reason"] == "missing"


def test_price_rule_does_not_take_credit_for_a_field_resolved_row():
    # 195 of 376 fills in four TLT rows carried `long_tlt`, so the unscoped artifact
    # claimed 376 price-proven fills while rule 6 could stamp only 181. Scope with the
    # resolver itself, so the measurement and the applier cannot drift.
    trades = [{"entry_date": "2020-03-13", "exit_date": "2020-03-20",
               "entry_px": 125.2035, "exit_px": 129.6687, "net_pct": 3.56,
               "position": "long_tlt"} for _ in range(9)]
    hub = {"strategies": [{"id": "BOND_YIELD_TREND", "evidence": {"trades": trades}}]}
    result = eng.classify(hub, {})
    assert result["resolved_by_field"] == 1
    assert result["rows"] == []
