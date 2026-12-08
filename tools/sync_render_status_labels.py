#!/usr/bin/env python3
"""Make the static render's status LABEL equal the export's status.

The renders are copied from the hub generator, then the review repo re-applies
its own transforms. A copied render can therefore carry a label the review's
export does not: measured 2026-12-08, 13 rows (BD-02, CH-A1, FX-07, ...) showed
upstream's ladder status while docs/strategies.json said otherwise. The pill
counts came from the export, so a reader saw "OBSERVE: 80" beside 81 OBSERVE
rows.

This tool rewrites ONLY the status label (data-status attribute, <td> label and
the row's status field in the embedded detail JSON). Every evidence chip, the
n/mean/t/PF values and all other bytes are left untouched, so a status sync is
not a data refresh.

    python tools/sync_render_status_labels.py --check   # exit 1 on any drift
    python tools/sync_render_status_labels.py           # apply
"""
from __future__ import annotations

import argparse
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
EXPORT = os.path.join(DOCS, "strategies.json")
PAGES = ("strategies.html",)

ROW_RE = re.compile(r"<tr class='row'[\s\S]*?</tr>")
ID_RE = re.compile(r"&quot;id&quot;: &quot;([^&]+)&quot;")
STATUS_ATTR_RE = re.compile(r"data-status='([A-Z_]+)'")
CELL_RE = re.compile(r"<td class='st s-([A-Z_]+)'>([A-Z_]+)")


def _statuses():
    doc = json.load(open(EXPORT, encoding="utf-8"))
    rows = doc.get("rows") or doc.get("strategies") or []
    return {str(r.get("id")): str(r.get("status") or "").upper() for r in rows}


def _rewrite_row(row, want):
    m = ID_RE.search(row)
    if not m:
        return row, None
    rid = m.group(1)
    if want.get(rid) is None:
        return row, None
    got_m = STATUS_ATTR_RE.search(row)
    got = got_m.group(1) if got_m else None
    if got == want[rid]:
        return row, None
    new = row
    if got_m:
        new = new.replace("data-status='%s'" % got, "data-status='%s'" % want[rid], 1)
    new = CELL_RE.sub(lambda mm: "<td class='st s-%s'>%s" % (want[rid], want[rid]), new, count=1)
    new = new.replace("&quot;status&quot;: &quot;%s&quot;" % got,
                      "&quot;status&quot;: &quot;%s&quot;" % want[rid], 1)
    return new, (rid, got, want[rid])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    want = _statuses()
    changed = []
    for name in PAGES:
        path = os.path.join(DOCS, name)
        body = open(path, encoding="utf-8", errors="replace").read()
        out, last = [], 0
        for m in ROW_RE.finditer(body):
            out.append(body[last:m.start()])
            new, change = _rewrite_row(m.group(0), want)
            out.append(new)
            if change:
                changed.append((name,) + change)
            last = m.end()
        out.append(body[last:])
        text = "".join(out)
        if changed and not a.check:
            open(path, "w", encoding="utf-8", newline="\n").write(text)
    print("status-label drift: %d" % len(changed))
    for c in changed:
        print("  %s: %s %s -> %s" % c)
    return 1 if (a.check and changed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
