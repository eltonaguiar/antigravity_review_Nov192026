#!/usr/bin/env python3
"""Acceptance cases for tools/e1mimo_cost_basis.py -- one cost basis, restated, then re-measured.

The defect being pinned: E1-MIMO declared cost_bps_rt=30 while its published statistics were
computed from ledger net_pct values that carried 0 bps on 124/169 trades and 10 bps on 45
(mean 2.66), and the registration note cited a third figure (10 bps). A cost basis that is not
the one applied to the evidence is a claim with no measurement under it.

Cases:
  A restatement arithmetic   -- net is exactly gross - cost/100 on every trade, for every cost
  B reproduces the declared basis -- the 30 bps restatement lands on 0.7344%, the figure the hub
     row's own headline_submitted was already re-computed at; a 10 bps restatement cannot
  C published files carry it -- the registration and the hub row agree with the measurement, and
     a file that reverts to the mixed-cost number or to 10 bps is rejected (negative control)

Runs standalone (python tests/test_e1mimo_cost_basis.py) and under pytest.
"""
from __future__ import annotations

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import e1mimo_cost_basis as m  # noqa: E402


def _payload():
    p = m.measure()
    p["survives_slippage"] = m.verdict(p)
    return p


def test_restatement_arithmetic():
    """A: the basis is applied to every trade, not to a subset."""
    _raw, trades = m.load_trades()
    assert len(trades) == 169, "non-overlapping E1-MIMO count moved: %d" % len(trades)
    for cost in (0, 10, 30, 55):
        nets = m.restate(trades, cost)
        assert len(nets) == len(trades)
        for t, net in zip(trades, nets):
            assert abs(net - (t["gross_pct"] - cost / 100.0)) < 1e-12, (t["entry_ts"], cost)
    # The defect this case pinned was a PARTIAL application: 0 bps on 124 of 169
    # trades, 10 on 45 (mean 2.66), so the published figures sat at no declared
    # cost. The ledger has since been republished at the single declared 30 bps
    # (t_59dd65e5), so the pin now forbids a relapse into a partial emission: every
    # trade must carry the declared cost, and its net must be gross - 30/100.
    applied = [t.get("cost_bps_rt") for t in trades]
    relapsed = [c for c in applied if c is None or abs(float(c) - m.DECLARED_COST_BPS_RT) > 1e-9]
    assert not relapsed, (
        "%d/%d trades do not carry the declared %g bps (values: %r); a partial or mixed "
        "emission is the defect this case exists to catch"
        % (len(relapsed), len(trades), m.DECLARED_COST_BPS_RT, sorted(set(applied), key=str)))
    off = [t for t in trades
           if abs((t["gross_pct"] - m.DECLARED_COST_BPS_RT / 100.0) - t["net_pct"]) > 1e-4]
    assert not off, ("%d/%d trades are not net = gross - %g/100"
                     % (len(off), len(trades), m.DECLARED_COST_BPS_RT))


def test_reproduces_the_declared_basis():
    """B: 30 bps lands on the number the row itself declared; 10 bps does not."""
    p = _payload()
    full = p["at_declared_cost"]["full"]
    assert p["single_cost_basis"]["declared_bps_rt"] == 30.0
    assert (full["n"], full["mean_pct"], full["t"]) == (169, 0.7344, 2.77), full
    assert full["winrate_pct"] == 64.5 and full["pf"] == 1.778, full
    hub = json.load(open(m.HUB, encoding="utf-8"))
    row = next(s for s in hub["strategies"] if s["id"] == m.STRATEGY)
    submitted = (row.get("evidence") or {}).get("headline_submitted") or {}
    assert submitted.get("mean_net_pct") == full["mean_pct"], (
        "the restated mean %r no longer matches the row's headline_submitted %r; the 30 bps basis "
        "and the declared basis have diverged" % (full["mean_pct"], submitted.get("mean_net_pct")))
    # a 10 bps basis would give a different headline; if it ever matches, the basis was swapped
    ten = p["sensitivity"]["10bps"]["full"]
    assert ten["mean_pct"] != full["mean_pct"] and ten["mean_pct"] > full["mean_pct"]


def test_oos_verdict_is_not_overstated():
    """B2: the OOS claim is stated at the declared cost, and the significance bar is reported honestly."""
    p = _payload()
    p70 = p["at_declared_cost"]["prereg_70_30"]["oos"]
    g60 = p["at_declared_cost"]["gated_60_40"]["oos"]
    assert p70["mean_pct"] > 0 and g60["mean_pct"] > 0, "mean no longer survives the declared cost"
    assert p70["t"] < 2.0 and g60["t"] < 2.0, "OOS t now clears 2 at 30 bps: re-file, the verdict changed"
    assert p["breakeven_cost"]["prereg_70_30_oos"]["t_two_bps"] == 18.23
    assert p["breakeven_cost"]["gated_60_40_oos"]["t_two_bps"] is None, \
        "the gated half must not claim a cost level that clears t=2"


def test_published_files_carry_the_basis():
    """C: the registration and the hub row pass the drift check."""
    assert m.check(_payload()) == []


def test_check_rejects_a_relapsed_file():
    """C2 (negative control): put the mixed-cost number back and the gate must fail."""
    pre = json.load(open(m.PREREG, encoding="utf-8"))
    bad = copy.deepcopy(pre)
    # Self-contained fixture: the row can be withdrawn from the live registration
    # (it was, on 2026-12-07: withdrawn at its restated t), so the negative control
    # supplies its own candidate block instead of depending on that file.
    bad["candidates"] = [{"id": m.STRATEGY, "cost_bps_rt": m.DECLARED_COST_BPS_RT,
                          "non_overlap_and_oos": {"oos_t": 2.296}, "registration_notes": []}]
    row = bad["candidates"][0]
    row["non_overlap_and_oos"]["oos_t"] = 2.296          # the pre-amendment, 2.66 bps value
    tmp = os.path.join(ROOT, "docs", "review_2026-12-07", ".e1mimo_relapse_fixture.json")
    json.dump(bad, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=True)
    real = m.PREREG
    try:
        m.PREREG = tmp
        problems = m.check(_payload())
    finally:
        m.PREREG = real
        os.remove(tmp)
    assert problems and any("OOS t" in p for p in problems), problems

    bad2 = copy.deepcopy(pre)
    bad2["candidates"] = [{"id": m.STRATEGY, "cost_bps_rt": 10,
                           "non_overlap_and_oos": {"oos_t": 1.76},
                           "registration_notes": []}]
    row2 = bad2["candidates"][0]
    json.dump(bad2, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=True)
    try:
        m.PREREG = tmp
        problems2 = m.check(_payload())
    finally:
        m.PREREG = real
        os.remove(tmp)
    assert problems2 and any("cost_bps_rt" in p for p in problems2), problems2


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print("ok   %s" % fn.__name__)
        except AssertionError as e:
            failed += 1
            print("FAIL %s: %s" % (fn.__name__, e))
    print("%d/%d passed" % (len(fns) - failed, len(fns)))
    sys.exit(1 if failed else 0)
