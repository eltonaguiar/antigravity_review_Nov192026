#!/usr/bin/env python3
"""Acceptance cases for the DSR survivor-count disclosure gate.

The rule: a page that quotes a DSR survivor count must print V, SD, N and the
construction beside it.  These cases exercise the real CLI on throwaway page
sets, so the gate is tested the way CI runs it:

  * a seeded page quoting a bare count FAILS
  * the same claim corrected with a basis line PASSES
  * a disclosure hidden in an HTML comment or a data-* attribute FAILS
  * V and SD that contradict each other (V != SD^2) FAIL
  * a claim "at N=296" disclosed as "N=48577" FAILS
  * every phrasing a page actually published ("N/D rows pass DSR", "N of D rows reach
    DSR", "pass count is N/D", "N rows clear .95 at their class count") is detected
  * a basis printed in the same sentence as the count is not blanked with the claim
  * the ratchet allows recorded debt and FAILS a new bare count
  * the gate scripts refuse to emit a count without a basis (SystemExit 2)

    python tests/test_dsr_disclosure.py     # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
CHECK = os.path.join(TOOLS, "check_dsr_disclosure.py")

sys.path.insert(0, TOOLS)
import dsr_disclosure as rule  # noqa: E402

RESULTS = []

BAD_CLAIM = "<p>The hub has <b>33 rows clear DSR &ge; 0.95 at N=296</b>.</p>"
GOOD_BASIS = ('<p class="sub">DSR basis &mdash; V = 0.0302 &middot; SD = 0.1737 &middot; '
              'N = 296 &middot; construction = cross-sectional '
              '(SR0 = SD &times; bracket(N); dispersion of per-trade Sharpe over 201 eligible rows)'
              '</p>')


def record(name, passed, detail=""):
    RESULTS.append((name, passed, detail))
    print("%-64s %s%s" % (name, "PASS" if passed else "FAIL",
                          "" if passed else "  <- " + detail))


def page(body):
    return "<!DOCTYPE html><html><head><title>t</title></head><body>" + body + "</body></html>"


def make_repo(pages, measurement=True):
    d = tempfile.mkdtemp(prefix="dsr_disclosure_")
    docs = os.path.join(d, "docs")
    os.makedirs(docs, exist_ok=True)
    for name, body in pages.items():
        with open(os.path.join(docs, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(page(body))
    if measurement:
        src = os.path.join(ROOT, "docs", "dsr_dispersion_measurement.json")
        if os.path.exists(src):
            with open(src, encoding="utf-8") as fh:
                art = json.load(fh)
            with open(os.path.join(docs, "dsr_dispersion_measurement.json"), "w",
                      encoding="utf-8", newline="\n") as fh:
                json.dump(art, fh)
    return d


def run(repo, *extra):
    p = subprocess.run([sys.executable, CHECK, "--repo", repo, "--no-warn-unmeasured"] + list(extra),
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def case_bad_page_fails():
    repo = make_repo({"bad.html": BAD_CLAIM})
    rc, out = run(repo, "--strict")
    record("seeded page with a bare count: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("seeded page: output names the count and the file",
           "bad.html" in out and "count=33" in out, out)
    # the basis line must carry all four fields: an "at N=296" inside the claim is not
    # a basis, because it does not travel with V, SD and the construction
    record("seeded page: output names all four missing fields",
           all(k in out for k in ("- v", "- sd", "- n", "- construction")), out)


def case_corrected_page_passes():
    repo = make_repo({"good.html": "<p>Summary of the gate.</p>" + BAD_CLAIM + GOOD_BASIS})
    rc, out = run(repo, "--strict")
    record("corrected page (count + basis beside it): exit 0", rc == 0, "rc=%d\n%s" % (rc, out))


def case_comment_and_attribute_do_not_count():
    comment = BAD_CLAIM + "<!-- V = 0.0302 SD = 0.1737 N = 296 construction = cross-sectional -->"
    repo = make_repo({"comment.html": comment})
    rc, out = run(repo, "--strict")
    record("disclosure in an HTML comment: still exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    attr = ('<p data-dsr-basis="v=0.0302;sd=0.1737;n=296;construction=cross-sectional">'
            + BAD_CLAIM + "</p>")
    repo = make_repo({"attr.html": attr})
    rc, out = run(repo, "--strict")
    record("disclosure in a data-* attribute: still exit 1", rc == 1, "rc=%d\n%s" % (rc, out))


def case_v_sd_inconsistent_fails():
    bad = BAD_CLAIM + GOOD_BASIS.replace("SD = 0.1737", "SD = 0.3000")
    repo = make_repo({"inconsistent.html": bad})
    rc, out = run(repo, "--strict")
    record("V and SD disagree (V != SD^2): exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("V/SD mismatch names the gap", "disagree" in out, out)


def case_n_mismatch_fails():
    bad = BAD_CLAIM + GOOD_BASIS.replace("N = 296", "N = 48577")
    repo = make_repo({"nmismatch.html": bad})
    rc, out = run(repo, "--strict")
    record("claim at N=296 disclosed as N=48577: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("N mismatch is named", "N=296" in out and "48577" in out, out)


def case_missing_construction_fails():
    bad = BAD_CLAIM + ('<p class="sub">DSR basis &mdash; V = 0.0302 &middot; SD = 0.1737 &middot; '
                       'N = 296</p>')
    repo = make_repo({"noconstruction.html": bad})
    rc, out = run(repo, "--strict")
    record("basis without construction: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))


def case_unmatched_phrasings():
    """Every phrasing a page actually published must be detected, not just "N rows pass DSR".

    These four forms all published survivor counts with no basis and were invisible
    to the gate before it was widened; each is seeded bare (must FAIL) and then with
    a basis beside it (must PASS), so the fix cannot regress into a needle search.
    """
    seed = [
        "3/164 rows pass DSR {ge} 0.95 at class N.",
        "3 of 164 rows reach DSR {ge} 0.95 at their class N.",
        "Under the deflated DSR the pass count is 8/164 at class N.",
        "8 rows clear 0.95 at their class count.",
    ]
    for i, claim in enumerate(seed, 1):
        claim = claim.replace("{ge}", "&ge;")
        repo = make_repo({"phrase%d.html" % i: "<p>" + claim + "</p>"})
        rc, out = run(repo, "--strict")
        record("phrasing %d is detected bare: exit 1" % i, rc == 1, "rc=%d\n%s" % (rc, out))
        repo = make_repo({"phrase%d.html" % i: "<p>" + claim + "</p>" + GOOD_BASIS})
        rc, out = run(repo, "--strict")
        record("phrasing %d with a basis beside it: exit 0" % i, rc == 0, "rc=%d\n%s" % (rc, out))
    # a disclosure that starts in the same sentence as the count must not be blanked
    # away with the claim ("... leaves 1 rows clearing 0.95. DSR basis: V = ...")
    inline = ('<p>That variant leaves <b>1</b> rows clearing 0.95. DSR basis: V = 0.0221017; '
              'SD = 0.148667; N = 237; construction = cross-sectional (sr0 = SD_cs * bracket(N)).</p>')
    repo = make_repo({"inline.html": inline})
    rc, out = run(repo, "--strict")
    record("count immediately followed by its basis: exit 0", rc == 0, "rc=%d\n%s" % (rc, out))


def case_ratchet():
    repo = make_repo({"debt.html": BAD_CLAIM})
    base = os.path.join(repo, "docs", "baseline.json")
    rc, out = run(repo, "--write-baseline", base)
    record("--write-baseline records the debt: exit 0", rc == 0 and os.path.exists(base), out)
    rc, out = run(repo, "--baseline", base)
    record("recorded debt inside the baseline: exit 0", rc == 0, "rc=%d\n%s" % (rc, out))
    with open(os.path.join(repo, "docs", "new_bad.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page(BAD_CLAIM.replace("33 rows", "12 rows")))
    rc, out = run(repo, "--baseline", base)
    record("a NEW page with a bare count breaks the ratchet: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("ratchet names the new page", "new_bad.html" in out, out)


def case_gate_scripts_refuse():
    for label, basis in (
        ("no basis at all", None),
        ("V missing", {"sd": 0.17, "n": [296], "construction": "cross-sectional",
                       "construction_text": "x"}),
        ("SD missing", {"v": 0.03, "n": [296], "construction": "cross-sectional",
                        "construction_text": "x"}),
        ("N missing", {"v": 0.03, "sd": 0.1737, "construction": "cross-sectional",
                       "construction_text": "x"}),
        ("construction outside the vocabulary",
         {"v": 0.03, "sd": 0.1737, "n": [296], "construction": "vibes",
          "construction_text": "x"}),
        ("V and SD contradict", {"v": 0.03, "sd": 0.5, "n": [296],
                                 "construction": "cross-sectional", "construction_text": "x"}),
    ):
        try:
            rule.require_basis(basis, context="test")
        except SystemExit as exc:
            record("gate refuses (%s): SystemExit(2)" % label, int(exc.code or 0) == 2,
                   "code=%r" % (exc.code,))
        else:
            record("gate refuses (%s): SystemExit(2)" % label, False, "no SystemExit raised")
    ok = {"v": 0.0302, "sd": 0.1737, "n": [296], "construction": "cross-sectional",
          "construction_text": "SR0 = SD * bracket(N)"}
    try:
        rule.require_basis(ok, context="test")
    except SystemExit:
        record("gate accepts a complete basis", False, "raised on a valid basis")
    else:
        record("gate accepts a complete basis", True)


def case_measurement_artifact():
    path = os.path.join(ROOT, "docs", "dsr_dispersion_measurement.json")
    if not os.path.exists(path):
        record("docs/dsr_dispersion_measurement.json exists", False, "missing")
        return
    art = json.load(open(path, encoding="utf-8"))
    ms = art.get("measurements") or {}
    record("measurement artifact carries both denominators",
           {"canonical_ledger", "tracked_flat_ledger"} <= set(ms), str(list(ms)))
    for name, m in ms.items():
        record("%s: V = SD^2 (within 1%%)" % name,
               abs(m["v"] - m["sd"] ** 2) / max(m["v"], 1e-12) < 0.01,
               "%r vs %r" % (m["v"], m["sd"] ** 2))
        record("%s: records inputs.sha256 and rows_eligible" % name,
               bool((m.get("inputs") or {}).get("sha256")) and int(m.get("rows_eligible") or 0) > 0,
               str(m.get("inputs")))


def main():
    for fn in (case_bad_page_fails, case_corrected_page_passes,
               case_comment_and_attribute_do_not_count, case_v_sd_inconsistent_fails,
               case_n_mismatch_fails, case_missing_construction_fails, case_unmatched_phrasings,
               case_ratchet, case_gate_scripts_refuse, case_measurement_artifact):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - report, do not mask
            record(fn.__name__, False, "%s: %s" % (type(exc).__name__, exc))
    bad = [r for r in RESULTS if not r[1]]
    print()
    print("%d checks, %d failed" % (len(RESULTS), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
