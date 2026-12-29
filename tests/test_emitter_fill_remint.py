#!/usr/bin/env python3
"""Acceptance cases for the emitter fill correction (task t_76c97356).

The defect: `net_pct` was computed from the same daily bar the signal was read
from, so the fill price did not exist when the signal fired. The fix: the emitter
stamps the fill on the bar AFTER the signal bar, records both bars on the trade,
and re-mints every published statistic from the result.

These cases pin the fill model itself on synthetic bars, then pin the published
artifacts: no engine may be a NON_TRADEABLE_FILL, every reminted trade must carry
an auditable signal/fill bar, net must equal gross - declared cost, and T4T must
clear the unchanged 80% / n>=400 bar.

Run: python tests/test_emitter_fill_remint.py
"""
from __future__ import annotations
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)

spec = importlib.util.spec_from_file_location(
    "emitter_fill_remint", os.path.join(ROOT, "tools", "emitter_fill_remint.py"))
efr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(efr)


def _panel():
    # date, open, high, low, close
    bars = [
        ("2020-01-02", 100.0, 101.0, 99.0, 100.5),
        ("2020-01-03", 101.0, 103.0, 100.0, 102.0),
        ("2020-01-06", 103.0, 104.0, 102.0, 103.5),
        ("2020-01-07", 104.0, 105.0, 103.0, 104.5),
        ("2020-01-08", 105.0, 106.0, 104.0, 105.5),
    ]
    return ({"adj": {"AAA": bars}}, {"adj": {"AAA": [b[0] for b in bars]}}, {"AAA"})


def _trade(**kw):
    t = {"strategy_id": "E1", "symbol": "AAA", "side": "LONG", "entry_ts": "2020-01-02",
         "exit_ts": "2020-01-06", "cost_bps_rt": 10, "entry_px": 100.5, "exit_px": 103.5,
         "gross_pct": 2.9851, "net_pct": 2.8851}
    t.update(kw)
    return t


def test_no_signal_stamp_fills_on_the_next_bar_open():
    panels, dates, stems = _panel()
    patch, why = efr.remint_trade(_trade(), "adj", panels, dates, stems, basis=10)
    assert why is None
    # signal bar is the entry stamp's bar (2020-01-02); fill is the next bar's OPEN
    assert patch["signal_bar"] == "2020-01-02"
    assert patch["entry_fill_bar"] == "2020-01-03"
    assert patch["entry_px"] == 101.0
    assert patch["exit_signal_bar"] == "2020-01-06"
    assert patch["exit_fill_bar"] == "2020-01-07"
    assert patch["exit_px"] == 104.0
    assert str(patch["signal_bar"]) < str(patch["entry_fill_bar"])
    assert str(patch["exit_signal_bar"]) < str(patch["exit_fill_bar"])
    assert abs(patch["net_pct"] - (patch["gross_pct"] - 0.10)) <= 1e-4
    assert patch["cost_bps_rt"] == 10


def test_recorded_prior_signal_keeps_the_post_signal_entry_price():
    panels, dates, stems = _panel()
    t = _trade(signal_ts="2020-01-02", entry_ts="2020-01-03", entry_px=101.0,
               exit_ts="2020-01-06", exit_px=103.5)
    patch, why = efr.remint_trade(t, "adj", panels, dates, stems, basis=10)
    assert why is None
    # the signal is recorded on 01-02, so the recorded entry fill on 01-03 is
    # already post-signal and must NOT be shifted again
    assert patch["signal_bar"] == "2020-01-02"
    assert patch["entry_fill_bar"] == "2020-01-03"
    assert patch["entry_px"] == 101.0
    assert patch["signal_source"] == "recorded signal_ts"


def test_same_day_signal_is_look_ahead_and_shifts():
    panels, dates, stems = _panel()
    t = _trade(signal_ts="2020-01-02", entry_ts="2020-01-02", entry_px=100.5)
    patch, why = efr.remint_trade(t, "adj", panels, dates, stems, basis=10)
    assert why is None
    assert patch["signal_bar"] == "2020-01-02"
    assert patch["entry_fill_bar"] == "2020-01-03"
    assert patch["entry_px"] == 101.0


def test_short_is_signed_and_costs_charged():
    panels, dates, stems = _panel()
    patch, why = efr.remint_trade(_trade(side="SHORT"), "adj", panels, dates, stems, basis=10)
    assert why is None
    # SHORT: 101 -> 104 is a LOSS
    assert patch["gross_pct"] < 0
    assert abs(patch["net_pct"] - (patch["gross_pct"] - 0.10)) <= 1e-4


