#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stamp every page in docs/** that still quotes pre-remint significance numbers.

Why this exists
---------------
The entry-date cluster remint (`tools/remint_hub_clusters.py`) fixes the hub of
record, the summary export and the live page. Three pages under `docs/` are
COPIES of other artifacts, not this repo's mint, so the fix cannot reach them:

* `docs/audit.html` - a frozen pick-audit snapshot built from the hub at
  `generated_at 2026-12-06T06:59:18Z`. Its embedded `declared`/`recomputed`
  blocks still print `T-ETF-01` with `t = -17.89` / `t_iid = -17.89` on n=2 and
  the one-cluster `n_clusters = 1` that the remint replaced. Its generator is
  upstream's `tools/hub_pick_audit.py`, which does not exist in this repo.
* `docs/code/docs/strategy_hub/strategies.html` - a verbatim copy of upstream's
  render tree. It follows upstream's next faithful regen, not this hub.
* `docs/archive/strategies.html` - a frozen render of an older hub (187 rows).

Acceptance for those surfaces is a choice: regenerate from a committed tool, or
carry an explicit staleness stamp. There is no in-repo generator for any of the
three (the audit's builder lives upstream and needs the 480 KB generator plus
its feeds; the copies are copies by definition), so this tool emits the stamp.
It is deliberately machine-checked, not a one-off hand edit:

    python tools/stamp_stale_copies.py --check   # exit 1 if any stale page is
                                                 # unstamped or any page still
                                                 # quotes -17.89 without a stamp
    python tools/stamp_stale_copies.py --apply   # replace/insert the stamp

The stamp is identified by id="staleness-stamp", so re-running is idempotent.
The `--check` scan is what keeps a NEW copy from shipping silently: any
docs/**/*.html that quotes the pre-remint t must be either the live page (which
must not quote it) or an explicitly stamped snapshot.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

#: The number the remint removed. T-ETF-01 published it as both `t_iid` and the
#: fixed split's `oos.t`; no page may print it without a staleness stamp.
RETIRED_T = "-17.89"

#: Pages that are copies of another artifact and predate the remint. `up` is the
#: relative path back to docs/ for the cross-links in the stamp.
STALE = (
    {
        "path": "docs/audit.html",
        "origin": ("a pick-audit snapshot built from the hub at "
                   "generated_at 2026-12-06T06:59:18Z"),
        "up": "",
    },
    {
        "path": "docs/code/docs/strategy_hub/strategies.html",
        "origin": "a verbatim copy of upstream's strategy-hub render tree",
        "up": "../../../../",
    },
    {
        "path": "docs/archive/strategies.html",
        "origin": "a frozen render of an older hub (187 rows, 2026-12-04)",
        "up": "../",
    },
)

STAMP_ID = "staleness-stamp"
STAMP_RE = re.compile(r'<div id="staleness-stamp".*?</div>', re.S)


def stamp_html(origin, up):
    return (
        '<div id="staleness-stamp" style="margin:12px 16px;padding:12px 16px;'
        'border:2px solid #a3251d;border-radius:8px;background:#fdf0ef;'
        'color:#14161a;font:13px/1.5 ui-sans-serif,system-ui,-apple-system,'
        'Segoe UI,Roboto,Arial,sans-serif;max-width:1100px">'
        '<b style="color:#a3251d">STALE SIGNIFICANCE SNAPSHOT &mdash; DO NOT '
        'QUOTE THESE NUMBERS AS CURRENT.</b> This page is %s and predates the '
        'entry-date cluster remint. It still prints <code>T-ETF-01</code> with a '
        'trade-level <code>t = &minus;17.89</code> on n=2 (the ratio of two marks '
        'that agree to four decimals) and rows whose clustered '
        '<code>t</code>/<code>n_clusters</code> were minted from a one-cluster '
        'bucket; the ledger does not support either. The corrected numbers are '
        'on <a href="%sstrategies.html">docs/strategies.html</a> and in '
        '<code>docs/strategies_hub.json</code>; the IS/OOS split now withholds '
        'its t below 30 trades, and <code>tools/remint_hub_clusters.py --check</code> '
        'enforces it. Full record: <a href="%sreview_2026-12-07/'
        'cluster_remint_record.md">cluster_remint_record.md</a>. This copy is '
        'refreshed only by the generator named in its origin, never by hand.'
        '</div>' % (origin, up, up)
    )


def pages():
    out = []
    for dirpath, _dirs, files in os.walk(DOCS):
        for f in files:
            if f.endswith(".html"):
                out.append(os.path.join(dirpath, f))
    return sorted(out)


def quoted_pages():
    """Every docs/**/*.html that still prints the retired t."""
    hits = []
    for p in pages():
        try:
            text = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        if RETIRED_T in text:
            hits.append(p)
    return hits


def apply(dry_run=False):
    changed = []
    for entry in STALE:
        p = os.path.join(ROOT, entry["path"])
        if not os.path.exists(p):
            print("MISSING %s" % entry["path"])
            return 1
        text = open(p, encoding="utf-8", errors="replace").read()
        new_stamp = stamp_html(entry["origin"], entry["up"])
        if STAMP_RE.search(text):
            out = STAMP_RE.sub(new_stamp, text, count=1)
        else:
            m = re.search(r"<body[^>]*>", text)
            if not m:
                print("NO BODY %s" % entry["path"])
                return 1
            out = text[:m.end()] + "\n" + new_stamp + text[m.end():]
        if out != text:
            changed.append(entry["path"])
            if not dry_run:
                with open(p, "w", encoding="utf-8", newline="") as fh:
                    fh.write(out)
        print("%s %s" % ("stamped" if out != text else "current", entry["path"]))
    return 0 if not dry_run or not changed else 1


def check():
    problems = []
    stale_paths = set()
    for entry in STALE:
        p = os.path.join(ROOT, entry["path"])
        stale_paths.add(os.path.normcase(p))
        if not os.path.exists(p):
            problems.append("missing stale page %s" % entry["path"])
            continue
        text = open(p, encoding="utf-8", errors="replace").read()
        stamps = STAMP_RE.findall(text)
        if len(stamps) != 1:
            problems.append("%s carries %d staleness stamps (want exactly 1)"
                            % (entry["path"], len(stamps)))
            continue
        want = stamp_html(entry["origin"], entry["up"])
        if stamps[0] != want:
            problems.append("%s: the staleness stamp is out of date" % entry["path"])
    for p in quoted_pages():
        if os.path.normcase(p) in stale_paths:
            continue
        problems.append("%s still quotes %s and carries no staleness stamp - "
                        "regenerate it from a committed tool or add it to STALE"
                        % (os.path.relpath(p, ROOT), RETIRED_T))
    for p in problems:
        print("FAIL", p)
    if problems:
        print("BLOCKED: a page publishes pre-remint significance numbers without "
              "a staleness stamp")
        return 1
    print("OK: every page that still quotes %s carries its staleness stamp, and "
          "the live page quotes it nowhere" % RETIRED_T)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write the stamp")
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if a stale page is unstamped or a page quotes the retired t unstamped")
    a = ap.parse_args(argv)
    if a.check:
        return check()
    if a.apply:
        rc = apply()
        return rc or check()
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
