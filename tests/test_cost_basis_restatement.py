#!/usr/bin/env python3
"""Acceptance cases for tools/cost_basis_restatement.py.

The defect being pinned: a row declares ``cost_bps_rt`` on the hub while its
published statistics were recomputed from per-trade ``net_pct`` values the row's
engine emitted at a different cost (0, 8, 20 ... whatever that engine assumed).
t_59dd65e5 named 20 rows; measured against the hub's own embedded ledgers the set
is 27, because the canonical export the earlier scan read carries gross_pct on
fewer rows than the hub does.

Cases
  A arithmetic        -- the basis is applied to every trade, and the gross form
                         and the shift form agree on every trade (a partial
                         application is the E1-MIMO defect and cannot pass)
  B rule/invariant    -- basis == max(declared, applied); no published mean
                         improves; a corrected declaration keeps the old numbers
  C published files   -- every audited row's published figure is the recomputation
                         from its own published trades at its declared cost
  D negative controls -- a relapsed row (half the trades repriced), a repriced
                         headline over un-restated trades, and a missing marker
                         are each rejected by check()
  E board-wide        -- no restatable row anywhere on the board is off its basis
  F no-gross rows     -- the five rows without a gross column are disclosed, not
                         skipped: status marker, applied-cost source, bound

Runs standalone (python tests/test_cost_basis_restatement.py) and under pytest.
"""
from __future__ import annotations

import copy
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import cost_basis_restatement as m  # noqa: E402

def _no_gross(hub):
    """Rows whose ledger carries no gross column.

    Derived from the data, not pinned: a no-gross row is one whose trades exist
    and not one of them publishes gross_pct. A merge that brings a gross column
    in (FU_MULTI_TREND on 2026-12-26) must drop the row from this set instead of
    failing the disclosure test, and a row that loses its gross column must
    join it."""
    out = set()
    for r in hub["strategies"]:
        tr = (r.get("evidence") or {}).get("trades") or []
        if tr and not any(t.get("gross_pct") is not None for t in tr):
            out.add(r["id"])
    return out


def _bad(hub, summary):
    bad, _info = m.check(hub=hub, summary=summary)
    return bad


def test_arithmetic_applies_to_every_trade():
    """A: net = gross - basis/100 on every trade; the two forms agree exactly."""
    hub = m.load_hub()
    rows = m.rows_by_id(hub)
    checked = 0
    for rid, rec in m.DECISIONS.items():
        row = rows[rid]
        tr = m.trades_of(row)
        applied, _src, gross = m.measured_applied(row, rec)
        basis = max(float(rec["declared"]), applied)
        if not gross:
            continue
        for t in tr:
            by_gross = t["gross_pct"] - basis / 100.0
            by_shift = t["net_pct"] + (applied - basis) / 100.0
            assert abs(by_gross - by_shift) < 1e-3, (rid, t.get("entry_ts"), by_gross, by_shift)
            checked += 1
    assert checked > 5000, "only %d trades checked; the rows stopped carrying gross_pct" % checked

    # A partial application is exactly the defect. Applying the basis to half the
    # trades must produce a mean a half-step away from the full application.
    tr = m.trades_of(rows["OP-10"])
    full = [t["gross_pct"] - 0.25 for t in tr]
    half = [t["gross_pct"] - (0.25 if i % 2 else 0.08) for i, t in enumerate(tr)]
    assert abs(sum(full) / len(full) - sum(half) / len(half)) > 0.05


def test_rule_and_invariant():
    """B: basis = max(declared, applied); nothing improves; corrections keep numbers."""
    payload = m.measure()
    assert payload["invariant_holds"], payload["rows_whose_published_mean_improves"]
    for r in payload["rows"]:
        # basis is published at 2dp (the tool rounds it), so the invariant is
        # "equals the max at publication precision", never below the measurement
        # by more than a half-cent of a basis point.
        got, want = r["basis_bps_rt"], max(r["declared_bps_rt"], r["measured_applied_bps"])
        assert got >= want - 0.005 and got <= want + 0.005, (r["id"], got, want)
        if r["direction"] == "declaration_corrected_to_measured":
            assert r["basis_bps_rt"] > r["declared_bps_rt"]
            assert r["after"]["mean_pct"] == r["before"]["mean_pct"], (
                "%s: a corrected declaration must not move the published number" % r["id"])
        if r["direction"] == "repriced_stricter":
            assert r["after"]["mean_pct"] <= r["before"]["mean_pct"] + 1e-9, r["id"]
        if r["direction"] == "already_at_declared":
            assert abs(r["measured_applied_bps"] - r["declared_bps_rt"]) < 0.02, r["id"]
    assert payload["counts"]["rows_audited"] == 34
    # the seven the earlier scan mis-read: the ledger stamp said 0, the net values
    # already carried the declared cost. Asserted as a subset: a row whose
    # declaration is already at its measurement joins the set and must not fail
    # the test (FU_MULTI_TREND after the 2026-12-26 merge).
    already = {r["id"] for r in payload["rows"] if r["direction"] == "already_at_declared"}
    assert {"KYT-01", "KYT-02", "KYT-03", "KYT-04", "CM-02", "HERMES-N08", "FX-05"} <= already, already