def test_one_bar_minimum_is_enforced():
    panels, dates, stems = _panel()
    t = _trade(entry_ts="2020-01-02", exit_ts="2020-01-02")
    patch, why = efr.remint_trade(t, "adj", panels, dates, stems, basis=10)
    assert why is None
    assert patch["entry_fill_bar"] == "2020-01-03"
    assert patch["exit_fill_bar"] == "2020-01-06"


def test_symbol_only_on_the_other_panel_is_priced():
    # the two panels are complementary: a symbol absent from the engine's
    # preferred panel must be priced on the panel that actually carries it,
    # not left unpriced as no_panel.
    bars = [
        ("2020-01-02", 100.0, 101.0, 99.0, 100.5),
        ("2020-01-03", 101.0, 103.0, 100.0, 102.0),
        ("2020-01-06", 103.0, 104.0, 102.0, 103.5),
        ("2020-01-07", 104.0, 105.0, 103.0, 104.5),
    ]
    panels = {"adj": {}, "raw": {"AAA": bars}}
    dates = {"adj": {}, "raw": {"AAA": [b[0] for b in bars]}}
    patch, why = efr.remint_trade(_trade(), "adj", panels, dates, {"AAA"}, basis=10)
    assert why is None, why
    assert patch["entry_px"] == 101.0
    assert patch["exit_px"] == 104.0
    assert patch["fill_remint"]["panel"] == "raw"


def test_missing_panel_is_a_reason_not_a_silent_drop():
    panels, dates, stems = _panel()
    t = _trade(symbol="NOPE")
    patch, why = efr.remint_trade(t, "adj", panels, dates, stems, basis=10)
    assert patch is None and why == "no_panel"


def _load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return json.load(fh)


def test_published_artifacts_carry_the_fix():
    art = _load("docs/fill_convention_by_engine.json")
    recon = _load("docs/ledger_reconciliation.json")
    hub = _load("docs/strategies_hub.json")
    bad = [s for s, r in art["engines"].items()
           if r.get("tradeable_fill") is False or r.get("fill_basis") == "NON_TRADEABLE_FILL"]
    assert not bad, "engines still on a non-tradeable fill: %s" % bad[:5]
    tr = art["totals"]["tradeable_fill_reconciliation"]
    assert tr["within_25bps_pct"] >= 80.0 and tr["rows_scored"] >= 400, tr
    pr = recon["price_reconciliation"]["tradeable_fill_reconciliation"]
    assert pr["within_25bps_pct"] >= 80.0 and pr["rows_scored"] >= 400, pr
    assert any(c.get("name") == "tradeable_next_open"
               for c in recon["price_reconciliation"]["convention_sweep"])
    minted = 0
    for row in hub["strategies"]:
        trades = (row.get("evidence") or {}).get("trades") or []
        for t in trades:
            if "fill_remint" not in t:
                continue
            minted += 1
            assert str(t["signal_bar"]) < str(t["entry_fill_bar"]), (row["id"], t)
            assert str(t["exit_signal_bar"]) < str(t["exit_fill_bar"]), (row["id"], t)
            assert t["fill_convention"] == "next_bar_open_to_next_bar_open"
            cost = float(t.get("cost_bps_rt") or 0.0)
            assert abs(float(t["net_pct"]) - (float(t["gross_pct"]) - cost / 100.0)) <= 1e-4
    assert minted > 0, "no reminted trade found in the published hub"


def test_a_stale_measurement_cannot_silence_the_remint():
    """The 2026-12-09 mirror re-adopted upstream's pre-fix fills and left the
    measurement describing the OLDER (reminted) ledger, so nothing was selected and
    the tool answered "already applied, nothing to re-mint" against a ledger holding
    none of the stamps. Pin the detection in both directions."""
    stale = {"generated_utc": "2026-12-08T12:55:54+00:00"}
    fresh = {"generated_utc": "2026-12-13T16:47:00+00:00"}
    ledger = {"regenerated_at": "2026-12-09T09:06:23+00:00"}
    assert efr.measurement_predates_ledger(ledger, stale) is True
    assert efr.measurement_predates_ledger(ledger, fresh) is False
    # a missing stamp is unknown, never "stale" - the guard must not invent a failure
    assert efr.measurement_predates_ledger(ledger, {}) is False
    assert efr.measurement_predates_ledger({}, stale) is False
    # falls back to generated_at when the hub carries no regenerated_at
    assert efr.measurement_predates_ledger({"generated_at": "2026-12-09T09:03:49+00:00"}, stale) is True


def test_check_is_green():
    assert efr.check() == 0


def main():
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for name, fn in tests:
        fn()
        print("ok  %s" % name)
    print("all %d emitter fill-remint cases passed" % len(tests))
    return 0


if __name__ == "__main__":
    sys.exit(main())
