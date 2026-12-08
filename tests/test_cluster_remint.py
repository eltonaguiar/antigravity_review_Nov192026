#!/usr/bin/env python3
"""Acceptance cases for tools/cluster_mint.py and tools/remint_hub_clusters.py.

The defect being pinned: `clustered_stats()` did not read the `entry_date` key
family, so every date-stamped ledger collapsed into one empty-day bucket. 24
rows published `n_clusters=1` while spanning up to 361 distinct dates, lost
their clustered t and could not rank; `T-ETF-01` published `t_iid=-17.89` on
n=2. The review hub is a MANUAL mirror of upstream's, so the upstream fix did
not reach it.

Cases
  A cluster count     -- three points on three dates are three clusters; a
                         ledger stamped `entry_date` is clustered by date, not
                         folded into one empty bucket (the shipped defect)
  B invariant         -- one cluster over several dates raises, and the error
                         names the row and the field
  C t_iid floor       -- a trade-level t is withheld below 30 trades and says so
  D one mint          -- tools/cost_basis_restatement.py recomputes the SAME
                         clustered t as tools/cluster_mint.py (it used to carry
                         its own copy of the stale key list, which failed the
                         cost-basis gate on the re-minted hub)
  E page render       -- the t cell / data-t formatting rules reproduce the
                         published page, and a re-render moves only t bytes
  F published files   -- the hub, the summary export and the page each carry the
                         row's own minted cluster statistics
  G split floor       -- the fixed IS/OOS split withholds its trade-level t on a
                         half below 30 trades and says why (T-ETF-01 published
                         oos.t=-17.89 on n=2 in the same payload)
  H split date family -- the split reads entry_date/entry_utc, not entry_ts alone,
                         so a date-stamped ledger is not dumped into one half
  I split render      -- the visible IS/OOS cell prints "t withheld: n<30" and
                         the re-render touches only that row's split bytes
  J n=0 over a ledger -- a page row that says n=0 while its hub row carries
                         trades is FLAGGED and REFUSED, never skipped: after the
                         bond-ledger restore BD-02/04/08/10 published n=0 beside
                         105-143 trades, and an allowlist kept the gap open
  K n lagging ledger -- a page row one trade behind its ledger (ET-05 406->407,
                         ET-12 1105->1106) is the SAME defect one trade smaller:
                         flagged, refused, and reported as page_n_drift with no
                         "stale count" carve-out

Runs standalone (python tests/test_cluster_remint.py) and under pytest.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cluster_mint as CM          # noqa: E402
import cost_basis_restatement as CBR  # noqa: E402
import remint_hub_clusters as R    # noqa: E402


def _trade(day, net, key="entry_date"):
    return {key: day, "exit_date": day, "net_pct": net}


def test_three_points_three_dates_is_three_clusters():
    """A: the case upstream's own suite pins."""
    trades = [_trade("2024-01-02", 1.0), _trade("2024-01-03", 2.0),
              _trade("2024-01-04", 3.0)]
    block = CM.cluster_t_block(trades, row_id="A-1")
    assert block["n_clusters"] == 3, block
    assert block["distinct_entry_dates"] == 3, block
    assert block["design_effect"] == 1.0, block
    assert block["t"] is not None, block


def test_entry_date_stamped_ledger_gets_a_clustered_t():
    """A: the shipped defect - a ledger stamped only `entry_date`."""
    trades = [_trade("2024-02-0%d" % d, -1.0) for d in (1, 2, 3)] + \
             [_trade("2024-02-03", 0.5)]
    block = CM.cluster_t_block(trades, row_id="B-2")
    assert block["n_clusters"] == 3, block
    assert block["t"] is not None, "a date-stamped ledger must publish a clustered t"
    assert "entry_date" in block["t_source"], block["t_source"]


def test_invariant_names_the_row_over_one_cluster_and_two_dates():
    """B: n_clusters=1 over two dates is the defect, and the error names it."""
    try:
        CM.assert_cluster_invariant("BAD-ROW", 1, 2, n=9)
    except CM.ClusterInvariantError as exc:
        assert "BAD-ROW" in str(exc), str(exc)
        assert "2 distinct entry dates" in str(exc), str(exc)
    else:
        raise AssertionError("one cluster over two dates must raise")


def test_single_date_ledger_is_allowed_one_cluster():
    """B: one cluster is honest when the ledger really holds one date."""
    trades = [_trade("2024-03-01", 1.0), _trade("2024-03-01", -0.5)]
    block = CM.cluster_t_block(trades, row_id="C-3")
    assert block["n_clusters"] == 1
    assert block["t"] is None
    assert block["t_source"] == "undefined (single entry-date cluster)", block["t_source"]


