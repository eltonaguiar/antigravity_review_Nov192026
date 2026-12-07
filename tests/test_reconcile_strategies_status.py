#!/usr/bin/env python3
"""Acceptance: the export and both renders may not unmask a hub-quarantined row.

On 2026-12-07 four rows were quarantined in the hub on price identity while
docs/strategies.json still carried ELIMINATED/ACCUMULATING/OBSERVE and the page
pill counted "QUARANTINED: 4" above four rows labelled with the old statuses.
The repo's render gate passed because QUARANTINED is not a gated claim, so the
contradiction shipped. These cases pin the repair and the two traps it hit:

  * the export carries all four quarantine fields, not just `status`;
  * the status cell keeps the row's evidence chips (HEADLINE OFF, SHARED LEDGER,
    ...) - replacing the whole cell silently deleted one of each and failed
    publish_gate's rendered-page accounting;
  * apply is idempotent, and --check reports a doctored page/export.

    python tests/test_reconcile_strategies_status.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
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
        "reconcile_strategies_status", os.path.join(ROOT, "tools", "reconcile_strategies_status.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = tool()


def quarantined():
    return MOD.quarantined_rows(MOD.load(MOD.HUB))


def sample_row(rid, status):
    """One strategies.html row carrying an evidence chip, as the generator emits it."""
    return ("<tr class='row' data-cls='CRYPTO' data-status='%s' "
            "data-detail='{&quot;id&quot;: &quot;%s&quot;, &quot;status&quot;: &quot;%s&quot;}'>"
            "<td>x</td><td class='st s-%s'>%s<br><span class='lag'>LAGS buy-and-hold BTC -9%%/yr</span>"
            "<br><span class='stale' title='why'>HEADLINE OFF</span>"
            "<br><span class='stale' title='why'>SHARED LEDGER</span></td></tr>"
            % (status, rid, status, status, status))


def case_check_clean_on_shipped_artifacts():
    hub, export = MOD.load(MOD.HUB), MOD.load(MOD.EXPORT)
    bad = MOD.export_problems(hub, export, quarantined()) + MOD.render_problems(export, quarantined())
    assert not bad, "shipped artifacts drift: %s" % bad[:6]


def case_export_needs_all_four_fields():
    hub, export = MOD.load(MOD.HUB), MOD.load(MOD.EXPORT)
    quars = quarantined()
    doctored = copy.deepcopy(export)
    rid = sorted(quars)[0]
    row = next(r for r in doctored["rows"] if r.get("id") == rid)
    row.pop("counts_as_evidence", None)
    row.pop("quarantine_reason", None)
    row.pop("quarantined_at", None)
    bad = MOD.export_problems(hub, doctored, quars)
    assert any("counts_as_evidence" in b and rid in b for b in bad), (
        "missing counts_as_evidence not reported: %s" % bad[:6])
    assert any("quarantine_reason" in b and rid in b for b in bad), (
        "missing quarantine_reason not reported: %s" % bad[:6])
    assert any("quarantined_at" in b and rid in b for b in bad), (
        "missing quarantined_at not reported: %s" % bad[:6])


def case_counts_block_must_match_rows_and_hub():
    hub, export = MOD.load(MOD.HUB), MOD.load(MOD.EXPORT)
    quars = quarantined()
    doctored = copy.deepcopy(export)
    doctored["counts"] = dict(doctored["counts"])
    doctored["counts"]["OBSERVE"] = doctored["counts"].get("OBSERVE", 0) + 1
    doctored["counts"]["QUARANTINED"] = 0
    bad = MOD.export_problems(hub, doctored, quars)
    assert any("counts block" in b for b in bad), "counts mismatch not reported: %s" % bad[:6]


def case_cell_keeps_evidence_chips():
    """The exact regression: replacing the status cell dropped HEADLINE OFF / SHARED LEDGER."""
    quars = quarantined()
    rid = sorted(quars)[0]
    text = sample_row(rid, "ELIMINATED")
    out, changes = MOD.sync_strategies_page(text, quars, {"QUARANTINED": 1})
    assert changes, "row was not stamped"
    assert "HEADLINE OFF" in out, "status cell dropped the HEADLINE OFF chip"
    assert "SHARED LEDGER" in out, "status cell dropped the SHARED LEDGER chip"
    assert "s-QUARANTINED" in out and "pre-quarantine: ELIMINATED" in out, (
        "cell is not a labelled quarantine: %s" % out[:300])
    # the panel payload must move too, or the click-through still says ELIMINATED
    assert "&quot;status&quot;: &quot;QUARANTINED&quot;" in out, "detail payload not stamped"


def case_apply_is_idempotent():
    quars = quarantined()
    rid = sorted(quars)[0]
    text = sample_row(rid, "OBSERVE")
    once, _ = MOD.sync_strategies_page(text, quars, {"QUARANTINED": 1})
    twice, changes = MOD.sync_strategies_page(once, quars, {"QUARANTINED": 1})
    assert twice == once, "second pass changed the row"
    assert not changes, "second pass reported changes"
    assert twice.count("price identity failed") == 1, "quarantine note stacked on re-run"


def case_check_reports_a_page_that_unmasks():
    hub, export = MOD.load(MOD.HUB), MOD.load(MOD.EXPORT)
    quars = quarantined()
    rid = sorted(quars)[0]
    shipped = MOD.read(MOD.PAGE_STRATEGIES)
    doctored = re.sub(r"(?<=data-status=')QUARANTINED(?=')", "ELIMINATED", shipped, count=1)
    assert doctored != shipped, "fixture did not change the page"
    tmp = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
    tmp.write(doctored)
    tmp.close()
    saved = MOD.PAGE_STRATEGIES
    try:
        MOD.PAGE_STRATEGIES = tmp.name
        bad = MOD.render_problems(export, quars)
    finally:
        MOD.PAGE_STRATEGIES = saved
        os.unlink(tmp.name)
    assert any("rendered as ELIMINATED" in b for b in bad), (
        "page unmasking a quarantined row not reported: %s" % bad[:6])


def case_drilldown_card_is_stamped_and_idempotent():
    quars = quarantined()
    rid = sorted(quars)[0]
    card = ("<div class='card' id='%s'><h3>t</h3><div>status <b>ELIMINATED</b></div>"
            "<div>n <b>10</b></div></div><div class='card' id='OTHER'>x</div></div>"
            % rid)
    once, changes = MOD.sync_drilldown(card, quars)
    assert "status <b>QUARANTINED</b>" in once, "card status not stamped"
    assert "quarantined:" in once, "card does not say why"
    assert once.count("quarantined:") == 1, "note duplicated or leaked into the next card"
    assert "<div class='card' id='OTHER'>x</div></div>" in once, "neighbouring card disturbed"
    twice, changes = MOD.sync_drilldown(once, quars)
    assert twice == once and not changes, "second pass changed the card"


CASES = [
    ("--check is clean on the shipped export and renders", case_check_clean_on_shipped_artifacts),
    ("export must carry the quarantine fields, not just status",
     case_export_needs_all_four_fields),
    ("counts block must match the rows and the hub ledger", case_counts_block_must_match_rows_and_hub),
    ("status cell keeps the row's evidence chips", case_cell_keeps_evidence_chips),
    ("apply is idempotent", case_apply_is_idempotent),
    ("--check reports a page that unmasks a quarantined row", case_check_reports_a_page_that_unmasks),
    ("drilldown card is stamped and idempotent", case_drilldown_card_is_stamped_and_idempotent),
]


def main():
    for name, fn in CASES:
        check(name, fn)
    failed = 0
    for ok, name, why in results:
        print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  - " + why) if why else ""))
        failed += 0 if ok else 1
    print("\n%d/%d passed" % (len(results) - failed, len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
