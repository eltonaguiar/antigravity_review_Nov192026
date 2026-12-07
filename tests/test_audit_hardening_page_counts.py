#!/usr/bin/env python3
"""Acceptance cases tying docs/audit_hardening.html to the canonical survivor table.

The page is a dated snapshot, but its survivor counts must equal the numbers the
frozen record states. These cases compare the page text to
docs/audit_hardening_survivor_counts.json (which is copied from gate_thresholds.json),
so a re-typed or locally recomputed count cannot come back.

    python tests/test_audit_hardening_page_counts.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PAGE = os.path.join(ROOT, "docs", "audit_hardening.html")
ART = os.path.join(ROOT, "docs", "audit_hardening_survivor_counts.json")
GT = os.path.join(ROOT, "docs", "gate_thresholds.json")

# The page renders "N<=100" as "N\u2264100". Both spellings carry the same meaning.
RANGE = "1 at N\u2264100, 0 from N=296 through 48,577"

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


def page():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def page_table():
    """Return {N:int -> survivors:int} from the T1 frozen table on the page."""
    txt = page()
    rows = re.findall(r"<tr><td>([\d,]+)</td><td class=\"(?:pos|neg)\">(\d+)</td>", txt)
    assert rows, "T1 frozen survivor table not found on the page"
    return {int(n.replace(",", "")): int(v) for n, v in rows}


def case_n296_is_zero():
    tbl = page_table()
    assert 296 in tbl, "page has no N=296 row"
    assert tbl[296] == 0, "page says %r survivors at N=296, frozen record says 0" % tbl[296]
    txt = page()
    for stale in ("24 pass", "24 Pass", "of 24", "24 DSR", "24 survivors"):
        assert stale not in txt, "stale claim still on page: %r" % stale


def case_table_matches_artifact():
    a, tbl = load(ART), page_table()
    frozen = a["trial_count_sensitivity"]["map"]
    for n_str, survivors in frozen.items():
        n = int(n_str)
        assert n in tbl, "page table is missing N=%d" % n
        assert tbl[n] == survivors, "N=%d: page %r != artifact %r" % (n, tbl[n], survivors)


def case_table_matches_frozen_record():
    gt, tbl = load(GT), page_table()
    for n_str, survivors in gt["dsr"]["trial_count_sensitivity"].items():
        assert tbl.get(int(n_str)) == survivors, (
            "N=%s: page %r != gate_thresholds %r" % (n_str, tbl.get(int(n_str)), survivors))


def case_kpis_match_artifact():
    txt, h = page(), load(ART)["headline"]
    expected = [
        ('<div class="v">%d</div><div class="l">Pass DSR\u22650.95 at N=296 (frozen)</div>',
         h["survivors_at_N_296"]),
        ('<div class="v">%d</div><div class="l">Pass DSR\u22650.95 at N=48,577 (frozen)</div>',
         h["survivors_at_N_48577"]),
        ('<div class="v">%d</div><div class="l">Full-gate survivors at N\u2264522 (frozen; 1 only at N\u2264100)</div>',
         h["survivors_at_N_lte_522"]),
    ]
    for tpl, value in expected:
        assert (tpl % value) in txt, "KPI cell missing or wrong for expected value %r" % value


def case_range_wording_preserved():
    txt = page()
    assert RANGE in txt, "range-test wording is not reproduced on the page"
    assert "RANGE test" in txt, "the words 'RANGE test' are missing"
    assert "101\u2013295" in txt or "101-295" in txt, "the unspecified 101..295 gap is not stated"


def case_banner_removed_only_with_record():
    """The final gate removed the banner; the record must say so and name its gates.

    This flips the earlier assertion: while the fixes were landing the banner had
    to stay. Now that tools/verify_audit_hardening.py --final-gate has run green,
    the banner must be gone and the removal must be recorded with the checks that
    gated it.
    """
    txt = page()
    assert 'id="audit_hardening-verification"' not in txt, "AH banner is still on the page"
    ver = load(os.path.join(ROOT, "docs", "audit_hardening_verification.json"))
    run = (ver.get("verification_runs") or [{}])[-1]
    assert run.get("verdict") == "PASS", "verification record is not a green run"
    banner = run.get("banner") or {}
    assert banner.get("state") == "REMOVED", "record does not record the removal"
    assert banner.get("removed_on"), "record has no removal date"
    assert len(banner.get("gated_by") or []) >= 10, "removal lists too few gating checks"
    assert not [c for c in run["checks"] if c["status"] != "PASS"], "record carries failing checks"


def case_frozen_citation_present():
    txt = page()
    for token in ("2026-12-07T04:58:48+00:00", "dsr.threshold", "dsr.trial_count_sensitivity",
                  "dsr.note", "audit_hardening_survivor_counts.json"):
        assert token in txt, "citation token missing: %r" % token


def case_no_stale_survivor_phrases():
    txt = page()
    stale = [
        "5 survivors",
        "five survivors",
        "13 at N=48,577",
        "13 Pass DSR",
        "16 of 24",
        "21 of 24",
        "Full-gate survivors (5)",
        "All clear 0.95 at N=296",
    ]
    for s in stale:
        assert s not in txt, "stale survivor claim still present: %r" % s


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("case_") and callable(fn):
            check(name[len("case_"):], fn)
    width = max(len(n) for _, n, _ in results)
    failed = 0
    for ok, name, msg in results:
        print("%-*s %s%s" % (width, name, "PASS" if ok else "FAIL",
                             "" if ok else "  <- " + msg))
        failed += 0 if ok else 1
    print("\n%d/%d cases passed" % (len(results) - failed, len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
