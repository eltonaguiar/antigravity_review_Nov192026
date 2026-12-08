"""Acceptance tests for the symbol resolver and the flat-ledger parity gate.

Both tools exist because of one measured defect (2026-12-08): 6,934 fills published
`symbol: n/a` while 2,714 of them named their instrument in the same dict under
`ticker`/`instrument`/`proxy`/`position`, and the flat CSV carried a pre-restatement
cost that made 4,374 fills disagree with the flat JSON and the hub.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import flat_ledger_parity as parity  # noqa: E402
import symbol_attribution as attribution  # noqa: E402


def test_symbol_key_wins_over_aliases():
    symbol, source, role, pair, reason = attribution.resolve(
        {"symbol": "TLT", "instrument": "IEF", "proxy": "SPY"})
    assert (symbol, source) == ("TLT", "symbol")
    assert role is None and pair is None and reason is None


def test_alias_keys_promote_in_documented_order():
    assert attribution.resolve({"symbol": "n/a", "ticker": "goro"})[:2] == ("GORO", "ticker")
    assert attribution.resolve({"symbol": None, "instrument": "ES=F"})[:2] == ("ES=F", "instrument")
    symbol, source, role, _pair, _reason = attribution.resolve({"symbol": "n/a", "proxy": "NG=F"})
    assert (symbol, source, role) == ("NG=F", "proxy", "traded_proxy")


def test_single_token_position_is_a_symbol_and_a_direction_word_is_not():
    assert attribution.resolve({"position": "FXA"})[:2] == ("FXA", "position")
    assert attribution.resolve({"position": "LONG ES=F"})[:2] == ("ES=F", "position")
    for label in ("short", "long", "LONG", "SHORT"):
        symbol, _source, _role, _pair, reason = attribution.resolve({"position": label})
        assert symbol is None and reason == "pair_or_direction_label", label


def test_underscore_direction_label_names_one_instrument():
    # 370 fills published 2026-12-08 under `long_tlt` / `short_tlt` / `short_vxx` were
    # counted as pair/direction labels although the engine named exactly one instrument.
    # An underscore after a direction prefix separates a side from ONE ticker, exactly
    # like the space in `LONG ES=F`; two tokens after the prefix still name two legs.
    assert attribution.resolve({"position": "long_tlt"})[:3] == ("TLT", "position", "position_label")
    assert attribution.resolve({"position": "short_vxx"})[:2] == ("VXX", "position")
    assert attribution.resolve({"position": "SHORT_TLT"})[:2] == ("TLT", "position")
    symbol, _source, _role, pair, reason = attribution.resolve({"position": "long_tlt_short_tip"})
    assert symbol is None and pair == ["TLT", "TIP"] and reason == "pair_or_direction_label"
    # an underscore with no direction prefix is not a symbol name
    assert attribution.resolve({"position": "tlt_short"})[0] is None


def test_pair_label_keeps_symbol_unset_and_names_both_legs():
    symbol, _source, _role, pair, reason = attribution.resolve({"position": "long_tlt_short_tip"})
    assert symbol is None
    assert pair == ["TLT", "TIP"]
    assert reason == "pair_or_direction_label"


def test_no_instrument_field_is_not_invented():
    symbol, _source, _role, _pair, reason = attribution.resolve(
        {"entry_ts": "2003-10-21", "net_pct": 1.2})
    assert symbol is None and reason == "no_instrument_field"


def test_trade_key_matches_across_hub_and_export():
    hub = {"entry_ts": "2003-10-21", "exit_ts": "2003-10-28", "net_pct": 1.208605,
           "entry_px": 43.9656, "exit_px": 44.541}
    export = {"entry_ts": "2003-10-21T00:00:00-05:00", "exit_ts": "2003-10-28",
              "net_pct": 1.2086, "entry_px": 43.9656, "exit_px": 44.541}
    assert attribution.trade_key("BOND_IEF_MR", hub["entry_ts"], hub["exit_ts"], hub["net_pct"],
                                 hub["entry_px"], hub["exit_px"]) == \
        attribution.trade_key("BOND_IEF_MR", export["entry_ts"], export["exit_ts"],
                              export["net_pct"], export["entry_px"], export["exit_px"])


def test_hub_index_resolves_a_date_stamped_fill_for_its_export_row():
    # The generator's _trade_row() promotes entry_date into entry_ts, so the export keys
    # on _ts while the hub row carries _date. A _ts-only index key matched 0 of 1,881
    # export n/a rows; the date-family key matched 413 (measured 2026-12-08).
    hub = {"strategies": [{"id": "BOND_YIELD_TREND", "evidence": {"trades": [
        {"entry_date": "2020-03-13", "exit_date": "2020-03-20", "entry_px": 125.2035,
         "exit_px": 129.6687, "net_pct": 3.565312998478915, "position": "long_tlt"}]}}]}
    index, ambiguous = attribution.hub_index(hub)
    assert ambiguous == 0
    key = attribution.trade_key("BOND_YIELD_TREND", "2020-03-13", "2020-03-20",
                                3.565312998478915, 125.2035, 129.6687)
    assert index[key][0] == "TLT"
    export = [{"strategy_id": "BOND_YIELD_TREND", "entry_ts": "2020-03-13",
               "exit_ts": "2020-03-20", "net_pct": 3.5653, "entry_px": 125.2035,
               "exit_px": 129.6687, "symbol": "n/a"}]
    assert attribution.apply_to_export(export, index) == 1
    assert export[0]["symbol"] == "TLT" and export[0]["symbol_source"] == "position"


def _write(tmp_path, name, rows):
    path = tmp_path / name
    path.write_text(json.dumps(rows), encoding="utf-8")
    return str(path)


def test_parity_flags_a_cost_vintage_disagreement(tmp_path, monkeypatch):
    rows = [{"strategy_id": "OP-10", "symbol": "SPY", "side": None,
             "entry_ts": "2004-10-20", "exit_ts": "2004-10-27", "net_pct": 0.656,
             "gross_pct": 0.906, "cost_bps_rt": 25, "exit_reason": None, "hold_days": None,
             "entry_px": None, "exit_px": None, "lev": None, "tier": "BACKTEST"}]
    json_path = _write(tmp_path, "all_trades.json", rows)
    csv_path = tmp_path / "all_trades.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(parity.COLS)
        writer.writerow(["OP-10", "SPY", "", "2004-10-20", "2004-10-27", 0.826, 0.906, 8,
                         "", "", "", "", "", "BACKTEST"])
    monkeypatch.setattr(parity, "TRADES_JSON", json_path)
    monkeypatch.setattr(parity, "TRADES_CSV", str(csv_path))
    assert parity.main(["--check"]) == 1
    assert parity.main(["--write"]) == 0
    assert parity.main(["--check"]) == 0


def test_parity_resolves_across_date_key_families(tmp_path, monkeypatch):
    rows = [{"strategy_id": "FX-01", "symbol": "FXA", "side": "LONG",
             "entry_ts": "2020-01-31", "exit_ts": "2020-02-28", "net_pct": -2.6896,
             "gross_pct": None, "cost_bps_rt": 10, "exit_reason": None, "hold_days": None,
             "entry_px": None, "exit_px": None, "lev": None, "tier": "BACKTEST"}]
    json_path = _write(tmp_path, "all_trades.json", rows)
    csv_path = tmp_path / "all_trades.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(parity.COLS)
        writer.writerow(["FX-01", "FXA", "LONG", "2020-01-31T00:00:00-05:00", "2020-02-28",
                         -2.6896, "", 10, "", "", "", "", "", "BACKTEST"])
    monkeypatch.setattr(parity, "TRADES_JSON", json_path)
    monkeypatch.setattr(parity, "TRADES_CSV", str(csv_path))
    assert parity.main(["--check"]) == 0

def test_side_label_names_one_instrument():
    # Measured 2026-12-08: 1,186 fills across 7 rows (FX_CARRY_LONG_HIGH_YIELD 414,
    # CR_BTC_DOMINANCE_ROTATION 335, BOND_CREDIT_MOMENTUM 254, BOND_DUAL_MOM_ABS 92,
    # HERMES-CRYPTO-ETHBTC-RATIO-MR 75, PC_JANUARY_MICROCAP 11, FX_TRIANGULAR 5)
    # published `symbol: n/a` in the hub while the flat export's render path
    # (_split_side_symbol) resolved the very same label. The resolver never read `side`.
    assert attribution.resolve({"side": "LONG_ETH"})[:3] == ("ETH", "side", "side_label")
    assert attribution.resolve({"side": "LONG_USDCHF=X"})[:2] == ("USDCHF=X", "side")
    assert attribution.resolve({"side": "LONG USDJPY=X"})[:2] == ("USDJPY=X", "side")
    for label in ("LONG", "SHORT", "long", "short"):
        symbol, _src, _role, _pair, reason = attribution.resolve({"side": label})
        assert symbol is None and reason == "pair_or_direction_label", label
    symbol, _src, _role, pair, reason = attribution.resolve({"side": "LONG_ETH_SHORT_BTC"})
    assert symbol is None and pair == ["ETH", "BTC"] and reason == "pair_or_direction_label"


def test_side_label_is_consulted_when_position_is_a_bare_direction():
    assert attribution.resolve({"position": "long", "side": "LONG_HYG"})[:2] == ("HYG", "side")
    # a position that names an instrument still wins over the side field
    assert attribution.resolve({"position": "TLT", "side": "LONG_HYG"})[:2] == ("TLT", "position")
