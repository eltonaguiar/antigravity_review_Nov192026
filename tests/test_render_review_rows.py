#!/usr/bin/env python3
"""Acceptance cases for tools/render_review_rows.py.

The defect being pinned: `docs/strategies.html` is upstream's render copied by
the mirror, so a row can describe a ledger that no longer exists. Measured
2026-12-08: ET-05 published `data-n=406` over 407 trades and ET-12 `1105` over
1106, and `docs/drilldown_v4.html`'s BD-02 card still said BLOCKED_ON_DATA while
the hub row was ELIMINATED with 105 trades.

Splicing the builder's row directly does NOT fix it, and these cases pin why:
the builder re-derives status/benchmark/falsifier state (it would demote four
OBSERVE rows and drop ET-05's quarantine disclosure), so the review side has to
carry those blocks from the hub.

Cases
  A row reproduces  -- a row the builder formats from the hub passes verify_row;
                       a mutated n, a missing benchmark chip and a quarantine row
                       without its chips each fail it
  B quarantine cell -- finalise_row adds the reason + pre-quarantine chips and
                       leaves a row the hub does not quarantine untouched
  C splice confine  -- only the named rows move; every other row and all
                       non-row bytes are byte-identical
  D drift detection -- a page row one trade behind its ledger is found by n
  E drilldown gate  -- a card must carry the hub's status/side/data/rule, and a
                       quarantined card its note (the shipped BD-02 card fails)
  F published files -- the live page's ledged rows all carry their ledger's n,
                       ET-05 still publishes QUARANTINED with its chips, and every
                       drilldown card reproduces from the hub

Runs standalone (python tests/test_render_review_rows.py) and under pytest.
"""
from __future__ import annotations

import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import render_review_rows as RR   # noqa: E402

HUB_ROW = {
    "id": "ET-05", "name": "vol_targeting", "asset_class": "ETF", "side": "LONG",
    "status": "OBSERVE", "rule": "vol_targeting", "falsifier": "mean net <= 0",
    "hold": "per registry", "cost_bps_rt": 8, "required_n": 100,
    "data_source": "panel", "code_path": "tools/registry_measure.py",
    "source_file": "buffy.json", "source_doc": "research/x.py",
    "status_source": "computed from ledger", "falsifier_state": "evaluated",
    "oos": {"cutoff": "2013-06-03", "n": 163, "cluster_t": 2.24},
    "oos_contradicts": None, "forward_window": True,
    "benchmark": {"benchmark": "SPY buy-and-hold", "window": "1993 to 2026",
                  "strat_ann_pct": 4.6, "bench_ann_pct": 8.7,
                  "excess_ann_pct": -4.1, "verdict": "LAGS_BENCHMARK"},
    "horizon": {"code": "SWING", "label": "5-30d", "source": "trades"},
    "evidence": {"n": 407, "mean_net_pct": 0.4128, "t": 2.95, "pf": 1.43,
                 "winrate_pct": 58.23, "winrate_claim_pct": 58.23,
                 "price_coverage": {"n": 407, "n_priced": 407},
                 "t_iid": 2.95, "t_source": "entry-date clustered (entry_ts)",
                 "n_clusters": 400, "design_effect": 1.02,
                 "trades": [{"entry_ts": "2024-01-01", "net_pct": 1.0}] * 3},
}


def _row(hub_row, n=None, detail_patch=None, cell=None, chip=True):
    """A row in the builder's own template shape, as finalise/verify read it."""
    ev = hub_row["evidence"]
    n = ev["n"] if n is None else n
    detail = {k: hub_row.get(k) for k in
              ("status", "rule", "falsifier", "hold", "cost_bps_rt", "required_n",
               "data_source", "code_path", "status_source", "source_file",
               "falsifier_state", "source_doc", "oos_contradicts",
               "forward_window", "benchmark", "horizon")}
    detail.update({"id": hub_row["id"], "tier": "BACKTEST", "oos_split": hub_row["oos"]})
    for k in RR.EVIDENCE_DERIVED:
        detail[k] = ev.get(k)
    detail["n"] = n
    detail.update(detail_patch or {})
    bench = hub_row.get("benchmark") or {}
    lag = ("<br><span class='lag'>LAGS SPY %+.1f%%/yr</span>" % bench["excess_ann_pct"]
           if chip and bench.get("verdict") == "LAGS_BENCHMARK" else "")
    cell = cell if cell is not None else "<td class='st s-%s'>%s%s</td>" % (
        hub_row["status"], hub_row["status"], lag)
    return ("<tr class='row' data-status='%s' data-n='%s' data-mean='%s' data-gross='0.493'"
            " data-t='%s' data-pf='%s' data-wr='%s' data-detail='%s' data-q='x'>"
            "%s<td class='num'>%s</td><td class='num'>+0.493</td>"
            "<td class='num'>%+.3f</td><td class='num'>%s</td><td class='num'>1.43</td>"
            "<td class='num'>%.1f%%</td></tr>"
            % (hub_row["status"], n, ev["mean_net_pct"],
               "" if ev["t"] is None else ev["t"], ev["pf"], ev["winrate_pct"],
               html.escape(json.dumps(detail), quote=True), cell, n,
               ev["mean_net_pct"], RR.REMINT.render_t_cell(n, ev["t"]),
               ev["winrate_pct"]))


