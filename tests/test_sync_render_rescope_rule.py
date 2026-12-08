#!/usr/bin/env python3
"""Acceptance: a re-scoped row may not keep publishing its withdrawn rule text.

The defect these cases cover actually shipped: 88ea80c re-scoped EQ-05 and
re-rendered both pages, then a later page re-mirror (4d335a1) restored upstream's
pre-re-scope bytes. The hub, the export and the preregistration kept the
re-scope, so `tools/eq05_sector_proxy_audit.py --check` was the only thing that
noticed, and it noticed on `main` where the fix had already been declared done.

These cases pin the renderer AND the refusal rules:

  * a shipped, in-sync pair of pages passes --check;
  * reverting the row's span, detail payload or search index is caught;
  * a row publishing some third rule text is REFUSED, not silently overwritten;
  * the builder's own 170-character visible-cell cut of the re-scoped rule is
    repairable drift (--check reports it, apply restores the full text); any
    other cut width is still refused;
  * apply is idempotent and touches no byte outside the rule spans;
  * the search index is recomputed the way the generator builds it, so the
    withdrawn wording cannot still be found through the page filter.

    python tests/test_sync_render_rescope_rule.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

results = []


def check(name, fn):
    try:
        fn()
    except AssertionError as exc:
        results.append((False, name, str(exc)))
    except Exception as exc:  # noqa: BLE001 - report, do not mask
        results.append((False, name, "%s: %s" % (type(exc).__name__, exc)))
    else:
        results.append((True, name, ""))


def tool():
    spec = importlib.util.spec_from_file_location(
        "sync_render_rescope_rule", os.path.join(ROOT, "tools", "sync_render_rescope_rule.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = tool()
SPECS = MOD.rescoped_rows(MOD.load(MOD.HUB))
EQ = SPECS["EQ-05"]


def eq05_row(text=None):
    text = text if text is not None else MOD.read(MOD.PAGES["docs/strategies.html"])
    for m in MOD.ROW_RE.finditer(text):
        if MOD.row_id(m.group(0)) == "EQ-05":
            return m.group(0)
    raise AssertionError("EQ-05 row not found")


def eq05_card(text=None):
    text = text if text is not None else MOD.read(MOD.PAGES["docs/drilldown_v4.html"])
    for m in MOD.CARD_RE.finditer(text):
        if m.group(1) == "EQ-05":
            return m.group(0)
    raise AssertionError("EQ-05 card not found")


def visible_span(row):
    m = re.search(r"<span class='rule'>([\s\S]*?)</span>", row)
    assert m, "row carries no visible rule cell"
    return m.group(1)


def revert_visible_cell(row):
    """Put the withdrawn text back into the cell, whatever it currently holds.

    The cell may legitimately hold the full re-scoped rule or the builder's
    170-character cut of it, so a fixture that hard-codes the full text silently
    does nothing on a sliced page and the case passes vacuously.
    """
    literal = visible_span(row)
    reverted = row.replace(MOD.RULE_SPAN % literal,
                           MOD.RULE_SPAN % MOD.esc(EQ["former_rule"]), 1)
    assert reverted != row, "fixture did not change the visible cell"
    return reverted


# ------------------------------------------------------------------- shipped state
def case_check_clean_on_shipped_pages():
    problems = MOD.page_problems(SPECS)
    assert not problems, "shipped pages drift: %s" % problems[:4]
    for rel, render in MOD.RENDERERS.items():
        text = MOD.read(MOD.PAGES[rel])
        new, changes = render(text, SPECS)
        assert not changes, "%s would be rewritten: %s" % (rel, changes)
        assert new == text, "%s is not a no-op when in sync" % rel


def case_row_publishes_the_re_scoped_rule_only():
    row = eq05_row()
    assert EQ["former_rule"] not in row, "row still carries the withdrawn rule text"
    assert MOD.esc(EQ["rule"]) in row, "row's visible cell does not carry the re-scoped rule"
    assert "&quot;rule&quot;: &quot;%s&quot;" % MOD.esc_json(EQ["rule"]) in row, \
        "detail payload does not carry the re-scoped rule"
    q = MOD.Q_RE.search(row).group(1)
    detail = json.loads(MOD.html.unescape(MOD.DETAIL_RE.search(row).group(1)))
    assert q == MOD.build_q(detail), "data-q is not the generator's own lowercased index"
    assert EQ["former_rule"].lower() not in q, "the page filter can still find the withdrawn rule"


def case_drilldown_card_publishes_the_re_scoped_rule():
    card = eq05_card()
    assert EQ["former_rule"] not in card, "card still carries the withdrawn rule text"
    assert MOD.RULE_META % MOD.esc(EQ["rule"]) in card, "card meta does not carry the re-scoped rule"


# ------------------------------------------------------------------- drift is caught
def case_check_catches_a_reverted_visible_cell():
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    doctored = page.replace(eq05_row(page), revert_visible_cell(eq05_row(page)), 1)
    problems = MOD.page_problems(SPECS, {"docs/strategies.html": _temp(doctored)})
    assert any("withdrawn rule text" in p for p in problems), problems[:4]


def case_check_catches_a_reverted_detail_payload():
    text = MOD.read(MOD.PAGES["docs/strategies.html"])
    doctored = text.replace("&quot;rule&quot;: &quot;%s&quot;" % MOD.esc_json(EQ["rule"]),
                            "&quot;rule&quot;: &quot;%s&quot;" % MOD.esc_json(EQ["former_rule"]), 1)
    assert doctored != text, "fixture did not change the payload"
    problems = MOD.page_problems(SPECS, {"docs/strategies.html": _temp(doctored)})
    assert any("withdrawn rule text" in p for p in problems), problems[:4]


def case_render_repairs_a_reverted_row_and_card():
    """The exact regression: a re-mirror restores upstream's pre-re-scope bytes."""
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    reverted_row = revert_visible_cell(eq05_row(page))
    reverted_row = reverted_row.replace("&quot;rule&quot;: &quot;%s&quot;" % MOD.esc_json(EQ["rule"]),
                                        "&quot;rule&quot;: &quot;%s&quot;" % MOD.esc_json(EQ["former_rule"]), 1)
    doctored = page.replace(eq05_row(page), reverted_row, 1)
    fixed, changes = MOD.render_strategies(doctored, SPECS)
    assert changes == ["EQ-05 rule text"], changes
    assert fixed == page, "repaired page is not byte-identical to the in-sync render"

    card_page = MOD.read(MOD.PAGES["docs/drilldown_v4.html"])
    reverted_card = eq05_card(card_page).replace(
        MOD.RULE_META % MOD.esc(EQ["rule"]), MOD.RULE_META % MOD.esc(EQ["former_rule"]), 1)
    card_doctored = card_page.replace(eq05_card(card_page), reverted_card, 1)
    card_fixed, changes = MOD.render_drilldown(card_doctored, SPECS)
    assert changes == ["EQ-05 card rule"], changes
    assert card_fixed == card_page, "repaired card is not byte-identical to the in-sync render"