def test_t_iid_withheld_below_thirty_trades():
    """C: a trade-level t on 2 marks is arithmetic, not evidence."""
    trades = [_trade("2024-04-01", -0.3211), _trade("2024-04-01", -0.2871)]
    block = CM.cluster_t_block(trades, row_id="T-ETF-01")
    assert block["t_iid"] is None, block
    assert "n=2" in block["t_iid_suppressed"], block["t_iid_suppressed"]


def test_cost_basis_recomputes_the_same_clustered_t():
    """D: one mint - the cost-basis gate must not carry its own key list."""
    trades = [_trade("2024-05-0%d" % d, v) for d, v in
              ((1, 0.4), (2, -0.2), (3, 0.9), (4, 0.1), (5, -0.5))]
    cs = CM.clustered_stats(trades, row_id="D-4")
    cb = CBR.clustered(trades)
    assert cb["n_clusters"] == cs["n_clusters"] == 5, (cb, cs)
    assert cb["t"] == cs["t_clustered"], (cb, cs)
    # and the gate's own headline t agrees with what the shipped hub publishes
    hub = R.json.load(open(R.HUB, encoding="utf-8"))
    checked, bad = 0, []
    for row in hub["strategies"]:
        ev = row.get("evidence") or {}
        if not (ev.get("trades") or []) or ev.get("t") is None:
            continue
        fresh, _src, _ov = CBR.headline_t(ev["trades"])
        checked += 1
        if fresh is None or abs(fresh - ev["t"]) > 0.011:
            bad.append((row.get("id"), ev.get("t"), fresh))
    assert checked > 100, checked
    assert not bad, "published t disagrees with the gate's recomputation: %r" % bad[:5]


def test_page_cell_formatting_matches_the_builder():
    """E: the t cell rules the published page already uses."""
    assert R.render_t_cell(43, None) == "-"
    assert R.render_t_cell(43, 0.58) == "0.58"
    assert R.render_t_cell(2, None) == (
        "<span class='ext' title='n=2, below the 30-trade floor for a t'>"
        "&ndash; (n&lt;30)</span>")
    assert R.render_data_t(None) == "" and R.render_data_t(3.0) == "3.0"


def test_page_rewrite_moves_only_t_bytes():
    """E: a re-render of a synthetic page changes the t family and nothing else."""
    import json
    import html

    def row(rid, n, t, t_source, cls="X"):
        detail = {"id": rid, "n": n, "t": t, "pf": 1.0, "t_source": t_source,
                  "n_clusters": 1, "design_effect": float(n or 0), "rule": "r"}
        return ("<tr class='row' data-n='%s' data-t='%s' data-detail='%s' data-q='x'>"
                "<td class='num'>%s</td><td class='num'>+0.1</td>"
                "<td class='num'>+0.433</td><td class='num'>%s</td></tr>"
                % (n, R.render_data_t(t), html.escape(json.dumps(detail), quote=True),
                   n, R.render_t_cell(n, t)))

    page = "<table>%s%s</table>" % (
        row("R-1", 43, None, "undefined (single entry-date cluster)"),
        row("R-2", 12, None, "undefined (single entry-date cluster)"))
    hub_by_id = {"R-1": {"evidence": {"trades": [1], "n": 43, "t": 0.58, "t_iid": 0.44,
                                     "t_source": "entry-date clustered (entry_date)",
                                     "n_clusters": 42, "design_effect": 1.02}},
                 "R-2": {"evidence": {"trades": [1], "n": 12, "t": 1.49,
                                      "t_iid": None,
                                      "t_source": "entry-date clustered (entry_date)",
                                      "n_clusters": 11, "design_effect": 1.09}}}
    out, changes, problems = R.rewrite_page(page, hub_by_id)
    assert not problems, problems
    assert [c["id"] for c in changes] == ["R-1", "R-2"], changes
    assert "data-t='0.58'" in out and ">0.58<" in out
    # R-2 stays under the 30-trade floor: the cell does not move, the payload does
    assert "&ndash; (n&lt;30)" in out and "data-t='1.49'" in out
    assert R.rewrite_page(out, hub_by_id)[1] == [], "a second render must be a no-op"


def _split_trade(day, net, key="entry_ts"):
    return {key: day, "exit_ts": day, "net_pct": net}