def test_row_reproduces_from_the_hub():
    """A: the builder's row of the hub's facts passes every check."""
    assert RR.verify_row(_row(HUB_ROW), HUB_ROW) == []


def test_row_that_lags_the_ledger_is_caught():
    """A: a row one trade behind its ledger is not the hub's row."""
    problems = RR.verify_row(_row(HUB_ROW, n=406), HUB_ROW)
    assert any("data-n" in p or "n cell" in p for p in problems), problems
    assert any("detail n" in p for p in problems), problems


def test_row_without_the_benchmark_chip_is_caught():
    """A: the review benchmark vintage must be rendered, not dropped."""
    assert RR.verify_row(_row(HUB_ROW), HUB_ROW) == []
    stripped = _row(HUB_ROW, chip=False)               # builder dropped the chip
    problems = RR.verify_row(stripped, HUB_ROW)
    assert any("benchmark verdict" in p for p in problems), problems


def test_quarantine_row_keeps_its_chips():
    """A+B: a QUARANTINED row must publish the chips the builder cannot emit."""
    q = dict(HUB_ROW, status="QUARANTINED", status_before_quarantine="OBSERVE",
             quarantine_reason="damped SPY return ratio 0.77, undeclared",
             quarantined=True)
    bare = _row(q)
    problems = RR.verify_row(bare, q)
    assert any("price identity failed" in p for p in problems), problems
    assert any("pre-quarantine" in p for p in problems), problems
    fixed = RR.finalise_row(bare, q)
    assert RR.RSS.SHORT_NOTE in fixed
    assert "pre-quarantine: OBSERVE" in fixed
    assert q["quarantine_reason"] in fixed
    # finalise must not invent a quarantine note on a row the hub did not withhold
    plain = _row(HUB_ROW)
    assert RR.finalise_row(plain, HUB_ROW) == plain


def test_splice_is_byte_confined():
    """C: only the named rows move; every other byte is identical."""
    other = dict(HUB_ROW, id="ET-12")
    page = "<table>%s%s</table>" % (_row(HUB_ROW, n=406), _row(other))
    new = _row(HUB_ROW)
    out, problems = RR.splice_rows(page, {"ET-05": new}, ["ET-05"])
    assert not problems, problems
    assert new in out
    # the unnamed row and all non-row bytes are byte-identical
    assert _row(other) in out
    assert "<table>" in out and "</table>" in out
    # an id with no row on the page is refused, never silently skipped
    try:
        RR.splice_rows(page, {"GHOST": new}, ["GHOST"])
    except SystemExit as exc:
        assert "GHOST" in str(exc), str(exc)
    else:
        raise AssertionError("splicing an id the page does not carry must raise")


def test_drift_ids_finds_a_lagging_row():
    """D: the page row one trade behind its ledger is the id to re-render."""
    other = dict(HUB_ROW, id="ET-12")
    page = "<table>%s%s</table>" % (_row(HUB_ROW, n=406), _row(other))
    assert RR.drift_ids(page, {"ET-05": HUB_ROW, "ET-12": other}) == ["ET-05"]
    assert RR.drift_ids("<table>%s</table>" % _row(HUB_ROW),
                        {"ET-05": HUB_ROW}) == []


