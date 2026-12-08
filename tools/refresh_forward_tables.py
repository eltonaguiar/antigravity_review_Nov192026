#!/usr/bin/env python3
"""Re-render the forward-test tables on the published hub page from this repo's artifact.

docs/strategies.html is a copy of upstream's hub render, so its two forward-test
tables are a render of UPSTREAM's docs/strategy_hub/prereg_forward.json. That copy
kept publishing a superseded duplicate (KYT-05R) as a live 0/100 registration and
KYT-05 as 0/100 after this repo's registry had corrected the universe and closed
nine forward trades, because upstream's artifact had not moved. A copied table is
only as fresh as the checkout it came from, so this tool re-renders exactly those
two tables from THIS repo's docs/forward_progress.json, in upstream's own markup.

What it owns (nothing else on the page):
  * the "Pre-registered forward tests" block: heading, provenance sentence, table and
    the caveat list under it (one caveat -- the within-family Bonferroni hurdles -- is
    recomputed from the tests' own gate.t_min rather than copied, so the list cannot
    outlive a gate change; today it reproduces the artifact's wording exactly: z_fade's
    declared hurdle is 2.87, while its unfiltered tests are gated at 2.50);
  * the "Realized vs expected" table rows (the heading and its prose are left alone).

It does not touch rows, statuses, rules or any other table on the page, and it
refuses to write a row for a test whose id is in the registry's superseded_entries.

    python tools/refresh_forward_tables.py            # rewrite docs/strategies.html
    python tools/refresh_forward_tables.py --check    # exit 1 if the page is stale
    python tools/refresh_forward_tables.py --page PATH --write/--check
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
PAGE = os.path.join(DOCS, "strategies.html")
FP = os.path.join(DOCS, "forward_progress.json")
KPR = os.path.join(DOCS, "kyt_preregistrations.json")

BLOCK_START = "<h3 style='margin:18px 0 4px'>Pre-registered forward tests"
TABLE_A_HEAD = ("<table class='lbtab'><tr><th>test</th><th>start</th>"
                "<th>closed forward trades</th><th>open now</th><th>mean %</th><th>t</th>"
                "<th>PF</th><th>verdict</th></tr>")
TABLE_B_MARK = "<th>closed / gate</th>"


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def superseded_ids():
    try:
        doc = load(KPR)
    except (OSError, ValueError):
        return set()
    return {e.get("id") for e in (doc.get("superseded_entries") or []) if e.get("id")}


def _realized(t):
    return t.get("realized") or {}


def table_a_rows(tests):
    out = []
    for t in tests:
        g = t.get("gate") or {}
        r = _realized(t)
        opens = r.get("open_positions") or []
        opentxt = "; ".join(
            "%s %s" % (html.escape(str(o.get("symbol"))), html.escape(str(o.get("side"))))
            for o in opens) or "flat"
        verdict = str(t.get("verdict") or "?")
        tone = ("beat" if verdict.startswith("FORWARD_GATE_PASSED") else
                "lag" if verdict.startswith("FORWARD_FAILED") else "")
        p = t.get("params") or {}
        mean = r.get("mean_net_pct")
        if mean is None:
            mean = t.get("mean_net_pct")
        tstat = r.get("t")
        if tstat is None:
            tstat = t.get("t")
        pf = r.get("pf")
        if pf is None:
            pf = t.get("pf")
        n = r.get("n")
        if n is None:
            n = t.get("n") or 0
        out.append(
            "<tr><td>%s<br><span class='meta'>%s lb %s / th %s</span></td>"
            "<td>%s</td><td class='num'>%d / %s</td><td>%s</td>"
            "<td class='num'>%s</td>"
            "<td class='num'>%s<br><span class='meta'>need %.2f</span></td>"
            "<td class='num'>%s<br><span class='meta'>need %.2f</span></td>"
            "<td class='%s'>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               html.escape(str(t.get("forward_start"))), n, g.get("min_n"), opentxt,
               ("%+.3f%%" % mean) if mean is not None else "&mdash;",
               tstat if tstat is not None else "&mdash;",
               g.get("t_min") or 0.0,
               ("%.2f" % pf) if pf is not None else "&mdash;",
               g.get("pf_min") or 0.0, tone, html.escape(verdict)))
    return "".join(out)


def table_b_rows(tests):
    out = []
    for t in tests:
        pr = t.get("progress") or {}
        gs = t.get("gates") or {}
        r = _realized(t)
        p = t.get("params") or {}
        eta = pr.get("eta_date") or "no pace yet"
        if pr.get("pace_note"):
            eta = pr["pace_note"]
        out.append(
            "<tr><td>%s<br><span class='meta'>%s %s/%s</span></td>"
            "<td class='num'>%d / %d</td><td class='num'>%s</td>"
            "<td class='num'>%s</td><td>%s</td><td class='%s'>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               pr.get("n") or 0, pr.get("min_n") or 0,
               ("%+.3f%%" % r["mean_net_pct"]) if r.get("mean_net_pct") is not None else "&mdash;",
               ("%.2f" % r["pf"]) if r.get("pf") is not None else "&mdash;",
               html.escape(str(eta)),
               "beat" if gs.get("n") else "lag",
               html.escape(str(t.get("verdict") or "?"))))
    return "".join(out)


def caveats_html(fp, tests):
    """The artifact's caveats, with the family hurdles recomputed from the tests."""
    fam = {}
    for t in tests:
        f = t.get("family")
        tm = (t.get("gate") or {}).get("t_min")
        if f and tm is not None:
            fam[f] = max(fam.get(f, 0.0), float(tm))
    hurdles = ", ".join("%s %.2f" % (f, v) for f, v in sorted(fam.items()))
    out = []
    for c in fp.get("caveats") or []:
        if "Bonferroni-corrected within each family" in c:
            c = ("The t gate is Bonferroni-corrected within each family (%s), not across the "
                 "page: a FOREX z-fade test and a crypto breakout test are not competing "
                 "variants of one idea." % hurdles)
        out.append("<li>%s</li>" % html.escape(c))
    return "<ul class='meta'>%s</ul>" % "".join(out)


