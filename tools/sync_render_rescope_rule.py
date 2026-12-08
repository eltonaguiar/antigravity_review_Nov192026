#!/usr/bin/env python3
"""Publish the re-scoped rule text on both static renders, from the hub.

The hub is the ledger of record. When a row is re-scoped (``re_scope.status`` +
``re_scope.former_rule`` on the hub row), the RULE TEXT a reader sees has to move
with it, or the site keeps advertising the claim that was withdrawn while the
JSON beside it says otherwise.

Measured 2026-12-07: EQ-05 was re-scoped by 88ea80c (the QQQ/SPY proxy is not
SPDR sector rotation and is withdrawn as a survivor), which also re-rendered the
row in both pages. A later page re-mirror (4d335a1) restored upstream's
pre-re-scope bytes, so ``tools/eq05_sector_proxy_audit.py --check`` failed on the
live site with the withdrawn wording on ``docs/strategies.html`` and
``docs/drilldown_v4.html`` while the hub, the export and the preregistration all
carried the re-scope. Nothing in the repo re-rendered the rule text, so the two
surfaces were free to drift apart again on the next mirror.

This tool closes that hole and nothing else. For every hub row that carries a
``re_scope`` annotation it re-renders, from the hub:

* ``docs/strategies.html`` -- the row's visible ``<span class='rule'>`` cell, the
  ``rule`` key inside the row's escaped ``data-detail`` payload, and the
  ``data-q`` search attribute (recomputed with the generator's own formula, so
  the withdrawn wording cannot still be found by the page filter);
* ``docs/drilldown_v4.html`` -- the card's ``rule: ...`` meta line.

Everything else is refused rather than rewritten, in the style of
``tools/remint_hub_clusters.py``:

* a row whose current rule text is neither the hub's re-scoped text, the quoted
  ``re_scope.former_rule``, nor the builder's own visible-cell cut of the
  re-scoped text is a third rule text -- the tool reports it and leaves the
  bytes alone;
* a row or card that cannot be found exactly once is an error, not a skip;
* every byte outside the touched spans is proven unchanged by re-applying the
  inverse replacements and requiring the original row back byte for byte.

The builder's cut is a REPAIRABLE form, not a third text. ``docs/strategies.html``
is rendered upstream (``tools/strategy_hub.py``: ``html.escape(s["rule"][:170])``),
so every visible rule cell there is at most 170 characters -- 40 of the 296
shipped rows carry exactly that cut. Measured 2026-12-08: a84cb76 re-mirrored the
page from the builder and cut EQ-05's re-scoped rule to 170 characters, ending
mid-word at "This row does not t". The withdrawn wording was gone and the payload
still carried the full rule, so the page published no competing claim -- but a
reader saw half a sentence, and this tool refused the cut, so the repair had to be
a hand edit (9ceb8dd) instead of a re-render. The cut is now the one divergence
this tool can prove it knows how to fix: ``--check`` still reports it as drift
(fail closed) and ``apply`` restores the full rule, proving the rest of the row is
untouched. A cut at any OTHER width is still refused.

    python tools/sync_render_rescope_rule.py --check   # exit 1 on any drift
    python tools/sync_render_rescope_rule.py           # apply, then re-check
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
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
PAGES = {
    "docs/strategies.html": os.path.join(DOCS, "strategies.html"),
    "docs/drilldown_v4.html": os.path.join(DOCS, "drilldown_v4.html"),
}

ROW_RE = re.compile(r"<tr class='row'[\s\S]*?</tr>")
CARD_RE = re.compile(r"<div class='card' id='([^']+)'>[\s\S]*?presentation only\.</div></div>")
DETAIL_RE = re.compile(r"data-detail='([^']*)'")
Q_RE = re.compile(r"data-q='([^']*)'")
PAYLOAD_RE = re.compile(r"data-detail='([\s\S]*?)' data-q='")
Q_TAIL_RE = re.compile(r"data-q='([\s\S]*?)'><td>")
RULE_SPAN = "<span class='rule'>%s</span>"
RULE_META = "<div class='meta'>rule: %s</div>"
DETAIL_RULE = "&quot;rule&quot;: &quot;%s&quot;"
Q_ATTR = "data-q='%s'"

#: docs/strategies.html's builder renders the visible rule cell as
#: ``html.escape(row["rule"][:170])`` (upstream tools/strategy_hub.py). 40 of the
#: 296 shipped rows carry exactly this cut. It is a rendering width, not a claim,
#: so a cell holding it is repairable rather than a third rule text -- but the
#: fixed point is the FULL rule, so ``apply`` restores it.
VISIBLE_RULE_LIMIT = 170


def visible_cell(rule):
    """The builder's visible-cell text for ``rule``: what a fresh mirror would show."""
    return str(rule or "")[:VISIBLE_RULE_LIMIT]