def case_third_rule_text_is_refused_not_overwritten():
    """A row that diverged in some other way is reported; its bytes must not be rewritten."""
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    row = eq05_row(page)
    doctored_row = row.replace(MOD.RULE_SPAN % visible_span(row),
                               MOD.RULE_SPAN % "some third rule text", 1)
    assert doctored_row != row, "fixture did not change the cell"
    doctored = page.replace(row, doctored_row, 1)
    try:
        MOD.render_strategies(doctored, SPECS)
    except MOD.Refused:
        return
    raise AssertionError("a row publishing an unrelated rule text was rewritten instead of refused")


def case_apply_is_idempotent_and_surgical():
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    row = eq05_row(page)
    # revert only the visible cell; render() must restore the whole row, not just the cell
    doctored_row = revert_visible_cell(row)
    doctored = page.replace(row, doctored_row, 1)
    once, _ = MOD.render_strategies(doctored, SPECS)
    twice, changes = MOD.render_strategies(once, SPECS)
    assert twice == once, "second pass changed the page"
    assert not changes, "second pass reported changes"
    assert once.count(MOD.esc(EQ["rule"])) == page.count(MOD.esc(EQ["rule"])), (
        "repair did not restore exactly the in-sync occurrences")
    # nothing outside EQ-05 moved
    others_before = [m.group(0) for m in MOD.ROW_RE.finditer(page)
                     if "&quot;id&quot;: &quot;EQ-05&quot;" not in m.group(0)]
    others_after = [m.group(0) for m in MOD.ROW_RE.finditer(once)
                    if "&quot;id&quot;: &quot;EQ-05&quot;" not in m.group(0)]
    assert others_before == others_after, "a row other than EQ-05 was rewritten"


def case_page_problems_reports_a_missing_page():
    problems = MOD.page_problems(SPECS, {"docs/nowhere.html": os.path.join(ROOT, "docs", "nowhere.html")})
    assert any("missing" in p for p in problems), problems