def test_published_files_carry_the_basis():
    """C: the check passes on the shipped files, and no row is off its basis."""
    hub = m.load_hub()
    summary = m.load_summary()
    bad = _bad(hub, summary)
    assert not bad, "check() rejected the shipped files:\n  " + "\n  ".join(bad[:6])
    srows = {r["id"]: r for r in summary["rows"]}
    for rid in m.DECISIONS:
        r = srows[rid]
        cb = r.get("cost_basis") or {}
        assert cb.get("basis_bps_rt") == r["cost_bps_round_trip"], rid
        # The published figure is the cost block's `after` until a later fill
        # re-mint supersedes it; the live value is then recorded in fill_remint.after.
        live = ((cb.get("fill_remint") or {}).get("after") or {}).get(
            "mean_pct", cb.get("after", {}).get("mean_pct"))
        assert live == r["mean_net_pct_per_trade"], rid
        assert cb.get("artifact") == m.ARTIFACT_REL, rid
        assert os.path.exists(os.path.join(ROOT, cb["artifact"])), rid


def test_negative_controls():
    """D: each way of relapsing is rejected."""
    hub = m.load_hub()
    summary = m.load_summary()

    # D1: half the trades repriced -> per-trade identity fails
    h1 = copy.deepcopy(hub)
    row = m.rows_by_id(h1)["OP-10"]
    for i, t in enumerate(m.trades_of(row)):
        if i % 2:
            t["net_pct"] = round(t["net_pct"] + 0.17, 4)      # charged 8 bps, not 25
    assert any("OP-10" in b for b in _bad(h1, summary)), "a partial repricing passed the gate"

    # D2: a repriced headline over un-restated trades
    h2 = copy.deepcopy(hub)
    row = m.rows_by_id(h2)["S1-MIMO"]
    row["evidence"]["mean_net_pct"] = round(row["evidence"]["mean_net_pct"] - 0.1, 4)
    assert any("S1-MIMO" in b for b in _bad(h2, summary)), "a headline moved off its trades passed"

    # D3: the disclosure marker removed
    h3 = copy.deepcopy(hub)
    row = m.rows_by_id(h3)["HRV-MEM-1"]
    row["evidence"].pop("cost_basis", None)
    assert any("HRV-MEM-1" in b for b in _bad(h3, summary)), "an undisclosed restatement passed"

    # D4: a declaration silently reverted (10 -> the old 20 stays, basis wrong)
    h4 = copy.deepcopy(hub)
    m.rows_by_id(h4)["HRV-MEM-1"]["cost_bps_rt"] = 10
    assert any("HRV-MEM-1" in b for b in _bad(h4, summary)), "a reverted declaration passed"

    # D5: a trade left on the old per-trade stamp
    h5 = copy.deepcopy(hub)
    m.trades_of(m.rows_by_id(h5)["EQ-06"])[0]["cost_bps_rt"] = 8
    assert any("EQ-06" in b for b in _bad(h5, summary)), "a trade stamp on another basis passed"


def test_board_wide_gate():
    """E: every restatable row on the board is at its declared cost (not just the audited ones)."""
    payload = m.measure()
    assert payload["board_scan"]["violating"] == [], payload["board_scan"]["violating"]
    assert payload["board_scan"]["consistent"] >= 170, payload["board_scan"]["consistent"]


def test_no_gross_rows_are_disclosed_not_skipped():
    """F: every row with no gross column carries an explicit marker and a bound."""
    hub = m.load_hub()
    rows = m.rows_by_id(hub)
    payload = m.measure()
    by_id = {r["id"]: r for r in payload["rows"]}
    no_gross = {r["id"] for r in payload["rows"] if not r["gross_available"]}
    assert no_gross, "the audited board always has rows without a gross column"
    for rid in sorted(no_gross):
        r = by_id[rid]
        assert r["not_restatable_from_ledger"] is True, rid
        assert r["applied_source"], rid
        cb = (rows[rid].get("evidence") or {}).get("cost_basis") or {}
        assert cb.get("status") == "not_restatable_from_ledger", (rid, cb.get("status"))
        assert cb.get("gross_available") is False, rid
        src = cb.get("applied_source", "").lower()
        assert "stamp" in src or ".py:" in src, (rid, src)
        assert r["bound_if_applied_zero"] and r["bound_if_applied_zero"].get("mean_pct") is not None, rid


def test_idempotent():
    """A second measurement on the republished files must not move a number."""
    hub = m.load_hub()
    rows = m.rows_by_id(hub)
    for rid in ("OP-10", "PC_JANUARY_MICROCAP", "HERMES-N04"):
        m1 = m.remeasure_row(rows[rid], m.DECISIONS[rid])
        assert m1["preserved_before"], rid
        # `after` is the cost restatement's own record; the file's live figure is
        # `published_after` and must agree with it.
        assert abs(m1["published_after"]["mean_pct"]
                   - rows[rid]["evidence"]["mean_net_pct"]) <= m.STAT_TOL, rid
        # the recorded delta is the HISTORICAL before -> after, not a second shift:
        # re-running must reproduce it from the preserved block, not recompute a 0
        block = (rows[rid]["evidence"]["cost_basis"] or {})
        assert abs((m1["delta_mean_pp"] or 0.0) - (block.get("delta_mean_pp") or 0.0)) <= 1e-9, rid
        assert abs((m1["after"]["mean_pct"] or 0.0)
                   - (block.get("after", {}).get("mean_pct") or 0.0)) <= m.STAT_TOL, rid


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-46s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-46s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