#: The generator's search-index field order (tools/strategy_hub.py): class, agent,
#: name, rule, id, data source, code path, falsifier -- lowercased and HTML-escaped
#: as one string. Verified to reproduce all 296 shipped rows byte for byte.
Q_FIELDS = ("class", "agent", "name", "rule", "id", "data_source", "code_path", "falsifier")


class Refused(RuntimeError):
    """The page no longer matches the shape this tool is allowed to rewrite."""


def esc(text):
    return html.escape(str(text or ""), quote=True)


def esc_json(text):
    """Escape a string for the escaped-JSON payload (data-detail)."""
    return esc(json.dumps(str(text or ""))[1:-1])


def load(path=HUB):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def rescoped_rows(hub):
    """id -> {rule, former_rule, name_alias} for every row carrying a re_scope."""
    out = {}
    for row in hub.get("strategies") or []:
        rs = row.get("re_scope") or {}
        former = str(rs.get("former_rule") or "")
        if not former:
            continue
        expected = str(row.get("rule") or "")
        if not expected:
            raise Refused("hub row %s has re_scope.former_rule but no rule" % row.get("id"))
        out[str(row.get("id"))] = {
            "rule": expected,
            "former_rule": former,
            "name_alias": str(row.get("name_alias") or ""),
        }
    return out


def build_q(detail):
    parts = [detail.get(k) for k in Q_FIELDS]
    return esc(" ".join("" if p is None else str(p) for p in parts).lower())


def _replace_once(text, old, new, what):
    n = text.count(old)
    if n != 1:
        raise Refused("%s: expected exactly 1 occurrence of the previous text, found %d" % (what, n))
    return text.replace(old, new, 1)


def _prove_round_trip(before, after, swaps, what):
    """Invert every replacement on ``after``; it must reproduce ``before`` exactly."""
    back = after
    for old, new in reversed(swaps):
        if new not in back:
            raise Refused("%s: replacement vanished before the round trip" % what)
        back = back.replace(new, old, 1)
    if back != before:
        raise Refused("%s: bytes outside the re-rendered spans changed" % what)


# ------------------------------------------------------------------ strategies.html
def _payload_and_q(row):
    """The escaped data-detail payload and the data-q value, even when a hand edit
    left a raw apostrophe inside them (which truncates the attribute for a parser but
    leaves the rest of the payload identifiable by its delimiters)."""
    pm = PAYLOAD_RE.search(row)
    if not pm:
        raise Refused("row carries no data-detail payload")
    qm = Q_TAIL_RE.search(row)
    if not qm:
        raise Refused("row carries no data-q search attribute")
    return pm.group(1), qm.group(1)


