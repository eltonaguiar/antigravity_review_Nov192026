#!/usr/bin/env python3
"""Project the hub's registration fields into the rendered hub page.

`docs/strategies_hub.json` is the registration record; `docs/strategies.html` is its
rendered form. This repo carries no page generator (the page is mirrored from the fte
repository), so a registration change used to be applied twice by hand -- once to the
hub and once to the page -- and the two could silently disagree.

This tool closes that gap for the fields the hub owns. It reads the hub, then rewrites
each page row's *registration* fields from it:

  * the `data-detail` JSON payload (what the row's detail panel renders),
  * the visible `td.fals` falsifier cell (the page prints the first 120 characters),
  * the `data-q` search/summary text (the row's lower-cased searchable blob).

Nothing else in a row is touched: the ledger, metrics, benchmark and status are the
generator's output and stay exactly as published.

    python tools/apply_hub_registration.py --check   # report drift, exit 1 if any
    python tools/apply_hub_registration.py --apply   # rewrite the drifted rows

The round-trip is exact: on an in-sync page `--check` reports zero drift and `--apply`
is a no-op (byte-identical output). Run `--check` after any hub registration edit.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
PAGE = os.path.join(ROOT, "docs", "strategies.html")

#: Hub fields this tool owns. They are page-registration text, not measurements.
FIELDS = ("falsifier", "required_n", "required_n_unit", "required_n_note",
          "falsifier_state", "falsifier_historical")

#: The renderer truncates the visible falsifier cell to this many characters
#: (verified against the 4 rows whose filed falsifier is longer than the cell).
CELL_CHARS = 120

ROW_RE = re.compile(r"<tr class='row'.*?</tr>", re.S)
DETAIL_RE = re.compile(r"data-detail='(.*?)' data-q='(.*?)'>", re.S)
FALS_RE = re.compile(r"(<td class='fals'>)(.*?)(</td>)", re.S)


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def load_hub():
    with open(HUB, encoding="utf-8") as fh:
        return json.load(fh)


def expected_detail(detail: dict, row: dict) -> dict:
    out = dict(detail)
    for k in FIELDS:
        if k in row and row[k] is not None:
            out[k] = row[k]
        else:
            out.pop(k, None)
    return out


def expected_q(q: str, old_fals: str, new_fals: str) -> str:
    """The search blob carries the lower-cased falsifier; swap that one span."""
    o, n = str(old_fals or "").lower(), str(new_fals or "").lower()
    if not o or o == n:
        return q
    if o not in q:
        raise SystemExit("page row's data-q does not contain its own falsifier text; "
                         "refusing to guess the search blob")
    return q.replace(o, n, 1)


def plan(page: str, hub: dict):
    """(new_page, changes, matched) where changes is [(row_id, [field, ...]), ...]."""
    by_id = {r["id"]: r for r in hub.get("strategies") or [] if r.get("id")}
    changes, out, cursor, seen = [], [], 0, set()
    for m in ROW_RE.finditer(page):
        row_html = m.group(0)
        dm = DETAIL_RE.search(row_html)
        if not dm:
            continue
        detail = json.loads(html.unescape(dm.group(1)))
        rid = detail.get("id")
        hub_row = by_id.get(rid)
        if hub_row is None:
            continue
        seen.add(rid)
        want = expected_detail(detail, hub_row)
        drifted = [k for k in FIELDS
                   if json.dumps(detail.get(k), sort_keys=True)
                   != json.dumps(want.get(k), sort_keys=True)]
        if not drifted:
            continue
        old_fals, new_fals = detail.get("falsifier"), hub_row.get("falsifier")
        q = html.unescape(dm.group(2))
        new_q = expected_q(q, old_fals, new_fals)
        new_row = row_html.replace(
            dm.group(0),
            "data-detail='%s' data-q='%s'>" % (esc(json.dumps(want)), esc(new_q)), 1)
        new_row = FALS_RE.sub(
            lambda mm: mm.group(1) + esc(str(new_fals or "")[:CELL_CHARS]) + mm.group(3),
            new_row, count=1)
        changes.append((rid, drifted))
        out.append(page[cursor:m.start()])
        out.append(new_row)
        cursor = m.end()
    out.append(page[cursor:])
    return "".join(out), changes, len(seen)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sync rendered hub rows to the hub's registration fields")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="report drift only (default)")
    g.add_argument("--apply", action="store_true", help="rewrite the page")
    args = ap.parse_args(argv)
    with open(PAGE, encoding="utf-8", newline="") as fh:
        page = fh.read()
    new_page, changes, seen = plan(page, load_hub())
    print("hub rows matched on the page: %d | drifted rows: %d" % (seen, len(changes)))
    for rid, fields in changes:
        print("  %-28s %s" % (rid, ", ".join(fields)))
    if args.apply:
        if new_page == page:
            print("no change (page already in sync)")
            return 0
        with open(PAGE, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_page)
        print("page rewritten: %s" % os.path.relpath(PAGE, ROOT))
        return 0
    if changes:
        print("DRIFT: run --apply to project the hub's registration fields into the page")
        return 1
    print("OK: every rendered row agrees with the hub on " + ", ".join(FIELDS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
