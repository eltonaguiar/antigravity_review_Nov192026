#!/usr/bin/env python3
"""Acceptance cases for docs/audit_hardening_survivor_counts.json and its generator.

The point of these cases is that the canonical survivor table must be COPIED from
the frozen record, not recomputed: each case re-reads the frozen inputs and compares
them to the committed artifact, so a silently retuned threshold or a hand-typed
number cannot pass.

    python tests/test_survivor_counts.py     # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ART = os.path.join(ROOT, "docs", "audit_hardening_survivor_counts.json")
GT = os.path.join(ROOT, "docs", "gate_thresholds.json")
DS = os.path.join(ROOT, "docs", "dsr_sensitivity.json")

FROZEN_AT = "2026-12-07T04:58:48+00:00"
DSR_THRESHOLD = 0.95
RANGE_WORDING = ("Survivor count is a RANGE test: 1 at N<=100, 0 from N=296 through 48,577 "
                 "(docs/dsr_sensitivity.json).")

results = []


def check(name, fn):
    try:
        fn()
    except AssertionError as exc:
        results.append((False, name, str(exc)))
    except Exception as exc:  # noqa: BLE001 - report, don't mask
        results.append((False, name, "%s: %s" % (type(exc).__name__, exc)))
    else:
        results.append((True, name, ""))


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


PROTECTED_DSR_KEYS = ("dsr.threshold", "dsr.trial_count_sensitivity")


def case_frozen_record_identity():
    gt, art = load(GT), load(ART)
    assert gt["frozen_at"] == FROZEN_AT, "frozen_at moved: %r" % gt["frozen_at"]
    assert gt["dsr"]["threshold"] == DSR_THRESHOLD, "dsr.threshold moved: %r" % gt["dsr"]["threshold"]
    log = gt["freeze_log"]
    assert log, "freeze_log is empty"
    for e in log:
        assert set(("at", "why", "values_changed")) <= set(e), "freeze_log entry missing at/why/values_changed: %r" % e
    assert log[0]["values_changed"] is False, "the original freeze must record values_changed=false"
    # A reviewed re-freeze may correct prose/number keys; it may never move the hurdle or the
    # sensitivity table. The generator records that distinction, so assert both halves.
    changed = [e for e in log if e["values_changed"]]
    if changed:
        last = changed[-1]
        keys = last.get("values_changed_keys") or []
        assert keys, "a values_changed=true re-freeze must name the keys it changed"
        for protected in PROTECTED_DSR_KEYS:
            assert protected not in keys, "re-freeze changed a protected key: %s" % protected
        assert art["frozen_source"]["dsr_protected_values_identical_since_freeze"] is True, (
            "the dsr block claims a re-freeze yet a protected value no longer matches the freeze blob")
        assert art["frozen_source"]["refreeze"]["at"] == last["at"], "artifact does not carry the re-freeze record"


def case_note_quotes_current_registry_counts():
    """The frozen note must quote the registry the repo actually carries, not 522."""
    gt = load(GT)
    note = gt["dsr"]["note"]
    dedupe = load(os.path.join(ROOT, "docs", "evidence_dedupe__e7b2.json"))
    assert "522 distinct" not in note, "the note still claims 522 distinct hypotheses"
    assert str(dedupe["n_rows"]) in note, "the note does not quote the registry row count (%s)" % dedupe["n_rows"]
    assert str(dedupe["n_distinct_family_params"]) in note, (
        "the note does not quote the distinct payload count (%s)" % dedupe["n_distinct_family_params"])
    assert dedupe["n_rows"] == dedupe["n_distinct_family_params_round"], (
        "registry snapshot changed: row count %r != round-qualified distinct %r"
        % (dedupe["n_rows"], dedupe["n_distinct_family_params_round"]))
    assert "cross-sectional" in note and "row-variance" in note, "the note does not name both bases"
    assert RANGE_WORDING in note, "the verbatim range sentence was lost while relabelling its basis"


def case_trial_counts_to_publish_current():
    gt, art = load(GT), load(ART)
    pub = gt["dsr"]["trial_counts_to_publish"]
    assert 522 not in pub, "522 is still published as a trial count: %r" % pub
    assert pub == [110, 790, 48577], pub
    assert art["frozen_source"]["dsr_trial_counts_to_publish"] == pub, "artifact did not copy the new list"


def case_contract_names_gate_basis():
    """The contract's trial-count section must not call 522 the enumerated count."""
    txt = open(os.path.join(ROOT, "docs", "DSR_PBO_CONTRACT.md"), encoding="utf-8").read()
    assert "`522` is the enumerated count" not in txt, "contract still calls 522 the enumerated count"
    assert "`790` is the enumerated count" in txt, "contract does not quote the 790-row registry"
    assert "cross-sectional sensitivity surface" in txt, "contract does not label the table's basis"
    assert "docs/DSR_TRIAL_DENOMINATOR_DECISION.md" in txt, "contract does not point at the decision record"