def rewrite_row(row, rid, spec):
    """Rewrite one row's rule span, detail payload and search index. Returns (row, changed).

    Each surface is judged on its UNESCAPED text, so a hand edit that wrote the rule
    with a raw apostrophe into a single-quoted attribute is recognised as the same
    claim and repaired to the builder's escaping, instead of being refused as an
    unknown rule. A surface holding anything other than the re-scoped text or the
    quoted former rule is refused and left alone.
    """
    payload, q_current = _payload_and_q(row)
    try:
        detail = json.loads(html.unescape(payload))
    except ValueError as exc:
        raise Refused("row %s: data-detail payload is not decodable (%s)" % (rid, exc))
    if str(detail.get("id")) != rid:
        raise Refused("row identified as %s carries detail id %r" % (rid, detail.get("id")))
    allowed = (spec["former_rule"], spec["rule"])
    # The builder's visible-cell cut of the re-scoped rule is REPAIRABLE (a cut of the
    # NEW text, so no withdrawn claim survives), never acceptable: --check reports it
    # and apply restores the full rule. Any other width stays a refused third text.
    allowed_span = allowed + (visible_cell(spec["rule"]),)

    sm = re.search(r"<span class='rule'>([\s\S]*?)</span>", row)
    if not sm:
        raise Refused("row %s carries no visible rule cell" % rid)
    span_literal = sm.group(1)
    span = html.unescape(span_literal)
    current = str(detail.get("rule") or "")

    if current not in allowed:
        raise Refused("row %s publishes a detail rule that is neither the re-scoped text nor the "
                      "quoted former_rule: %r" % (rid, current[:120]))
    if span not in allowed_span:
        raise Refused("row %s publishes a visible rule that is neither the re-scoped text, the "
                      "quoted former_rule, nor the builder's %d-character cut of the re-scoped "
                      "text: %r" % (rid, VISIBLE_RULE_LIMIT, span[:120]))

    swaps = []
    # The visible cell is held to the FULL re-scoped rule: a builder cut is restored,
    # never kept, so the fixed point is the hub's text and a re-mirror cannot leave a
    # half sentence in place.
    span_expected = RULE_SPAN % esc(spec["rule"])
    if (RULE_SPAN % span_literal) != span_expected:
        swaps.append((RULE_SPAN % span_literal, span_expected))
    dm = re.search(r"&quot;rule&quot;: &quot;([\s\S]*?)&quot;, &quot;", payload)
    if not dm:
        raise Refused("row %s: detail payload has no rule field" % rid)
    if dm.group(1) != esc_json(spec["rule"]):
        swaps.append((DETAIL_RULE % dm.group(1), DETAIL_RULE % esc_json(spec["rule"])))
    detail["rule"] = spec["rule"]
    q_expected = Q_ATTR % build_q(detail)
    if (Q_ATTR % q_current) != q_expected:
        swaps.append((Q_ATTR % q_current, q_expected))
    if not swaps:
        return row, False

    new = row
    for old, replacement in swaps:
        new = _replace_once(new, old, replacement, "row %s (%s)" % (rid, old[:44]))
    _prove_round_trip(row, new, swaps, "row %s" % rid)
    return new, True


def row_id(row):
    """The row's id, readable even when a hand edit left a raw quote in the payload."""
    for rx in (PAYLOAD_RE, DETAIL_RE):
        m = rx.search(row)
        if not m:
            continue
        try:
            rid = json.loads(html.unescape(m.group(1))).get("id")
        except ValueError:
            continue
        if rid:
            return str(rid)
    return None


def render_strategies(text, specs):
    """Return (new_text, changes) for docs/strategies.html."""
    out, last, changes = [], 0, []
    for m in ROW_RE.finditer(text):
        row = m.group(0)
        rid = row_id(row)
        if rid not in specs:
            continue
        new, changed = rewrite_row(row, rid, specs[rid])
        out.append(text[last:m.start()])
        out.append(new)
        last = m.end()
        if changed:
            changes.append("%s rule text" % rid)
    out.append(text[last:])
    return "".join(out), changes


