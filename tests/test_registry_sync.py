#!/usr/bin/env python3
"""Acceptance cases for tools/registry_sync.py.

The defect these pin is directional: the mirror was compared against a sha
recorded in an earlier run (or against a local checkout that could lag), so it
kept reporting "in sync" while the source of record moved ahead. The check now
re-reads both copies every run and measures content, not raw bytes.

Cases
  A line endings   -- the same registry with CRLF is not drift (raw hashes differ,
                      content hashes agree)
  B moved fields   -- a field added on the source is named, by test id
  C sync           -- the mirror is rewritten to the source's normalised bytes, and
                      a source that lost the KYT-05R provenance is refused
  D provenance     -- KYT-05R must carry re_registration_of/counts_as_new_trial/reason,
                      KYT-05 must carry measurement_void_reason (legacy) or an in-place
                      universe_correction (corrected), never neither
  E not cached     -- changing the mirror between two compares flips the verdict
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import registry_sync as R  # noqa: E402


HISTORY_TEXT = ("universe recorded as EURUSD..USDCHK (no =X suffix); yfinance returns HTTP 404 on all 6 "
                "symbols, so the test has never fetched a bar in 170 days.")
HISTORY_EVIDENCE = ("404 on every bare pair. The pre-correction void note is quoted here in full: "
                    + json.dumps(HISTORY_TEXT) + " (now carried, verbatim, as "
                    "measurement_void_reason_history).")
REREG_REASON = ("KYT-05's filed universe spelling never resolved on yfinance, so the "
                "executable copy is filed as a NEW trial.")


def _registry(**overrides):
    """A minimal registry carrying the two rows whose provenance is pinned."""
    doc = {
        "schema": "strategy-hub-prereg/v1",
        "registered_at": "2026-12-03T20:30:00Z",
        "tests": [
            {"id": "KYT-05", "family": "z_fade", "registered_at": "2026-06-19T12:00:00Z",
             "universe": ["EURUSD", "GBPUSD"],
             "measurement_void_reason": "no =X suffix; yfinance 404 on every symbol"},
            {"id": "KYT-05R", "family": "z_fade", "registered_at": "2026-12-07T14:07:45Z",
             "universe": ["EURUSD=X", "GBPUSD=X"], "re_registration_of": "KYT-05",
             "counts_as_new_trial": True, "re_registration_reason": REREG_REASON},
            {"id": "KYT-06", "family": "z_fade", "registered_at": "2026-12-07T14:53:51Z",
             "universe": ["BTC-USD"], "in_sample": {"t": 2.88}},
        ],
    }
    for path, value in overrides.items():
        node = doc
        keys = path.split(".")
        for k in keys[:-1]:
            node = node[int(k)] if isinstance(node, list) else node[k]
        if value is None:
            del node[keys[-1]]
        else:
            node[keys[-1]] = value
    return doc


def _write(path, obj, newline="\n"):
    with open(path, "w", encoding="utf-8", newline=newline) as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def _tmpdir():
    return tempfile.mkdtemp(prefix="registry-sync-test-")


def _source(path, kind="local_file"):
    return {"bytes": open(path, "rb").read(), "kind": kind, "location": path,
            "ref": None, "commit": None}


def test_crlf_checkout_is_not_drift():
    """A: identity is content; a Windows checkout must not read as a new registry."""
    d = _tmpdir()
    doc = _registry()
    lf = os.path.join(d, "mirror_lf.json")
    crlf = os.path.join(d, "mirror_crlf.json")
    _write(lf, doc, newline="\n")
    _write(crlf, doc, newline="\r\n")
    lf_raw, crlf_raw = open(lf, "rb").read(), open(crlf, "rb").read()
    assert lf_raw != crlf_raw and len(crlf_raw) > len(lf_raw)
    assert R.raw_sha(lf_raw) != R.raw_sha(crlf_raw)
    assert R.content_sha(lf_raw) == R.content_sha(crlf_raw)
    result = R.compare(crlf, _source(lf))
    assert result["in_sync"] is True, result["moved_fields"]
    assert result["mirror"]["sha256_raw"] != result["mirror"]["sha256"]


def test_moved_field_is_named_by_test_id():
    """B: the field that moved is reported, addressed by test id not list index."""
    d = _tmpdir()
    source_doc = _registry()
    mirror_doc = _registry(**{"tests.2.in_sample.t": None})
    mirror = os.path.join(d, "mirror.json")
    fte = os.path.join(d, "fte.json")
    _write(mirror, mirror_doc)
    _write(fte, source_doc)
    result = R.compare(mirror, _source(fte))
    assert result["in_sync"] is False
    moved = {(x["path"], x["test_id"]) for x in result["moved_fields"]}
    assert ("tests.KYT-06.in_sample.t", "KYT-06") in moved, moved
    entry = [x for x in result["moved_fields"] if x["path"] == "tests.KYT-06.in_sample.t"][0]
    assert entry["mirror"] is None and entry["fte"] == 2.88


def test_sync_writes_source_bytes_and_refuses_lost_provenance():
    """C: sync copies the source of record; a source missing KYT-05R is refused."""
    d = _tmpdir()
    mirror = os.path.join(d, "mirror.json")
    fte = os.path.join(d, "fte.json")
    _write(mirror, _registry(**{"tests.2.in_sample.t": None}))
    _write(fte, _registry())
    written = R.sync_mirror(mirror, _source(fte))
    assert written["sha256"] == R.content_sha(open(fte, "rb").read())
    assert R.compare(mirror, _source(fte))["in_sync"] is True

    broken = os.path.join(d, "broken.json")
    _write(broken, _registry(**{"tests.1.re_registration_reason": None}))
    try:
        R.sync_mirror(mirror, _source(broken))
    except R.SourceUnavailable as exc:
        assert "re_registration_reason" in str(exc), exc
    else:
        raise AssertionError("a source without the re-registration reason was synced")


def test_re_registration_provenance_is_pinned():
    """D: the two rows that make the re-registration honest are checked by field."""
    assert R.reregistration_invariants(_registry())["ok"] is True

    missing_flag = _registry(**{"tests.1.counts_as_new_trial": None})
    inv = R.reregistration_invariants(missing_flag)
    assert inv["ok"] is False
    assert any("counts_as_new_trial" in f for f in inv["failures"]), inv["failures"]

    missing_reason = _registry(**{"tests.1.re_registration_reason": None})
    assert any("re_registration_reason" in f
               for f in R.reregistration_invariants(missing_reason)["failures"])

    unspelled = _registry(**{"tests.1.universe": ["EURUSD", "GBPUSD"]})
    assert any("resolve on yfinance" in f
               for f in R.reregistration_invariants(unspelled)["failures"])

    void_gone = _registry(**{"tests.0.measurement_void_reason": None})
    assert any("measurement_void_reason" in f
               for f in R.reregistration_invariants(void_gone)["failures"])


def _corrected_registry(**overrides):
    """The corrected-in-place shape: KYT-05 fixed, KYT-05R retired with its provenance."""
    doc = {
        "schema": "strategy-hub-prereg/v1",
        "registered_at": "2026-12-03T20:30:00Z",
        "tests": [
            {"id": "KYT-05", "family": "z_fade", "registered_at": "2026-06-19T12:00:00Z",
             "universe": ["EURUSD=X", "GBPUSD=X"],
             "universe_correction": {
                 "from": ["EURUSD", "GBPUSD"], "to": ["EURUSD=X", "GBPUSD=X"],
                 "kind": "symbol-spelling correction (not a rule change)",
                 "unchanged": ["params", "rule", "gate", "cost_bps_rt", "forward_start"],
                 "evidence": HISTORY_EVIDENCE},
             "measurement_void_reason_history": {
                 "text": HISTORY_TEXT, "retired_utc": "2026-12-08T05:05:00Z",
                 "retired_by": "universe_correction", "suite_runnable": False}},
            {"id": "KYT-06", "family": "z_fade", "registered_at": "2026-12-07T14:53:51Z",
             "universe": ["BTC-USD"], "in_sample": {"t": 2.88}},
        ],
        "superseded_entries": [
            {"id": "KYT-05R", "family": "z_fade", "registered_at": "2026-12-07T14:07:45Z",
             "universe": ["EURUSD=X", "GBPUSD=X"], "re_registration_of": "KYT-05",
             "counts_as_new_trial": True, "counts_in_bonferroni_denominator": True,
             "re_registration_reason": REREG_REASON},
        ],
        "multiple_testing": {
            "retired_trials_counted": {"KYT-05R": "z_fade"},
            "family_trials": {"z_fade": 3},
        },
    }
    for path, value in overrides.items():
        node = doc
        keys = path.split(".")
        for k in keys[:-1]:
            node = node[int(k)] if isinstance(node, list) else node[k]
        if value is None:
            del node[keys[-1]]
        else:
            node[keys[-1]] = value
    return doc


def test_corrected_in_place_keeps_the_provenance():
    """G: fixing KYT-05 in place is honest only while KYT-05R keeps its provenance."""
    inv = R.reregistration_invariants(_corrected_registry())
    assert inv["ok"] is True, inv["failures"]
    assert inv["shape"] == "corrected_in_place"
    assert inv["pins"]["KYT-05R"]["location"] == "superseded_entries"
    assert inv["pins"]["KYT-05"]["universe_correction_sha256"]

    # A corrected row that does not say what changed is a silent rewrite.
    no_correction = _corrected_registry(**{"tests.0.universe_correction": None})
    inv = R.reregistration_invariants(no_correction)
    assert inv["ok"] is False
    assert any("universe_correction" in f for f in inv["failures"]), inv["failures"]

    # The correction must describe the universe that is now filed.
    mismatched = _corrected_registry(**{"tests.0.universe": ["EURUSD=X", "USDJPY=X"]})
    inv = R.reregistration_invariants(mismatched)
    assert inv["ok"] is False
    assert any("does not match" in f for f in inv["failures"]), inv["failures"]

    # Both shapes at once (live + superseded) is a double count, not a belt and braces.
    both = _corrected_registry()
    both["tests"].append(both["superseded_entries"][0])
    inv = R.reregistration_invariants(both)
    assert inv["ok"] is False
    assert any("both a live test and a superseded entry" in f for f in inv["failures"]), inv["failures"]

    # A corrected row that still claims the void is stale in the other direction.
    still_void = _corrected_registry(**{"tests.0.measurement_void_reason": "never resolved"})
    inv = R.reregistration_invariants(still_void)
    assert inv["ok"] is False
    assert any("still carries measurement_void_reason" in f for f in inv["failures"]), inv["failures"]

    # The correction's evidence cites the PRE-correction void note. Citing a field the correction
    # deleted is a dangling pointer, so the note must be carried as history AND named in evidence.
    no_history = _corrected_registry(**{"tests.0.measurement_void_reason_history": None})
    inv = R.reregistration_invariants(no_history)
    assert inv["ok"] is False
    assert any("measurement_void_reason_history is missing" in f for f in inv["failures"]), inv["failures"]

    dangling = _corrected_registry(**{
        "tests.0.universe_correction.evidence": "the 404s were recorded in this row's "
                                                "measurement_void_reason before this correction"})
    inv = R.reregistration_invariants(dangling)
    assert inv["ok"] is False
    assert any("does not name measurement_void_reason_history" in f for f in inv["failures"]), inv["failures"]

    unquoted = _corrected_registry(**{
        "tests.0.universe_correction.evidence": "404 on every bare pair; see measurement_void_reason_history"})
    inv = R.reregistration_invariants(unquoted)
    assert inv["ok"] is False
    assert any("does not quote the retired void note" in f for f in inv["failures"]), inv["failures"]

    # A retired trial was still a filed hypothesis: it stays in its family's Bonferroni
    # denominator. Retiring KYT-05R took z_fade 5 -> 4 trials, bonferroni_t 2.58 -> 2.50.
    no_declaration = _corrected_registry(**{"multiple_testing": None})
    inv = R.reregistration_invariants(no_declaration)
    assert inv["ok"] is False
    assert any("retired_trials_counted is missing" in f for f in inv["failures"]), inv["failures"]

    dropped = _corrected_registry(**{"multiple_testing.family_trials.z_fade": 2})
    inv = R.reregistration_invariants(dropped)
    assert inv["ok"] is False
    assert any("family_trials.z_fade is 2, expected 3" in f for f in inv["failures"]), inv["failures"]

    empty_retired = _corrected_registry(**{"multiple_testing.retired_trials_counted": {}})
    inv = R.reregistration_invariants(empty_retired)
    assert inv["ok"] is False
    assert any("retired_trials_counted is missing" in f for f in inv["failures"]), inv["failures"]

    # A retired id that is also a live test double-counts the same rule.
    double = _corrected_registry(**{"multiple_testing.retired_trials_counted": {"KYT-06": "z_fade"}})
    inv = R.reregistration_invariants(double)
    assert inv["ok"] is False
    assert any("live test and cannot also be a retired trial" in f for f in inv["failures"]), inv["failures"]


def test_published_mirror_satisfies_the_new_pins():
    """The committed mirror must itself carry the restored provenance and denominator."""
    path = os.path.join(ROOT, "docs", "kyt_preregistrations.json")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    inv = R.reregistration_invariants(doc)
    assert inv["ok"] is True, inv["failures"]
    assert inv["pins"]["KYT-05"]["measurement_void_reason_history_sha256"], inv["pins"]["KYT-05"]
    assert inv["multiple_testing"]["retired_trials_counted"] == {"KYT-05R": "z_fade"}
    assert inv["multiple_testing"]["family_trials"]["z_fade"] == inv["multiple_testing"][
        "active_tests_per_family"]["z_fade"] + 1


def test_check_measures_the_files_it_is_given():
    """E: no cached sha - the second run sees the mirror that exists now."""
    d = _tmpdir()
    mirror = os.path.join(d, "mirror.json")
    fte = os.path.join(d, "fte.json")
    _write(mirror, _registry())
    _write(fte, _registry())
    assert R.compare(mirror, _source(fte))["in_sync"] is True
    _write(mirror, _registry(**{"tests.2.in_sample.t": None}))
    result = R.compare(mirror, _source(fte))
    assert result["in_sync"] is False
    assert result["moved_fields"], "drift was not detected on the second read"


def test_cli_check_gates_and_sync_repairs():
    """F: the CI entry point exits 1 on drift, 0 after the sync, and names the field."""
    d = _tmpdir()
    mirror = os.path.join(d, "mirror.json")
    fte = os.path.join(d, "fte.json")
    _write(mirror, _registry(**{"tests.2.in_sample.t": None}))
    _write(fte, _registry())

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = R.main(["--check", "--registry", mirror, "--fte-registry", fte])
    text = out.getvalue()
    assert rc == 1, (rc, text)
    assert "tests.KYT-06.in_sample.t" in text
    assert "DRIFT" in text

    with contextlib.redirect_stdout(io.StringIO()):
        rc = R.main(["--sync", "--registry", mirror, "--fte-registry", fte])
    assert rc == 0
    with contextlib.redirect_stdout(io.StringIO()):
        rc = R.main(["--check", "--registry", mirror, "--fte-registry", fte])
    assert rc == 0


def test_sync_refuses_a_provenance_broken_source_even_when_the_mirror_matches():
    """C2: nothing to write is not acceptance - a source that lost KYT-05R is refused.

    `sync_mirror` already refuses such a source, but it is only called when the
    mirror differs. A mirror that already equals a broken source used to be
    reported as "nothing to do" and exit 0, which is the repairer certifying a
    record the gate calls broken. The refusal is now unconditional for --sync.
    """
    d = _tmpdir()
    broken = _registry(**{"tests.1.re_registration_reason": None})
    mirror = os.path.join(d, "mirror.json")
    fte = os.path.join(d, "fte.json")
    _write(mirror, broken)
    _write(fte, broken)
    before = open(mirror, "rb").read()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = R.main(["--sync", "--registry", mirror, "--fte-registry", fte])
    text = out.getvalue()
    assert rc == 2, (rc, text)
    assert "SOURCE REJECTED" in text, text
    assert open(mirror, "rb").read() == before, "the mirror was rewritten from a rejected source"


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
            print("PASS %s" % name)
        except Exception as exc:  # noqa: BLE001 - this is the case runner
            failed += 1
            print("FAIL %s: %s" % (name, exc))
    print("%d/%d registry-sync cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------------------
# F: the arithmetic and the prose must give one answer about a retired filing
#
# The registry keeps KYT-05R in the z_fade Bonferroni denominator (5 filed trials,
# bar 2.58) after correcting KYT-05's ticker spelling in place. Two sentences in
# the same document called it "not counted", which is the bar a reader would quote.
# These pin the structured flag, the arithmetic and the prose together.
# ---------------------------------------------------------------------------
def _corrected_with_retired(**overrides):
    doc = {
        "schema": "strategy-hub-prereg/v1",
        "tests": [
            {"id": "KYT-05", "family": "z_fade", "registered_at": "2026-06-19T12:00:00Z",
             "universe": ["EURUSD=X", "GBPUSD=X"],
             "universe_correction": {
                 "corrected_utc": "2026-12-08T05:05:00Z", "field": "universe",
                 "from": ["EURUSD", "GBPUSD"], "to": ["EURUSD=X", "GBPUSD=X"],
                 "kind": "symbol-spelling correction (not a rule change)",
                 "evidence": HISTORY_EVIDENCE, "unchanged": ["params", "rule"],
                 "why_in_place": ("the six characters are the instrument identifier, not the "
                                  "hypothesis; KYT-05R is superseded and no longer measured but "
                                  "stays in the z_fade denominator")},
             "measurement_void_reason_history": {"text": HISTORY_TEXT,
                                                 "retired_by": "universe_correction"}},
            {"id": "KYT-06", "family": "z_fade", "universe": ["BTC-USD"]},
        ],
        "superseded_entries": [
            {"id": "KYT-05R", "family": "z_fade", "counts_as_new_trial": True,
             "universe": ["EURUSD=X", "GBPUSD=X"],
             "re_registration_of": "KYT-05", "re_registration_reason": REREG_REASON,
             "counts_in_bonferroni_denominator": True,
             "superseded_reason": "duplicate of KYT-05; preserved for the record"},
        ],
        "multiple_testing": {"retired_trials_counted": {"KYT-05R": "z_fade"},
                             "family_trials": {"z_fade": 3},
                             "active_tests_per_family": {"z_fade": 2}},
    }
    for path, value in overrides.items():
        node = doc
        keys = path.split(".")
        for k in keys[:-1]:
            node = node[int(k)] if isinstance(node, list) else node[k]
        if value is None:
            del node[keys[-1]]
        else:
            node[keys[-1]] = value
    return doc


def test_corrected_shape_with_a_counted_retired_trial_passes():
    """F1: the honest shape - corrected in place, retired filing still in the bar."""
    inv = R.reregistration_invariants(_corrected_with_retired())
    assert inv["ok"] is True, inv["failures"]
    assert inv["shape"] == "corrected_in_place"
    assert inv["multiple_testing"]["family_trials"] == {"z_fade": 3}


def test_retired_entry_must_declare_the_denominator_flag():
    """F2: the structured claim cannot be dropped while the arithmetic counts it."""
    doc = _corrected_with_retired(**{"superseded_entries.0.counts_in_bonferroni_denominator": None})
    inv = R.reregistration_invariants(doc)
    assert inv["ok"] is False
    assert any("counts_in_bonferroni_denominator" in f for f in inv["failures"]), inv["failures"]


def test_family_trials_must_include_the_retired_filing():
    """F3: dropping the retired filing from family_trials is the bar-lowering bug."""
    doc = _corrected_with_retired(**{"multiple_testing.family_trials": {"z_fade": 2}})
    inv = R.reregistration_invariants(doc)
    assert inv["ok"] is False
    assert any("family_trials.z_fade" in f for f in inv["failures"]), inv["failures"]


def test_prose_sentences_cannot_exclude_the_retired_filing():
    """F4: "not counted" in any field of the retirement contradicts the bar."""
    cases = {
        "tests.0.universe_correction.why_in_place":
            "the ticker is corrected; KYT-05R is not counted as a separate trial",
        "superseded_entries.0.superseded_reason":
            "duplicate of KYT-05, preserved for the record; excluded from the denominator",
    }
    for path, text in cases.items():
        inv = R.reregistration_invariants(_corrected_with_retired(**{path: text}))
        assert inv["ok"] is False, path
        field = path.rsplit(".", 1)[-1]
        hit = [f for f in inv["failures"] if field in f]
        assert hit, (path, inv["failures"])


def test_shipped_mirror_does_not_contradict_its_own_denominator():
    """F5: the registry this repo publishes must pass its own invariant."""
    path = os.path.join(ROOT, "docs", "kyt_preregistrations.json")
    if not os.path.exists(path):
        return
    doc = json.load(open(path, encoding="utf-8"))
    inv = R.reregistration_invariants(doc)
    assert inv["ok"] is True, inv["failures"]