def test_drift_ids_finds_a_status_the_hub_does_not_carry():
    """D: a copied render that demotes a row the hub keeps at a lower rung."""
    page = "<table>%s</table>" % _row(HUB_ROW)
    demoted = dict(HUB_ROW, status="ELIMINATED")   # what upstream's page now prints
    page = "<table>%s</table>" % _row(demoted)
    assert RR.drift_ids(page, {"ET-05": HUB_ROW}) == ["ET-05"]
    # and a page row that carries the hub's status is not scheduled
    assert RR.drift_ids("<table>%s</table>" % _row(HUB_ROW), {"ET-05": HUB_ROW}) == []


def _card(rid, status, side, data, rule, extra=""):
    return ("<div class='card' id='%s'><h3>n <span class='cls'>ETF</span></h3>"
            "<div class='kpis2'><div>id <b>%s</b></div>"
            "<div>agent / code_path owner <b>buffy</b></div>"
            "<div>status <b>%s</b></div><div>side <b>%s</b></div>"
            "<div>data <b>%s</b></div><div>asset class <b>ETF</b></div></div>"
            "<div class='meta'>rule: %s</div>%s</div>"
            % (rid, rid, status, side, data, rule, extra))


def test_drilldown_card_must_match_the_hub():
    """E: the shipped BD-02 card (BLOCKED_ON_DATA over ELIMINATED) must fail."""
    hub = {"BD-02": {"status": "ELIMINATED", "side": "LONG", "data_source": "FRED",
                     "rule": "curve_steepener [FRED T10Y2Y; TLT as the duration leg]"}}
    good = _card("BD-02", "ELIMINATED", "LONG", "FRED", "curve_steepener [FRED T10Y2Y; TLT as the duration leg]")
    assert RR.check_drilldown(good, hub) == []
    stale = _card("BD-02", "BLOCKED_ON_DATA", "BOTH", "yfinance",
                  "Steepener when 2s10s &lt; 50bps and the Fed is cutting; flattener otherwise")
    problems = RR.check_drilldown(stale, hub)
    assert any("status" in p for p in problems), problems
    assert any("side" in p for p in problems), problems
    assert any("data_source" in p for p in problems), problems
    assert any("rule" in p for p in problems), problems
    # a card for an id the hub does not carry, and a missing card, both fail
    assert RR.check_drilldown(_card("GHOST", "OBSERVE", "LONG", "x", "y"), hub)
    assert any("no cards" in p for p in RR.check_drilldown("", hub))
    # a hub row with no card at all is a missing card, not a pass
    other = dict(hub["BD-02"], **{"id": "BD-04"})
    hub2 = dict(hub, **{"BD-04": other})
    assert any("missing cards" in p for p in RR.check_drilldown(good, hub2))


def test_drilldown_quarantine_card_keeps_its_note():
    """E: a quarantined card without its reason is the disclosure loss again."""
    hub = {"ET-05": {"status": "QUARANTINED", "side": "LONG", "data_source": "panel",
                     "rule": "vol_targeting", "quarantine_reason": "ratio 0.77",
                     "status_before_quarantine": "OBSERVE"}}
    bare = _card("ET-05", "QUARANTINED", "LONG", "panel", "vol_targeting")
    problems = RR.check_drilldown(bare, hub)
    assert any("quarantined" in p for p in problems), problems
    note = ("<div class='meta'>quarantined: OBSERVE &mdash; ratio 0.77</div>")
    assert RR.check_drilldown(
        _card("ET-05", "QUARANTINED", "LONG", "panel", "vol_targeting", note), hub) == []


def test_published_files_are_the_hubs():
    """F: the shipped page and drilldown carry the hub of record."""
    page = open(RR.PAGE, encoding="utf-8", errors="replace").read()
    hub = json.load(open(RR.HUB, encoding="utf-8"))
    by_id = {r["id"]: r for r in hub["strategies"]}
    assert RR.drift_ids(page, by_id) == [], "a page row lags its ledger"
    rows = RR.REMINT._rows_by_id(page)
    for rid in ("ET-05", "ET-12"):
        problems = RR.verify_row(rows[rid], by_id[rid])
        assert not problems, problems
    # the quarantine disclosure survives the re-render
    assert RR.RSS.SHORT_NOTE in rows["ET-05"]
    assert "pre-quarantine: %s" % by_id["ET-05"]["status_before_quarantine"] in rows["ET-05"]
    drill = open(RR.DRILL, encoding="utf-8", errors="replace").read()
    assert RR.check_drilldown(drill, by_id) == []


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-52s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-52s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
