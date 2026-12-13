#!/usr/bin/env python3
"""Acceptance cases for the T4 convention-fit / T4T tradeable-fill split (task t_dc7a4d0c).

T4 went green on 2026-12-08 while 154 of its 196 engines filled at the close of the very daily bar
their signal was read from. The number was published as "price reconciliation", which a reader
takes to mean "the fills reproduce"; it means "the ledger reproduces the bar series it was generated
from". These cases pin the three things that keep that from happening silently again:

  * every same-bar engine on daily bars is published as a NON-TRADEABLE fill, never as a plain pass;
  * a per-engine gate verdict is only issued at n>=floor, and below it the row is UNSCORED;
  * the gate's name, the artifact's metric and the executable reading agree with each other, and
    check_T4 fails closed when any of them is removed or renamed back.

Run: python tests/test_t4_convention_split.py
"""
from __future__ import annotations
import copy, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fill_conventions as fc      # noqa: E402
import verify_action_plan as vap   # noqa: E402


def load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return json.load(fh)


ART = load(os.path.join("docs", "fill_convention_by_engine.json"))
RECON = load(os.path.join("docs", "ledger_reconciliation.json"))
THR = load(os.path.join("docs", "gate_thresholds.json"))
INTRADAY_MECH = ("INTRADAY_SESSION", "OFF_BAR_FILLS")


def test_lattice():
    assert fc.is_tradeable_convention("next_bar_open_to_next_bar_open")
    assert fc.is_tradeable_convention("next_bar_open_to_next_bar_close")
    assert not fc.is_tradeable_convention("same_bar_close_to_same_bar_close")
    assert fc.is_post_signal_fill("next_bar_open_to_same_bar_close")
    assert not fc.is_post_signal_fill("same_bar_open_to_next_bar_open")


def test_every_same_bar_engine_is_labelled():
    eng = ART["engines"]
    bad = []
    for sid, r in eng.items():
        if not r.get("fills_at_own_bar"):
            continue
        intraday = (r.get("intraday_timestamp_share_pct") or 0) > 0 or r.get("mechanism") in INTRADAY_MECH
        want_tradeable = bool(intraday)
        if r.get("tradeable_fill") is not want_tradeable:
            bad.append((sid, r.get("tradeable_fill"), r.get("intraday_timestamp_share_pct")))
        want_basis = "intraday_same_bar" if want_tradeable else "NON_TRADEABLE_FILL"
        if r.get("fill_basis") != want_basis:
            bad.append((sid, "basis", r.get("fill_basis"), want_basis))
    assert not bad, "same-bar engines not labelled honestly: %s" % bad[:5]
    sb = ART["totals"]["same_bar"]
    n_same = sum(1 for r in eng.values() if r.get("fills_at_own_bar"))
    n_bad = sum(1 for r in eng.values() if r.get("fills_at_own_bar") and not r.get("tradeable_fill"))
    assert sb["engines_on_same_bar"] == n_same
    assert sb["engines_same_bar_not_intraday_stamped"] == n_bad
    rows_bad = sum(r["n_priced"] for r in eng.values()
                   if r.get("fills_at_own_bar") and not r.get("tradeable_fill"))
    assert sb["rows_priced_on_same_bar_not_intraday_stamped"] == rows_bad
    # After the emitter fix no engine may remain on a non-tradeable fill; the
    # pre-fix case that pinned the big same-bar engines is now the acceptance in
    # test_no_daily_bar_engine_fills_on_its_own_bar.
    assert all(r["fill_basis"] != "NON_TRADEABLE_FILL" for r in eng.values())


def test_gate_sample_floor_is_published_and_applied():
    floor = ART["gate_sample_floor"]
    assert isinstance(floor, int) and floor >= 1
    eng = ART["engines"]
    for r in eng.values():
        assert r["gate_scored"] == ((r.get("n_gate_sample") or 0) >= floor), r["strategy_id"]
    gsf = ART["totals"]["gate_sample_floor"]
    assert gsf["floor"] == floor
    assert gsf["engines_at_or_above"] == sum(1 for r in eng.values() if r["gate_scored"])
    assert gsf["engines_below"] == sum(1 for r in eng.values() if not r["gate_scored"])
    # the gate sample is a small slice of the priced ledger - that fact is published, not hidden
    assert gsf["rows_in_sample_total"] <= ART["totals"]["rows_priced"]
    assert gsf["rule"]


def test_tradeable_reading_is_published_beside_the_gate():
    tr = ART["totals"]["tradeable_fill_reconciliation"]
    assert tr["rows_scored"] > 0
    assert tr["within_25bps_pct"] is not None
    pr = RECON["price_reconciliation"]
    assert pr["metric"] == "convention_fit_of_the_ledger"
    assert pr["does_not_certify"]
    t = pr["tradeable_fill_reconciliation"]
    assert t["within_25bps_pct"] is not None and t["rows_scored"] > 0
    # the failing global sweep is kept: it is the figure that catches a regression to look-ahead
    names = [c.get("name") for c in pr["convention_sweep"]]
    assert "tradeable_next_open" in names
    assert "same_bar_open" in names