def case_headline_matches_source_keys():
    gt, art = load(GT), load(ART)
    tcs = gt["dsr"]["trial_count_sensitivity"]
    h = art["headline"]
    for N in ("296", "522", "48577"):
        assert h["survivors_at_N_%s" % N] == tcs[N], "headline N=%s != frozen %r" % (N, tcs[N])
        assert h["survivors_at_N_%s" % N] == load(ART)["trial_count_sensitivity"]["map"][N]
    assert h["survivors_at_N_296"] == 0, "N=296 must be 0 per the frozen record"
    assert h["survivor_count_is_zero_at_or_above_N_296"] is True


def case_ordered_map_is_complete_and_traceable():
    gt, art = load(GT), load(ART)
    tcs = gt["dsr"]["trial_count_sensitivity"]
    ordered = art["trial_count_sensitivity"]["ordered"]
    assert [e["N"] for e in ordered] == sorted(int(k) for k in tcs), "N list differs from frozen keys"
    for e in ordered:
        key = str(e["N"])
        assert e["survivors"] == tcs[key], "N=%s copied %r but frozen key says %r" % (key, e["survivors"], tcs[key])
        assert e["source_key"] == 'dsr.trial_count_sensitivity."%s"' % key
    for required in (296, 522, 702, 1009, 48577):
        assert required in [e["N"] for e in ordered], "missing N=%d" % required


def case_range_wording_is_verbatim():
    gt, art = load(GT), load(ART)
    note = gt["dsr"]["note"]
    assert RANGE_WORDING in note, "frozen dsr.note no longer carries the range-test wording"
    assert art["range_test"]["wording_verbatim"] == RANGE_WORDING, "artifact wording is not verbatim"
    assert art["range_test"]["stated_by"] == "docs/gate_thresholds.json"
    assert art["range_test"]["source_key"] == "dsr.note"
    branches = {b["N_range"]: b["survivors"] for b in art["range_test"]["branches"]}
    assert branches == {"N<=100": 1, "N=296..48577": 0}, branches


def case_disagreement_is_stated_not_hidden():
    gt, ds, art = load(GT), load(DS), load(ART)
    tcs, surv = gt["dsr"]["trial_count_sensitivity"], ds["survivors"]
    found = {d["N"]: d for d in art["cross_check"]["disagreements"]}
    expected = {int(k) for k in tcs if str(k) in surv and tcs[k] != surv[str(k)]}
    assert set(found) == expected, "disagreements %r != actual %r" % (sorted(found), sorted(expected))
    assert 296 in found, "the material N=296 disagreement is not recorded"
    d296 = found[296]
    assert (d296["gate_thresholds"], d296["dsr_sensitivity"]) == (0, 1), d296
    assert d296["resolution"].strip(), "disagreement recorded without a stated resolution"
    # every agreement claimed must be a real agreement
    for a in art["cross_check"]["agreements"]:
        assert tcs[str(a["N"])] == surv[str(a["N"])] == a["survivors"]


def case_page_claim_and_zero_flag():
    art = load(ART)
    pc = art["page_claim_being_corrected"]
    assert pc["N_296"] == 24 and pc["N_48577"] == 13 and pc["N_lte_522"] == 5, pc
    assert pc["correct_value_at_N_296_is_ZERO"] is True
    assert pc["source_key"].startswith("confirmed[0]")


def case_generator_check_passes():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "derive_survivor_counts.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout + r.stderr).strip()


def case_generator_has_no_threshold_constant():
    """A retuned threshold smuggled into the generator would break the whole point."""
    src = open(os.path.join(ROOT, "tools", "derive_survivor_counts.py"), encoding="utf-8").read()
    code = "\n".join(line.split("#", 1)[0] for line in src.splitlines() if not line.strip().startswith("#"))
    code = code.split('"""')[0] + code.split('"""')[-1] if code.count('"""') % 2 == 0 else code
    for literal in ("0.95", "0.05"):
        assert literal not in code, "threshold literal %s appears in generator code" % literal


def main():
    for name, fn in [
        ("frozen_record_identity", case_frozen_record_identity),
        ("note_quotes_current_registry_counts", case_note_quotes_current_registry_counts),
        ("trial_counts_to_publish_current", case_trial_counts_to_publish_current),
        ("contract_names_gate_basis", case_contract_names_gate_basis),
        ("headline_matches_source_keys", case_headline_matches_source_keys),
        ("ordered_map_complete_and_traceable", case_ordered_map_is_complete_and_traceable),
        ("range_wording_verbatim", case_range_wording_is_verbatim),
        ("disagreement_stated_not_hidden", case_disagreement_is_stated_not_hidden),
        ("page_claim_and_zero_flag", case_page_claim_and_zero_flag),
        ("generator_check_passes", case_generator_check_passes),
        ("generator_has_no_threshold_constant", case_generator_has_no_threshold_constant),
    ]:
        check(name, fn)

    fails = [r for r in results if not r[0]]
    for ok, name, msg in results:
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, ("  -- " + msg) if msg else ""))
    print("\n%d/%d passed" % (len(results) - len(fails), len(results)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