# ---------------------------------------------------------------- drilldown_v4.html
def rewrite_card(card, rid, spec):
    """Rewrite the card's `rule:` meta line. Returns (card, changed)."""
    m = re.search(r"<div class='meta'>rule: ([\s\S]*?)</div>", card)
    if not m:
        raise Refused("card %s carries no rule meta line" % rid)
    literal = m.group(1)
    current = html.unescape(literal)
    if current not in (spec["former_rule"], spec["rule"]):
        raise Refused("card %s publishes a rule text that is neither the re-scoped text nor the "
                      "quoted former_rule: %r" % (rid, current[:120]))
    swaps = []
    expected = RULE_META % esc(spec["rule"])
    if (RULE_META % literal) != expected:
        swaps.append((RULE_META % literal, expected))
    if not swaps:
        return card, False
    new = _replace_once(card, swaps[0][0], swaps[0][1], "card %s rule meta" % rid)
    _prove_round_trip(card, new, swaps, "card %s" % rid)
    return new, True


def render_drilldown(text, specs):
    out, last, changes = [], 0, []
    for m in CARD_RE.finditer(text):
        rid = m.group(1)
        if rid not in specs:
            continue
        new, changed = rewrite_card(m.group(0), rid, specs[rid])
        out.append(text[last:m.start()])
        out.append(new)
        last = m.end()
        if changed:
            changes.append("%s card rule" % rid)
    out.append(text[last:])
    return "".join(out), changes


RENDERERS = {
    "docs/strategies.html": render_strategies,
    "docs/drilldown_v4.html": render_drilldown,
}


# ------------------------------------------------------------------------ checks
def page_problems(specs, pages=None):
    """Every published surface that does not carry the re-scoped rule text.

    Judged on the UNESCAPED text (a raw apostrophe and ``&#x27;`` are the same
    claim to a reader). A page that carries the claim only in unescaped form is a
    separate problem: inside a single-quoted attribute that raw apostrophe ends the
    attribute, which is how a hand re-apply silently truncated EQ-05's
    ``data-detail`` and ``data-q``.
    """
    problems = []
    pages = pages or PAGES
    for rel, path in pages.items():
        if not os.path.isfile(path):
            problems.append("%s is missing" % rel)
            continue
        text = read(path)
        plain = html.unescape(text)
        for rid, spec in sorted(specs.items()):
            if spec["rule"] not in plain:
                problems.append("%s does not publish the re-scoped rule of %s" % (rel, rid))
            if spec["former_rule"] in plain:
                problems.append("%s still publishes %s's withdrawn rule text" % (rel, rid))
            if spec["rule"] in plain and esc(spec["rule"]) not in text \
                    and esc_json(spec["rule"]) not in text:
                problems.append("%s publishes %s's rule with unescaped quotes - a raw apostrophe "
                                "ends the single-quoted attribute" % (rel, rid))
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 on drift, write nothing")
    ap.add_argument("--hub", default=HUB, help="hub of record (default: docs/strategies_hub.json)")
    a = ap.parse_args(argv)

    specs = rescoped_rows(load(a.hub))
    if not specs:
        print("no re-scoped rows in the hub - nothing to render")
        return 0
    print("re-scoped rows: %s" % ", ".join(sorted(specs)))

    problems, rendered = [], {}
    for rel, render in RENDERERS.items():
        path = PAGES[rel]
        try:
            text = read(path)
            new, changes = render(text, specs)
            rendered[rel] = (path, text, new, changes)
            for c in changes:
                problems.append("%s needs re-render: %s" % (rel, c))
        except Refused as exc:
            problems.append("%s: %s" % (rel, exc))
            rendered[rel] = (path, "", "", [])
    # the audit's own surface contract: no withdrawn text, re-scoped text present
    problems += page_problems(specs, {rel: r[0] for rel, r in rendered.items()})

    if a.check:
        if problems:
            print("DRIFT: %d problem(s)" % len(problems))
            for p in problems:
                print("  -", p)
            return 1
        print("RENDER: OK - every re-scoped row publishes the hub's rule text")
        return 0

    for rel, (path, text, new, changes) in rendered.items():
        if text and new != text:
            write(path, new)
            print("%s: re-rendered %s" % (rel, ", ".join(changes)))
        elif text:
            print("%s: current" % rel)
    left = page_problems(specs)
    if left:
        print("STILL DRIFTED after apply: %s" % left, file=sys.stderr)
        return 1
    print("RENDER: applied and verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