def block_a(fp, tests):
    gen = str(fp.get("generated_at") or "unknown")[:19]
    return (
        BLOCK_START + " &mdash; the clock started before the result</h3>"
        "<div class='meta'>The variation lab above is <b>in-sample</b> &mdash; its shortlist "
        "was picked on the same bars it was scored on, so those numbers are the best case, "
        f"not a forecast. These {len(tests)} rows are that shortlist filed "
        "<b>before</b> any forward bar existed, with the gate fixed in "
        "<code>docs/strategy_hub/kyt_preregistrations.json</code>. Only entries strictly "
        "after <code>forward_start</code> count, and the runner refuses a forward_start "
        f"earlier than its registration. Generated {html.escape(gen)} from this repo's "
        "<code>docs/forward_progress.json</code> (rows measured by "
        "<code>tools/hub_prereg_forward.py</code>), re-rendered into this page by "
        "<code>tools/refresh_forward_tables.py</code>.</div>"
        + TABLE_A_HEAD + table_a_rows(tests) + "</table>"
        + caveats_html(fp, tests)
    )


def refresh(page_html, fp, tests):
    """Return the page with both forward tables re-rendered. Raises if a block is missing."""
    start = page_html.find(BLOCK_START)
    if start < 0:
        raise SystemExit("forward block not found: %r" % BLOCK_START[:40])
    head_end = page_html.find("<table", start)
    if head_end < 0:
        raise SystemExit("forward table not found after the block heading")
    close = page_html.find("</table>", head_end)
    if close < 0:
        raise SystemExit("forward table is not closed")
    after = close + len("</table>")
    tail_ul = re.match(r"\s*<ul class=['\"]meta['\"]>.*?</ul>", page_html[after:], re.S)
    if tail_ul:
        after += tail_ul.end()          # the caveat list is part of the block this tool owns
    page_html = page_html[:start] + block_a(fp, tests) + page_html[after:]

    mark = page_html.find(TABLE_B_MARK)
    if mark < 0:
        raise SystemExit("progress table not found (marker %r)" % TABLE_B_MARK)
    tstart = page_html.rfind("<table", 0, mark)
    tend = page_html.find("</table>", mark)
    if tstart < 0 or tend < 0:
        raise SystemExit("progress table bounds not found")
    hdr_start = page_html.find("<tr>", tstart)
    hdr_end = page_html.find("</tr>", hdr_start) + len("</tr>")
    if hdr_start < 0 or hdr_end <= len("</tr>"):
        raise SystemExit("progress table header row not found")
    head = page_html[tstart:hdr_end]
    page_html = page_html[:tstart] + head + table_b_rows(tests) + "</table>" + page_html[tend + len("</table>"):]
    return page_html


def main(argv=None):
    ap = argparse.ArgumentParser(description="Re-render the hub page's forward-test tables.")
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--check", action="store_true", help="exit 1 if the page differs from a fresh render")
    a = ap.parse_args(argv)

    fp = load(FP)
    skip = superseded_ids()
    tests = [t for t in (fp.get("tests") or []) if t.get("id") not in skip]
    if not tests:
        raise SystemExit("docs/forward_progress.json carries no live forward tests")
    with open(a.page, encoding="utf-8") as fh:
        page = fh.read()
    fresh = refresh(page, fp, tests)
    leftover = [sid for sid in sorted(skip) if sid in fresh]

    if a.check:
        if fresh != page:
            print("STALE: %s does not match a fresh render from docs/forward_progress.json" % a.page,
                  file=sys.stderr)
            return 1
        print("OK: %s renders %d forward tests (%s)" % (
            os.path.basename(a.page), len(tests), ", ".join(t["id"] for t in tests)))
    else:
        with open(a.page, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(fresh)
        print("wrote %s: %d forward tests (%s)" % (
            a.page, len(tests), ", ".join(t["id"] for t in tests)))
    if leftover:
        print("WARNING: superseded id(s) still printed on the page: " + ", ".join(leftover),
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
