#!/usr/bin/env python3
"""Acceptance: no surface of the merged hub page may advertise a count the hub lacks.

The 2026-12-08 hub entry audit caught the page's hand-typed legend saying
CANDIDATE 74 / ACCUMULATING 70 while docs/strategies_hub.json - the file that
drives every row - held 18 CANDIDATE, 0 of the demoted status the page had no
definition for, and a third render (status_derived.html) saying 27. Each surface
was internally plausible; nothing compared them, so the page could advertise a
classification the hub did not contain.

These cases pin the reconciliation in both directions:

  * the shipped page, banner, derived tab and derivation JSON all agree with the
    hub (and the audit records PASS);
  * a legend cell typed back to 74 is caught, named, and fails;
  * dropping a hub status from the page's STATUS_META is a taxonomy failure,
    even though every printed count still adds up;
  * a banner whose status clause is a previous vintage fails;
  * a derived tab advertising 74 when the hub holds 18 fails.

    python tests/test_hub_entry_audit.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
PAGE = os.path.join(ROOT, "docs", "strategies_merged.html")
DERIVED_PAGE = os.path.join(ROOT, "docs", "status_derived.html")
DERIVED_JSON = os.path.join(ROOT, "docs", "status_derivation.json")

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
    path = os.path.join(ROOT, "tools", "hub_entry_audit.py")
    spec = importlib.util.spec_from_file_location("hub_entry_audit_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = tool()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def hub_status_counts():
    with open(HUB, encoding="utf-8") as fh:
        hub = json.load(fh)
    counts = {}
    for r in hub.get("strategies") or []:
        k = str(r.get("status") or "").upper()
        counts[k] = counts.get(k, 0) + 1
    return counts


def run_audit(page_text=None, derived_text=None):
    """Audit the shipped artifacts, optionally with a doctored page/derived render."""
    tmp = tempfile.mkdtemp(prefix="hub-audit-")
    try:
        page = PAGE
        if page_text is not None:
            page = os.path.join(tmp, "strategies_merged.html")
            with open(page, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(page_text)
        kwargs = {}
        if derived_text is not None:
            derived = os.path.join(tmp, "status_derived.html")
            with open(derived, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(derived_text)
            kwargs = {"--derived-page": derived}
        out = os.path.join(tmp, "hub_entry_audit.json")
        argv = ["--page", page, "--out", out] + [x for pair in kwargs.items() for x in pair]
        rc = MOD.main(argv + ["--check"])
        with open(out, encoding="utf-8") as fh:
            payload = json.load(fh)
        return rc, payload, tmp
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cell(page_text, key):
    return re.search(r'<td data-count="%s"[^>]*>([^<]*)</td>' % key, page_text).group(1)


def set_cell(page_text, key, value):
    return re.sub(r'(<td data-count="%s"[^>]*>)[^<]*(</td>)' % key,
                  lambda m: m.group(1) + str(value) + m.group(2), page_text, count=1)


def case_shipped_page_matches_the_hub():
    rc, payload, _ = run_audit()
    counts = hub_status_counts()
    assert rc == 0 and payload["verdict"] == "PASS", (rc, payload["failures"][:5])
    assert payload["banner_reconciliation"]["equal"] is True, payload["banner_reconciliation"]
    assert payload["taxonomy_disagreement"]["in_repo_not_on_page"] == [], payload["taxonomy_disagreement"]
    for key, want in counts.items():
        assert payload["banner_reconciliation"]["stamped_legend"].get(key) == want, (
            "%s: page %r != hub %r" % (key, payload["banner_reconciliation"]["stamped_legend"].get(key), want))
    assert payload["derived_tab"]["page_advertised_live"] == str(
        sum(counts.get(s, 0) for s in ("PROVEN", "FORWARD", "CANDIDATE"))), payload["derived_tab"]


def case_typed_count_is_caught():
    """The exact defect: the legend says 74 where the hub says something else."""
    text = read(PAGE)
    doctored = set_cell(text, "CANDIDATE", 74)
    assert cell(doctored, "CANDIDATE") == "74"
    rc, payload, _ = run_audit(page_text=doctored)
    assert rc == 1 and payload["verdict"] == "FAIL", (rc, payload["verdict"])
    assert any("CANDIDATE" in f and "74" in f for f in payload["failures"]), payload["failures"][:5]


def case_missing_status_definition_is_a_taxonomy_failure():
    """Every printed count can add up while the page cannot render a status the hub carries."""
    counts = hub_status_counts()
    victim = sorted(counts, key=lambda k: counts[k])[-1] if counts else None
    assert victim, "hub has no statuses"
    text = read(PAGE)
    doctored = re.sub(r"\['%s', '#[0-9a-f]{6}', '((?:[^'\\]|\\.)*)'\],?\n" % victim, "", text, count=1)
    assert doctored != text, "fixture did not remove %s from STATUS_META" % victim
    rc, payload, _ = run_audit(page_text=doctored)
    assert rc == 1, (rc, payload["failures"][:5])
    assert victim in payload["taxonomy_disagreement"]["in_repo_not_on_page"], payload["taxonomy_disagreement"]
    assert payload["taxonomy_disagreement"]["mismatch"] is True


def case_stale_banner_clause_is_caught():
    text = read(PAGE)
    doctored = re.sub(r"(status CANDIDATE )\d+", r"\g<1>74", text, count=1)
    assert doctored != text, "fixture did not restate the banner's CANDIDATE count"
    rc, payload, _ = run_audit(page_text=doctored)
    assert rc == 1, (rc, payload["failures"][:5])
    assert any("snapshot banner" in f and "CANDIDATE" in f for f in payload["failures"]), payload["failures"][:5]


def case_derived_tab_count_must_equal_hub_live_rows():
    live = sum(hub_status_counts().get(s, 0) for s in ("PROVEN", "FORWARD", "CANDIDATE"))
    text = read(DERIVED_PAGE)
    doctored = text.replace('<b>%d</b><span>advertised live</span>' % live,
                            '<b>74</b><span>advertised live</span>', 1)
    assert doctored != text, "fixture did not restate the derived tab's advertised count"
    rc, payload, _ = run_audit(derived_text=doctored)
    assert rc == 1, (rc, payload["failures"][:5])
    assert any("advertised live" in f or "advertises" in f for f in payload["failures"]), payload["failures"][:5]


def case_artifact_records_the_comparison():
    rc, payload, _ = run_audit()
    assert payload["schema"] == "hub-entry-audit/v1", payload["schema"]
    assert payload["crosscheck_repo"]["rows"] == len(
        (json.load(open(HUB, encoding="utf-8")).get("strategies") or [])), payload["crosscheck_repo"]
    assert payload["crosscheck_repo"]["status_counts"], "audit does not record the hub's counts"
    assert "row_eligibility" in payload and payload["row_eligibility"]["total_rows"] > 0


CASES = [
    ("shipped page, banner and derived tab agree with the hub", case_shipped_page_matches_the_hub),
    ("a typed legend count is caught and named", case_typed_count_is_caught),
    ("a status missing from STATUS_META is a taxonomy failure",
     case_missing_status_definition_is_a_taxonomy_failure),
    ("a banner clause from an older vintage is caught", case_stale_banner_clause_is_caught),
    ("the derived tab's advertised count must equal the hub's live rows",
     case_derived_tab_count_must_equal_hub_live_rows),
    ("the audit artifact records the comparison", case_artifact_records_the_comparison),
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