def test_split_withholds_t_below_thirty_trades():
    """G: the fixed IS/OOS split is the same arithmetic the t_iid floor stops."""
    trades = [_split_trade("2026-12-03", -0.3211), _split_trade("2026-12-03", -0.2871)]
    split = CM.split_block(trades, row_id="T-ETF-01")
    assert split["oos"]["n"] == 2, split
    assert split["oos"]["t"] is None, split
    assert "n=2" in split["oos"]["t_suppressed"], split
    # no in-sample half: the cell already prints no t, and the payload says why
    cell = R.render_split_cell(split)
    assert "no earlier history" in cell and "t withheld" not in cell, cell
    mixed = [_split_trade("2018-06-0%d" % d, 1.0) for d in (1, 2)] + \
            [_split_trade("2026-12-03", -0.3211), _split_trade("2026-12-03", -0.2871)]
    mixed_split = CM.split_block(mixed, row_id="MIXED")
    cell = R.render_split_cell(mixed_split)
    assert cell.count("t withheld") == 2 and "n2&lt;30" in cell, cell
    # a half at the floor keeps its t
    trades = [_split_trade("2026-11-%02d" % (d + 1), (d % 7) - 2.0) for d in range(30)]
    split = CM.split_block(trades, row_id="BIG")
    assert split["oos"]["n"] == 30 and split["oos"]["t"] is not None, split


def test_split_reads_the_entry_date_family():
    """H: entry_date/entry_utc ledgers must not land entirely in one half."""
    trades = [_split_trade("2018-06-0%d" % d, 1.0 + d / 10.0, key="entry_date")
              for d in (1, 2)] + \
             [_split_trade("2020-06-0%d" % d, 2.0 + d / 10.0, key="entry_utc")
              for d in (1, 2)]
    split = CM.split_block(trades, row_id="DATE-KEYED")
    assert split["is"]["n"] == 2 and split["is"]["mean"] == 1.15, split
    assert split["is"]["t"] is None, split
    assert split["oos"]["n"] == 2 and split["oos"]["mean"] == 2.15, split
    assert split["oos"]["t"] is None, split
    assert "t_suppressed" in split["is"] and "t_suppressed" in split["oos"], split


def test_split_cell_and_page_rewrite_move_only_split_bytes():
    """I: the cell states the withhold, and the re-render is byte-confined."""
    import json
    import html
    old_split = {"is": {"n": 0, "mean": None, "t": None},
                 "oos": {"n": 2, "mean": -0.304, "t": -17.89}}
    detail = {"id": "T-ETF-01", "n": 2, "t": None, "pf": 0.0,
              "t_source": "undefined (single entry-date cluster)",
              "n_clusters": 1, "design_effect": 2.0, "split": old_split}
    span = R.render_split_span(old_split)
    assert span and "no earlier history" in span
    page = ("<table><tr class='row' data-n='2' data-t='' data-detail='%s' data-q='x'>"
            "<td>ETF</td><td class='st s-OBSERVE'>OBSERVE<br>%s</td>"
            "<td class='num'>2</td><td class='num'>-0.104</td>"
            "<td class='num'>-0.304</td><td class='num'>%s</td>"
            "<td class='num'>0.00</td></tr></table>"
            % (html.escape(json.dumps(detail), quote=True), span,
               R.render_t_cell(2, None)))
    hub_by_id = {"T-ETF-01": {"evidence": {
        "trades": [_split_trade("2026-12-03", -0.3211),
                   _split_trade("2026-12-03", -0.2871)],
        "n": 2, "t": None, "t_iid": None,
        "t_iid_suppressed": "n=2 < 30: a trade-level t is not published on a sample this small",
        "t_source": "undefined (single entry-date cluster)",
        "n_clusters": 1, "design_effect": 2.0}}}
    out, changes, problems = R.rewrite_page(page, hub_by_id)
    assert not problems, problems
    assert len(changes) == 1 and "split" in changes[0], changes
    assert "-17.89" not in out, out
    assert "t_suppressed" in out and "withheld on a half" in out, out
    # the row still carries one span, and a second render is a no-op
    assert out.count("<span class='rule' title='no trade entered") == 1, out
    assert R.rewrite_page(out, hub_by_id)[1] == [], "second render must be a no-op"
    assert R.audit_page(out, hub_by_id)[0] == [], R.audit_page(out, hub_by_id)[0]