def test_worked_example_shows_the_signal_and_fill_bars():
    """After the emitter fix the worked example is a RE-MINTED row: the fill price is
    the OPEN of the bar after the signal bar, knowable before that bar trades."""
    we = ART["worked_example"]
    assert we, "no worked example published"
    assert we["convention"].startswith("next_bar"), we["convention"]
    assert we.get("signal_bar") and we.get("entry_fill_bar")
    assert str(we["signal_bar"]) < str(we["entry_fill_bar"]), (
        "the fill bar must be strictly after the signal bar", we)
    bar = we["fill_bar"]
    assert abs(float(we["entry_px"]) - float(bar["open"])) <= abs(float(bar["open"])) * 1e-4, we
    said = we["when_the_fill_price_is_knowable"]
    assert "OPEN" in said and bar["date"] in said and "knowable before that bar trades" in said, said
    assert we["when_the_signal_is_read"] and we["signal_bar"] in we["when_the_signal_is_read"]
    assert we["tradeable_reading"]


def test_no_daily_bar_engine_fills_on_its_own_bar():
    """The acceptance for the emitter fix: no engine is published as a non-tradeable
    fill, and the executable reading clears the unchanged 80% / n>=400 bar."""
    bad = [sid for sid, r in ART["engines"].items()
           if r.get("fill_basis") == "NON_TRADEABLE_FILL" or r.get("tradeable_fill") is False]
    assert not bad, "engines still filling on their own daily bar: %s" % bad[:5]
    tr = ART["totals"]["tradeable_fill_reconciliation"]
    assert (tr.get("within_25bps_pct") or 0) >= 80.0, tr
    assert (tr.get("rows_scored") or 0) >= 400, tr
    recon = RECON["price_reconciliation"]["tradeable_fill_reconciliation"]
    assert (recon.get("within_25bps_pct") or 0) >= 80.0, recon
    assert (recon.get("rows_scored") or 0) >= 400, recon


def test_thresholds_state_the_split():
    fcv = THR["fill_convention"]
    assert fcv["t4_measures"]["metric"] == "convention_fit_of_the_ledger"
    assert "not" in fcv["t4_measures"]["what_it_is_not"].lower()
    assert fcv["t4_measures"]["gate_sample_floor"] >= 1
    assert fcv["t4t_measures"]["id"] == "T4T"
    assert fcv["required"][0].lower().startswith("next-open")
    # the freeze log records that VALUES did not move when the claim was renamed.
    # Find that entry by CONTENT, not by position: a later freeze is legitimate and may
    # record a real value change (2026-12-10: pbo.status UNAVAILABLE -> validated CSCV,
    # values_changed true). Pinning freeze_log[-1] made this test fail on every honest
    # entry appended after the rename, and the suite aborted before it for a month.
    rename = [e for e in THR["freeze_log"]
              if "T4" in (e.get("why") or "") and "T4T" in (e.get("why") or "")]
    assert rename, "no freeze_log entry records the T4/T4T split"
    assert rename[0]["values_changed"] is False, rename[0]


def _check_against(tmpdir, recon):
    """Run a check against a mutated reconciliation artifact, in an isolated ROOT."""
    os.makedirs(os.path.join(tmpdir, "docs"), exist_ok=True)
    with open(os.path.join(tmpdir, "docs", "ledger_reconciliation.json"), "w", encoding="utf-8") as fh:
        json.dump(recon, fh)
    saved = vap.ROOT
    vap.ROOT = tmpdir
    try:
        return vap.check_T4(), vap.check_T4T()
    finally:
        vap.ROOT = saved


def test_check_T4_fails_closed_on_every_renaming():
    muts = {
        "metric renamed back to price reconciliation": lambda p: p.__setitem__("metric", "price_reconciliation"),
        "metric missing": lambda p: p.pop("metric", None),
        "no statement of what it does not certify": lambda p: p.pop("does_not_certify", None),
        "no per-engine floor": lambda p: p["per_engine"].__setitem__("gate_floor", 0),
        "tradeable reading dropped": lambda p: p.pop("tradeable_fill_reconciliation", None),
        "below the 80% bar": lambda p: p.__setitem__("within_pct", 79.9),
        "matched below the evidence floor": lambda p: p.__setitem__("matched", 399),
    }
    for name, mut in muts.items():
        d = copy.deepcopy(RECON)
        mut(d["price_reconciliation"])
        with tempfile.TemporaryDirectory() as tmp:
            ok, _t4t = _check_against(tmp, d)
        assert ok[0] is False, "check_T4 passed with %s" % name
    # and the unmutated artifact must pass, or the test proves nothing
    with tempfile.TemporaryDirectory() as tmp:
        ok, _t4t = _check_against(tmp, RECON)
    assert ok[0] is True, ok[1]


def test_check_T4T_gates_the_executable_reading():
    ok, ev = vap.check_T4T()
    pct = RECON["price_reconciliation"]["tradeable_fill_reconciliation"]["within_25bps_pct"]
    assert ok is (pct >= 80), ev
    assert ("%s" % pct) in ev
    # a fabricated pass must go green, so the check is a measurement and not a constant
    d = copy.deepcopy(RECON)
    d["price_reconciliation"]["tradeable_fill_reconciliation"].update(
        {"within_25bps_pct": 90.0, "rows_scored": 1000})
    with tempfile.TemporaryDirectory() as tmp:
        _, t4t = _check_against(tmp, d)
    assert t4t[0] is True, t4t[1]


def main():
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for name, fn in tests:
        fn()
        print("ok  %s" % name)
    print("all %d T4 convention-split cases passed" % len(tests))
    return 0


if __name__ == "__main__":
    sys.exit(main())
