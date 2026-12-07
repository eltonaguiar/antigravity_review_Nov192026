#!/usr/bin/env python3
"""Acceptance tests for tools/apply_hub_registration.py.

`plan()` is pure (page text in, page text + change list out), so the contract can be
checked without the 4 MB live page: a row whose registration fields match the hub is
left byte-identical, a drifted row is rewritten from the hub, the visible falsifier cell
keeps the renderer's 120-character truncation, and every measurement field survives.
"""
import html
import json
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import apply_hub_registration as ahr


def _page(detail, q_extra=" xq", fals=None):
    q = (detail["id"] + " " + str(detail.get("falsifier") or "") + q_extra).lower()
    fals = detail.get("falsifier") if fals is None else fals
    return (
        "<tr class='row' data-n='%s' data-detail='%s' data-q='%s'>"
        "<td class='fals'>%s</td></tr>"
        % (detail.get("n"), ahr.esc(json.dumps(detail)), ahr.esc(q),
           ahr.esc(str(fals or "")[:ahr.CELL_CHARS]))
    )


def _hub_row(**over):
    row = {
        "id": "EQ-09",
        "falsifier": "forward mean net excess vs SPY <= 0, or t < 2, at n>=72 forward monthly rebalance bars (n=24/48 diagnostic only)",
        "required_n": 72,
        "required_n_unit": "forward monthly rebalance bars (months)",
        "falsifier_state": "evaluated - forward mean clause not yet evaluable (forward n=0 < 72)",
    }
    row.update(over)
    return row


def _detail(**over):
    d = {"id": "EQ-09", "n": 406, "t": 3.95, "mean_net_pct": 1.4408,
         "falsifier": "excess vs SPY <= 0 for 12 months", "required_n": 24,
         "falsifier_state": "evaluated - excess +6.4%/yr > 0", "benchmark": {"verdict": "BEATS_BENCHMARK"}}
    d.update(over)
    return d


def test_in_sync_page_is_untouched():
    row = _hub_row()
    page = _page(row)
    new, changes, matched = ahr.plan(page, {"strategies": [row]})
    assert matched == 1
    assert changes == []
    assert new == page


def test_drifted_row_is_projected_from_the_hub():
    row = _hub_row()
    page = _page(_detail())
    new, changes, _ = ahr.plan(page, {"strategies": [row]})
    assert [c[0] for c in changes] == ["EQ-09"]
    assert set(changes[0][1]) == {"falsifier", "required_n", "required_n_unit", "falsifier_state"}
    detail = json.loads(html.unescape(new.split("data-detail='", 1)[1].split("' data-q=", 1)[0]))
    assert detail["required_n"] == 72
    assert detail["falsifier"] == row["falsifier"]
    # measurements, ledger and status are not this tool's to change
    assert detail["n"] == 406 and detail["t"] == 3.95 and detail["mean_net_pct"] == 1.4408
    assert detail["benchmark"] == {"verdict": "BEATS_BENCHMARK"}
    # the visible cell follows the hub, truncated the way the renderer does
    assert ahr.esc(row["falsifier"][:120]) in new
    assert "excess vs SPY &lt;= 0 for 12 months" not in new


def test_long_falsifier_is_truncated_in_the_cell_not_the_payload():
    long_fals = "if " + ("x" * 200) + " then falsified"
    row = _hub_row(falsifier=long_fals)
    page = _page(_detail(), fals="")
    new, _, _ = ahr.plan(page, {"strategies": [row]})
    detail = json.loads(html.unescape(new.split("data-detail='", 1)[1].split("' data-q=", 1)[0]))
    assert detail["falsifier"] == long_fals          # payload keeps the whole statement
    cell = re.search(r"<td class='fals'>(.*?)</td>", new, re.S).group(1)
    assert html.unescape(cell) == long_fals[:120]    # the cell shows the renderer's window


def test_search_blob_carries_the_new_falsifier():
    row = _hub_row()
    page = _page(_detail())
    new, _, _ = ahr.plan(page, {"strategies": [row]})
    q = html.unescape(new.split("data-q='", 1)[1].split("'>", 1)[0])
    assert row["falsifier"].lower() in q
    assert "excess vs spy <= 0 for 12 months" not in q
