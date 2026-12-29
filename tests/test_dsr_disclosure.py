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
  * a cited V/SD that is a SUPERSEDED basis of the artifact the page names FAILS,
    even though its SD lands within the old 2% window of a published measurement
  * a disclosure that names no artifact FAILS
  * a 4-dp citation that is a correct rounding of the artifact PASSES
  * the dispersion pin docs/dsr_sensitivity.json records is validated semantically:
    generated_at may move, a changed sd or input sha may not
  * every phrasing a page actually published ("N/D rows pass DSR", "N of D rows reach
    DSR", "pass count is N/D", "N rows clear .95 at their class count") is detected
  * a basis printed in the same sentence as the count is not blanked with the claim
  * the ratchet allows recorded debt and FAILS a new bare count
  * the gate scripts refuse to emit a count without a basis (SystemExit 2)

    python tests/test_dsr_disclosure.py     # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import hashlib
import json
import os
import re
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
#: A disclosure must print the basis of the artifact it NAMES.  These are the canonical
#: (195-row) values in docs/dsr_sensitivity.json / docs/dsr_dispersion_measurement.json.
def _canonical_basis(v_decimals, sd_decimals):
    """A disclosure line built from the CURRENT canonical-ledger measurement.

    Hard-coding the values made this suite pass only until the next re-mint: the fixture
    copies the repo's real measurement, so the moment the coupling gate forced a re-mint
    (SD 0.1651132 -> 0.1652035) every acceptance case started failing for a stale literal
    rather than for the rule under test. Derive them.
    """
    with open(os.path.join(ROOT, "docs", "dsr_dispersion_measurement.json"), encoding="utf-8") as fh:
        m = json.load(fh)["measurements"]["canonical_ledger"]
    return ('<p class="sub">DSR basis &mdash; V = %.*f &middot; SD = %.*f &middot; '
            'N = 46/100/110/296/522/702/1009/48577 &middot; construction = cross-sectional '
            '(SR0 = SD &times; bracket(N); 195 canonical rows with &ge;30 dated trades) '
            '&mdash; record: <code>docs/dsr_sensitivity.json</code></p>'
            % (v_decimals, float(m["v"]), sd_decimals, float(m["sd"])))


GOOD_BASIS = _canonical_basis(7, 7)

#: A superseded re-measurement of the same record: 0.18% from the current artifact SD, so the
#: retired "any published measurement within 2%" rule waved it through even though its V was
#: never compared to the artifact. Derived from the current artifact (not a literal) so the
#: case stays inside the retired 2% window after an honest re-mint moves the dispersion.
with open(os.path.join(ROOT, "docs", "dsr_dispersion_measurement.json"), encoding="utf-8") as _fh:
    _CANON_NOW = json.load(_fh)["measurements"]["canonical_ledger"]
STALE_SD = float(_CANON_NOW["sd"]) * 1.0018
STALE_V = STALE_SD ** 2
STALE_BASIS = ('<p class="sub">DSR basis &mdash; V = %.7f &middot; SD = %.7f &middot; '
               'N = 46/100/110/296/522/702/1009/48577 &middot; construction = cross-sectional '
               '&mdash; record: <code>docs/dsr_sensitivity.json</code></p>'
               % (STALE_V, STALE_SD))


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
        for name in ("dsr_dispersion_measurement.json", "dsr_sensitivity.json"):
            src = os.path.join(ROOT, "docs", name)
            if os.path.exists(src):
                with open(src, encoding="utf-8") as fh:
                    art = json.load(fh)
                with open(os.path.join(docs, name), "w", encoding="utf-8", newline="\n") as fh:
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
    bad = BAD_CLAIM + re.sub(r"SD = [0-9.]+", "SD = 0.3000", GOOD_BASIS)
    repo = make_repo({"inconsistent.html": bad})
    rc, out = run(repo, "--strict")
    record("V and SD disagree (V != SD^2): exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("V/SD mismatch names the gap", "disagree" in out, out)


def case_n_mismatch_fails():
    bad = BAD_CLAIM + GOOD_BASIS.replace("N = 46/100/110/296/522/702/1009/48577", "N = 48577")
    repo = make_repo({"nmismatch.html": bad})
    rc, out = run(repo, "--strict")
    record("claim at N=296 disclosed as N=48577: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("N mismatch is named", "N=296" in out and "48577" in out, out)


def case_missing_construction_fails():
    bad = BAD_CLAIM + _canonical_basis(7, 7).replace(
        ' construction = cross-sectional '
        '(SR0 = SD &times; bracket(N); 195 canonical rows with &ge;30 dated trades)', '')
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
    # Derive the pooled-hurdle numbers: they move with the ledger (the coupling gate
    # forces a re-measurement on every repricing), and a hard-coded literal makes this
    # case fail for a stale fixture rather than for the rule under test.
    with open(os.path.join(ROOT, "docs", "dsr_dispersion_measurement.json"), encoding="utf-8") as fh:
        pooled = json.load(fh)["measurements"]["pooled_cluster_hurdle"]
    inline = ('<p>That variant leaves <b>1</b> rows clearing 0.95. DSR basis: V = %.7f; '
              'SD = %.6f; N = %d; construction = cross-sectional (sr0 = SD_cs * bracket(N), '
              'measured into <code>docs/dsr_dispersion_measurement.json</code> as '
              'pooled_cluster_hurdle).</p>'
              % (float(pooled["v"]), float(pooled["sd"]), int(pooled.get("rows") or 237)))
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


def case_superseded_basis_fails():
    """The defect this gate was tightened for: a stale V printed beside its own record.

    The stale SD (0.165411) is only 0.18% from the artifact's, so the retired rule --
    "any published measurement within 2%" -- passed it; the cited V was never compared.
    """
    repo = make_repo({"stale.html": "<p>Summary of the gate.</p>" + BAD_CLAIM + STALE_BASIS})
    rc, out = run(repo, "--strict")
    record("superseded V/SD of the named artifact: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    art = json.load(open(os.path.join(ROOT, "docs", "dsr_sensitivity.json"), encoding="utf-8"))
    sd_now = float(art["survivor_count_basis"]["sd"])
    v_now = "V = %.6g" % float(art["survivor_count_basis"]["v"])
    record("superseded basis names the record and its current V",
           "docs/dsr_sensitivity.json" in out and v_now in out, out)
    gap = abs(STALE_SD - sd_now) / sd_now
    record("regression guard: the stale SD is inside the retired 2% window", gap <= 0.02,
           "gap %.4f%% of the current SD" % (100 * gap))


def case_no_artifact_named_fails():
    bad = BAD_CLAIM + GOOD_BASIS.replace(
        " &mdash; record: <code>docs/dsr_sensitivity.json</code>", "")
    repo = make_repo({"noartifact.html": bad})
    rc, out = run(repo, "--strict")
    record("disclosure that names no artifact: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))
    record("no-artifact failure says what is missing", "names no artifact" in out, out)


def case_rounded_citation_passes():
    rounded = BAD_CLAIM + _canonical_basis(4, 4)
    repo = make_repo({"rounded.html": rounded})
    rc, out = run(repo, "--strict")
    record("4-dp citation that rounds to the artifact: exit 0", rc == 0, "rc=%d\n%s" % (rc, out))
    with open(os.path.join(ROOT, "docs", "dsr_dispersion_measurement.json"), encoding="utf-8") as _fh:
        _v_now = float(json.load(_fh)["measurements"]["canonical_ledger"]["v"])
    wrong_v = "V = %.4f" % (_v_now + 0.0002)
    too_coarse = BAD_CLAIM + rounded.split("</p>")[0].replace("V = %.4f" % _v_now, wrong_v) + "</p>"
    repo = make_repo({"misrounded.html": too_coarse})
    rc, out = run(repo, "--strict")
    record("4-dp citation that does NOT round to it: exit 1", rc == 1, "rc=%d\n%s" % (rc, out))


def case_pin_check():
    """The dispersion pin is semantic: generated_at may move, sd / input shas may not."""
    pin_tool = os.path.join(TOOLS, "check_dsr_pins.py")

    def run_pin(repo):
        p = subprocess.run([sys.executable, pin_tool, "--repo", repo], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    repo = make_repo({"plain.html": "<p>no claim here</p>"})
    rc, out = run_pin(repo)
    record("pin: in sync -> exit 0", rc == 0, out)
    mp = os.path.join(repo, "docs", "dsr_dispersion_measurement.json")
    with open(mp, encoding="utf-8") as fh:
        art = json.load(fh)
    art["generated_at"] = "2099-01-01T00:00:00Z"
    with open(mp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh)
    rc, out = run_pin(repo)
    record("pin: generated_at moved, content unchanged -> exit 0", rc == 0, out)
    record("pin: the advisory move is reported", "advisory" in out, out)
    art["measurements"]["canonical_ledger"]["sd"] = 0.17
    with open(mp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh)
    rc, out = run_pin(repo)
    record("pin: measurement sd changed -> exit 1", rc == 1, out)
    record("pin: the changed field is named", "sd" in out, out)

    repo = make_repo({"plain.html": "<p>no claim here</p>"})
    sp = os.path.join(repo, "docs", "dsr_sensitivity.json")
    with open(sp, encoding="utf-8") as fh:
        sens = json.load(fh)
    sens["inputs"]["dispersion_measurement_pin"]["sd"] = 0.17
    with open(sp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(sens, fh)
    rc, out = run_pin(repo)
    record("pin: the artifact's own pin edited -> exit 1", rc == 1, out)


def case_stale_build_hash_warns():
    """The page records sha256(hub:measurement:tool); moving an input must be visible."""
    repo = make_repo({"plain.html": "<p>no claim here</p>"})
    docs = os.path.join(repo, "docs")
    hub = os.path.join(docs, "strategies_hub.json")
    with open(hub, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"strategies": []}, fh)
    meas = os.path.join(docs, "dsr_dispersion_measurement.json")
    hub_sha, meas_sha, tool = rule.sha256_file(hub), rule.sha256_file(meas), "test/1"
    bh = hashlib.sha256(("%s:%s:%s" % (hub_sha, meas_sha, tool)).encode("utf-8")).hexdigest()
    with open(os.path.join(docs, "dsr_cluster_neff.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"tool_version": tool, "build_hash": bh,
                   "inputs": {"hub": {"sha256": hub_sha}, "measurement": {"sha256": meas_sha}}}, fh)
    rc, out = run(repo, "--strict")
    record("build hash: artifact matches its inputs -> no staleness warning",
           "stale: rebuild" not in out, out)
    with open(hub, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"strategies": [{"id": "X"}]}, fh)
    rc, out = run(repo, "--strict")
    record("build hash: a moved input prints 'stale: rebuild from commit'",
           rc == 0 and "stale: rebuild from commit" in out, "rc=%d\n%s" % (rc, out))


def main():
    for fn in (case_bad_page_fails, case_corrected_page_passes,
               case_comment_and_attribute_do_not_count, case_v_sd_inconsistent_fails,
               case_n_mismatch_fails, case_missing_construction_fails, case_unmatched_phrasings,
               case_superseded_basis_fails, case_no_artifact_named_fails,
               case_rounded_citation_passes, case_pin_check,
               case_ratchet, case_gate_scripts_refuse, case_measurement_artifact,
               case_stale_build_hash_warns):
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