def case_raw_apostrophe_hand_patch_is_repaired():
    """Main's hand re-apply (3875a08) wrote the rule with a raw apostrophe into the
    single-quoted attributes, which truncated EQ-05's data-detail and data-q for every
    parser. The renderer must normalise that to the builder's escaping, byte for byte."""
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    row = eq05_row(page)
    raw = EQ["rule"]
    escaped = MOD.esc(raw)
    assert escaped in row and raw not in row, "shipped row is not in the escaped form"
    broken = row.replace(escaped, raw)          # exactly what a hand edit produced
    assert broken != row
    doctored = page.replace(row, broken, 1)
    # the raw quote ends the attribute, so a strict parser can no longer read the payload
    assert not re.search(r"data-detail='([^']*)' data-q=", broken), \
        "fixture did not reproduce the truncated attribute"
    fixed, changes = MOD.render_strategies(doctored, SPECS)
    assert changes == ["EQ-05 rule text"], changes
    assert fixed == page, "raw-quote repair is not byte-identical to the escaped render"
    problems = MOD.page_problems(SPECS, {"docs/strategies.html": _temp(doctored)})
    assert any("unescaped quotes" in p for p in problems), problems[:4]

    card_page = MOD.read(MOD.PAGES["docs/drilldown_v4.html"])
    card = eq05_card(card_page)
    card_doctored = card_page.replace(card, card.replace(escaped, raw, 1), 1)
    card_fixed, changes = MOD.render_drilldown(card_doctored, SPECS)
    assert changes == ["EQ-05 card rule"], changes
    assert card_fixed == card_page, "card raw-quote repair is not byte-identical"


def case_shipped_row_parses_as_one_attribute_pair():
    """The point of the escaping: a strict reader must get the payload and the index back."""
    row = eq05_row()
    m = re.search(r"data-detail='([^']*)' data-q='([^']*)'", row)
    assert m, "data-detail/data-q are not a clean single-quoted attribute pair"
    detail = json.loads(MOD.html.unescape(m.group(1)))
    assert detail["rule"] == EQ["rule"], detail["rule"][:80]
    assert m.group(2) == MOD.build_q(detail), "data-q is not the generator's index"


def case_mirror_cut_is_reported_and_repaired_byte_for_byte():
    """a84cb76's regression: a fresh mirror cuts the cell at the builder's 170 chars.

    The cut is a prefix of the NEW rule, so no withdrawn claim survives and the payload
    still carries the full text -- but a reader sees half a sentence. The tool must
    report it as drift (fail closed) and APPLY must restore the hub's text byte for
    byte, instead of refusing the cut and leaving a hand edit as the only repair (which
    is what 9ceb8dd had to do).
    """
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    row = eq05_row(page)
    literal = visible_span(row)
    cut = MOD.visible_cell(EQ["rule"])
    assert cut != EQ["rule"] and EQ["rule"].startswith(cut), "fixture expects a real cut"
    cut_row = row.replace(MOD.RULE_SPAN % literal, MOD.RULE_SPAN % MOD.esc(cut), 1)
    assert cut_row != row, "fixture did not cut the cell"
    doctored = page.replace(row, cut_row, 1)

    _fixed, changes = MOD.render_strategies(doctored, SPECS)
    assert changes == ["EQ-05 rule text"], (
        "a cut visible cell was not reported as drift: %s" % changes)

    fixed, changes = MOD.render_strategies(doctored, SPECS)
    assert fixed == page, "the repair is not byte-identical to the in-sync render"
    again, changes = MOD.render_strategies(fixed, SPECS)
    assert again == fixed and not changes, "the repaired page is not a fixed point"


def case_a_cut_at_another_width_is_refused():
    """Accepting the builder's width must not become accepting any cut of the rule."""
    page = MOD.read(MOD.PAGES["docs/strategies.html"])
    row = eq05_row(page)
    literal = visible_span(row)
    for width in (MOD.VISIBLE_RULE_LIMIT - 1, MOD.VISIBLE_RULE_LIMIT - 40,
                  MOD.VISIBLE_RULE_LIMIT + 1):
        other = EQ["rule"][:width]
        assert other != MOD.visible_cell(EQ["rule"]), "fixture width %d is the builder's" % width
        doctored_row = row.replace(MOD.RULE_SPAN % literal, MOD.RULE_SPAN % MOD.esc(other), 1)
        assert doctored_row != row, "fixture did not change the cell"
        doctored = page.replace(row, doctored_row, 1)
        try:
            MOD.render_strategies(doctored, SPECS)
        except MOD.Refused:
            continue
        raise AssertionError(
            "a %d-character cut (not the builder's %d) was rewritten instead of refused"
            % (width, MOD.VISIBLE_RULE_LIMIT))


_TEMP_FILES = []


def _temp(text):
    fh = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8", newline="")
    fh.write(text)
    fh.close()
    _TEMP_FILES.append(fh.name)
    return fh.name


CASES = [v for k, v in sorted(globals().items()) if k.startswith("case_") and callable(v)]


def main():
    failures = []
    for case in CASES:
        check(case.__name__, case)
    for ok, name, err in results:
        print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok else ": " + err))
        if not ok:
            failures.append(name)
    print("%d/%d cases passed" % (len(CASES) - len(failures), len(CASES)))
    for path in _TEMP_FILES:
        try:
            os.unlink(path)
        except OSError:
            pass
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
