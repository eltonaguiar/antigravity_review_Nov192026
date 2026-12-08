#!/usr/bin/env python3
"""Stamp the merged hub page's status counts from the hub JSON, and refuse to guess.

docs/strategies_merged.html carried a hand-typed status legend: "CANDIDATE 74 /
ACCUMULATING 70" while the file that drives every row (docs/strategies_hub.json)
held 18 CANDIDATE and no INSUFFICIENT_EVIDENCE at all. The tab label repeated the
74, and a third surface (status_derived.html) said 27. Three vintages of one
number, none of them read from the artifact they described - the audit at
docs/review_2026-12-08/hub_entry_audit.json is what caught it.

The hub is the source of record (tools/reconcile_strategies_status.py already
moves the export and both renders toward it). This tool makes the page's counts a
projection of the hub rather than a second opinion:

  * every `<td data-count="STATUS">` cell is rewritten from the hub's rows;
  * a `<script type="application/json" id="hub-status-counts">` block records the
    counts, the row count and the hub's generated_at so an auditor can compare
    the rendered page against the artifact without executing JS;
  * the page's own JS re-derives the same numbers from the same file on load, so
    a stale stamp cannot outlive a hub refresh that ships without a rebuild;
  * a hub whose declared `status_counts` disagrees with its own rows is a hard
    error: stamping it would publish a claim the artifact does not support.

Execution tiers are derived by a stated rule, not read: LIVE_PAPER_ROWS counts
rows holding at least one closed trade marked LIVE_PAPER or PAPER_FORWARD;
BACKTEST_ONLY_ROWS counts rows with closed trades and no live/paper trade.

    python tools/stamp_status_counts.py            # apply
    python tools/stamp_status_counts.py --check    # exit 1 on drift, write nothing
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
PAGE = os.path.join(DOCS, "strategies_merged.html")

LIVE_TIERS = {"LIVE_PAPER", "PAPER_FORWARD"}
CELL_RE = re.compile(r'\bdata-count="([A-Z_]+)"')
BLOCK_RE = re.compile(
    r'<script type="application/json" id="hub-status-counts">\s*(\{.*?\})\s*</script>', re.S)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def iter_cells(text):
    """Yield (inner_start, inner_end, key, open_tag_end) for every <td data-count=...>.

    A quote-aware scan, because a status definition contains a bare ">" ("n>=300",
    ">5 years") and a regex that stops at the first ">" eats the rest of the tag.
    """
    pos = 0
    while True:
        i = text.find("<td", pos)
        if i < 0:
            return
        j, quote = i + 3, None
        while j < len(text):
            ch = text[j]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in ('"', "'"):
                quote = ch
            elif ch == ">":
                break
            j += 1
        tag = text[i:j + 1]
        k = text.find("</td>", j)
        if k < 0:
            return
        m = CELL_RE.search(tag)
        if m:
            yield j + 1, k, m.group(1), j + 1
        pos = k + len("</td>")


def derive(hub):
    """Return {"rows","status_counts","tier_counts","declared","declared_drift"}."""
    rows = hub.get("strategies") or hub.get("rows") or []
    counts = Counter(str(r.get("status") or "UNKNOWN").upper() for r in rows if r is not None)
    tiers = {"LIVE_PAPER_ROWS": 0, "BACKTEST_ONLY_ROWS": 0}
    for r in rows:
        if r is None:
            continue
        trades = ((r.get("evidence") or {}).get("trades")) or []
        live = any(str((t or {}).get("tier") or "").upper() in LIVE_TIERS for t in trades)
        if live:
            tiers["LIVE_PAPER_ROWS"] += 1
        elif trades:
            tiers["BACKTEST_ONLY_ROWS"] += 1
    declared = {str(k).upper(): int(v) for k, v in (hub.get("status_counts") or {}).items()}
    drift = sorted(k for k in set(declared) | set(counts)
                   if declared.get(k, 0) != counts.get(k, 0))
    return {"rows": len(rows), "status_counts": dict(sorted(counts.items())),
            "tier_counts": dict(sorted(tiers.items())), "declared": declared,
            "declared_drift": drift}


def payload_for(hub, d):
    return {
        "schema": "hub-status-counts/v1",
        "source": "docs/strategies_hub.json",
        "hub_generated_at": hub.get("generated_at"),
        "hub_gate_applied_at": hub.get("gate_applied_at"),
        "rows": d["rows"],
        "status_counts": d["status_counts"],
        "tier_counts": d["tier_counts"],
        "rule_live_paper_rows": "a closed trade marked LIVE_PAPER or PAPER_FORWARD",
        "rule_backtest_only_rows": "closed trades exist, none marked live/paper",
    }


def stamp_text(text, d, payload):
    """Rewrite every data-count cell and the JSON block; return (text, applied)."""
    applied, out, cursor = {}, [], 0
    for start, end, key, _tag_end in list(iter_cells(text)):
        want = d["status_counts"].get(key, d["tier_counts"].get(key, 0))
        applied[key] = want
        out.append(text[cursor:start])
        out.append(str(want))
        cursor = end
    out.append(text[cursor:])
    text = "".join(out)
    block = ('<script type="application/json" id="hub-status-counts">%s</script>'
             % json.dumps(payload, sort_keys=False, separators=(", ", ": ")))
    if BLOCK_RE.search(text):
        text = BLOCK_RE.sub(lambda m: block, text, count=1)
    else:
        anchor = '  <details class="legend" id="strategy-legend"'
        if anchor not in text:
            raise SystemExit("FAIL: page has no legend anchor to insert the counts block before")
        text = text.replace(anchor, "  " + block + "\n" + anchor, 1)
    return text, applied


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 on drift, write nothing")
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--hub", default=HUB)
    a = ap.parse_args(argv)

    hub = load(a.hub)
    d = derive(hub)
    if d["declared_drift"]:
        print("FAIL: %s is internally inconsistent - declared status_counts disagree with its rows for %s"
              % (os.path.basename(a.hub), ", ".join(d["declared_drift"])))
        print("      declared: %s" % d["declared"])
        print("      counted:  %s" % d["status_counts"])
        return 2
    payload = payload_for(hub, d)
    text = read(a.page)
    keys = sorted({key for _s, _e, key, _t in iter_cells(text)})
    if not keys:
        print("FAIL: %s has no data-count cells - the legend is not data-derived"
              % os.path.basename(a.page))
        return 1
    new_text, applied = stamp_text(text, d, payload)

    problems = [("hub status %s has no count cell on the page" % k)
                for k in sorted(d["status_counts"]) if k not in keys]
    stale = []
    for start, end, key, _tag_end in iter_cells(text):
        shown, want = text[start:end].strip(), applied.get(key)
        if want is None:
            continue
        if shown != str(want):
            stale.append("%s: page says %r, hub says %d" % (key, shown, want))
    old_block = {}
    mb = BLOCK_RE.search(text)
    if mb:
        try:
            old_block = json.loads(mb.group(1))
        except json.JSONDecodeError:
            old_block = {"_unparseable": True}
    if old_block != json.loads(json.dumps(payload)) and not stale:
        stale.append("counts block is not the current hub projection")

    if a.check:
        for p in problems + stale:
            print("DRIFT: " + p)
        if problems or stale:
            print("FAIL: %s does not project %s" % (os.path.basename(a.page), os.path.basename(a.hub)))
            return 1
        print("OK: %s counts project %s (%d rows; %s)"
              % (os.path.basename(a.page), os.path.basename(a.hub), d["rows"],
                 ", ".join("%s %d" % (k, v) for k, v in d["status_counts"].items())))
        return 0

    if problems:
        for p in problems:
            print("FAIL: " + p)
        print("       add the missing rows to the legend before stamping")
        return 1
    unknown = [k for k in keys if k not in d["status_counts"] and k not in d["tier_counts"]]
    if unknown:
        print("note: cells with no hub status (stamped 0): %s" % ", ".join(unknown))
    write(a.page, new_text)
    print("stamped %s from %s: %d rows; %s"
          % (os.path.basename(a.page), os.path.basename(a.hub), d["rows"],
             ", ".join("%s %d" % (k, v) for k, v in d["status_counts"].items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