def test_page_row_at_n_zero_for_a_ledged_row_is_refused():
    """J: a page row at n=0 over a ledger with trades fails, it is not skipped."""
    import json
    import html

    hub_row = {"status": "ELIMINATED", "evidence": {
        "trades": [_trade("2024-01-0%d" % d, 0.1) for d in (1, 2, 3)],
        "n": 105, "t": -0.7, "t_iid": -0.7,
        "t_source": "entry-date clustered (entry_date)",
        "n_clusters": 105, "design_effect": 1.0}}
    hub_by_id = {"BD-02": hub_row}

    def page_for(detail, n_cell):
        return ("<tr class='row' data-n='%s' data-t='%s' data-detail='%s' data-q='x'>"
                "<td>BOND</td><td class='st s-ELIMINATED'>ELIMINATED</td>"
                "<td class='prov p-none'>no closed trades</td>"
                "<td class='num'>%s</td><td class='num'>-</td><td class='num'>-</td>"
                "<td class='num'>%s</td><td class='num'>-</td><td class='num'>-</td>"
                "</tr>"
                % (detail["n"], R.render_data_t(detail.get("t")),
                   html.escape(json.dumps(detail), quote=True), n_cell,
                   R.render_t_cell(detail["n"], detail.get("t"))))

    stale = {"id": "BD-02", "n": 0, "t": None, "pf": None, "t_source": None,
             "n_clusters": None, "design_effect": None, "rule": "r"}
    page = page_for(stale, "0")

    problems, rows = R.audit_page(page, hub_by_id)
    assert rows == 0, "a row at n=0 must not count as a checked row: %r" % rows
    assert any("BD-02" in p and "n=0" in p for p in problems), problems

    out, changes, rproblems = R.rewrite_page(page, hub_by_id)
    assert out == page and not changes, "the row must not be rewritten: %r" % changes
    assert any("refusing" in p for p in rproblems), rproblems

    assert R.page_rows_predating_ledger(page, hub_by_id) == ["BD-02"]
    # No allowlist may exist: the exemption is what let the contradiction ship.
    assert not hasattr(R, "STALE_ROW_PAGE_VS_LEDGER"), (
        "an allowlist of rows excused from the n=0 check must not exist")
    # The same row at the ledger's own count is accepted (the fix is a render,
    # not a ban): every PAGE_KEY matches the hub, so nothing is flagged.
    fixed = dict(stale, n=105, t=-0.7, t_iid=-0.7, pf=0.83,
                 t_source="entry-date clustered (entry_date)",
                 n_clusters=105, design_effect=1.0)
    fixed_problems, fixed_rows = R.audit_page(page_for(fixed, "105"), hub_by_id)
    assert fixed_rows == 1 and not fixed_problems, fixed_problems


def test_page_row_lagging_its_ledger_by_a_trade_is_refused():
    """K: a lagging n is the n=0 defect one trade smaller, and it must fail."""
    import json
    import html

    hub_by_id = {"ET-05": {
        "status": "QUARANTINED",
        "evidence": {
            "trades": [_trade("2024-01-0%d" % d, 0.1) for d in (1, 2, 3)],
            "n": 407, "t": 2.95, "t_iid": 2.95,
            "t_source": "entry-date clustered (entry_ts)",
            "n_clusters": 400, "design_effect": 1.02}}}

    def page_for(n):
        detail = {"id": "ET-05", "n": n, "t": 2.95, "pf": 1.43,
                  "t_iid": 2.95, "t_source": "entry-date clustered (entry_ts)",
                  "n_clusters": 400, "design_effect": 1.02, "rule": "r"}
        return ("<tr class='row' data-n='%s' data-t='2.95' data-detail='%s' data-q='x'>"
                "<td>ETF</td><td class='st s-QUARANTINED'>QUARANTINED</td>"
                "<td class='prov p-led'>LEDGER</td>"
                "<td class='num'>%s</td><td class='num'>+0.493</td>"
                "<td class='num'>+0.413</td><td class='num'>%s</td>"
                "<td class='num'>1.43</td><td class='num'>58.2%%</td></tr>"
                % (n, html.escape(json.dumps(detail), quote=True), n,
                   R.render_t_cell(n, 2.95)))

    page = page_for(406)
    problems, rows = R.audit_page(page, hub_by_id)
    assert rows == 0, "a lagging row must not count as a checked row: %r" % rows
    assert any("ET-05" in p and "lags its ledger" in p for p in problems), problems

    drift = R.page_n_drift(page, hub_by_id)
    assert drift == [{"id": "ET-05", "page_n": 406, "hub_n": 407}], drift

    out, changes, rproblems = R.rewrite_page(page, hub_by_id)
    assert out == page and not changes, "the row must not be rewritten: %r" % changes
    assert any("refusing to re-mint" in p for p in rproblems), rproblems

    # The same row at the ledger's own count is accepted: the fix is a render.
    fixed_problems, fixed_rows = R.audit_page(page_for(407), hub_by_id)
    assert fixed_rows == 1 and not fixed_problems, fixed_problems
    assert R.page_n_drift(page_for(407), hub_by_id) == []


def test_published_page_has_no_n_drift():
    """K: the shipped page carries its ledger's n on every ledged row."""
    text = open(R.PAGE, encoding="utf-8", errors="replace").read()
    hub = R.json.load(open(R.HUB, encoding="utf-8"))
    hub_by_id = {r["id"]: r for r in hub["strategies"]}
    drift = R.page_n_drift(text, hub_by_id)
    assert drift == [], "page rows lag their ledger: %r" % drift[:5]


def test_published_files_carry_the_mint():
    """F: hub + summary + page reproduce every row's own ledger."""
    rc = R.main(["--check"])
    assert rc == 0, "tools/remint_hub_clusters.py --check failed"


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
