#!/usr/bin/env python3
"""Acceptance cases for tools/registry_sync_gate.py (the exit-code policy).

The defect these pin is that the caller flattened the tool's three outcomes:
GitHub runs `run: |` under `bash -e`, so registry_sync.py's exit 2 (source of
record unreadable) and exit 1 (drift) both aborted the step and read as the
same failure. A foreign repo's transient 404 could then red this repo's CI, on
the step placed first. And the sync state was published as a boolean even when
nothing had been read.

The second defect these pin: DRIFT exited 1 and published `false` only to the
`--json` evidence file, so `docs/prereg_forward_audit.json` kept a previous
`true`; the next unavailable run then copied that stale `true` into
`registry_last_measured_in_sync`, the field a reader trusts as the last real
answer. Every measured path now goes through one writer, `publish_state`.

Cases
  G0 in sync      -- exit 0 continues, no retry, writes true (+ last measured true)
  G1 drift        -- exit 1 fails closed, moved fields survive, writes false
  G2 retry        -- exit 2 then 0: retried with 20 s then 60 s, then green
  G2 exhausted    -- exit 2 three times: distinct verdict, exit 2, null state
  G2 then drift   -- a retry that discovers drift is still drift
  G3 gate error   -- an unexpected exit is not reported as drift and writes nothing
  G4 pinned       -- stale comparison is labelled and still exits 2
  G5 workflow     -- the step branches on the exit code instead of `bash -e`
  G6 idempotent   -- a second unavailable run keeps the first last-measured value
  G7 shell        -- the workflow's own bash, with exit codes stubbed, returns
                     0/1/2/3 and only a green gate reaches --require-sync
  G8 chain        -- drift -> unavailable never leaves last measured true
  G9 agreement    -- evidence JSON and the audit artifact agree on every path
  G10 one writer  -- only publish_state writes the artifact; three paths, three values
  G11 run-owned   -- unavailable -> drift: the error and attempt history describe the
                     drift, not the previous unavailable run
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import registry_sync_gate as G  # noqa: E402


# What registry_sync.py --check prints when it read the record: the commit it
# pinned (12 chars) and the content sha of the bytes it compared.
SOURCE = ("source of record : https://raw.githubusercontent.com/x/main/kyt.json "
          "(github_raw, commit 95fbf8113ef1)\n"
          "source sha256    : %s  (19095 B, 8 tests)\n" % ("b" * 64))
MOVED = (SOURCE
         + "moved fields     : 1\n"
         + "  tests.KYT-06.in_sample.t                      only_in_fte    "
           "mirror=None fte=2.88\n"
         + "VERDICT          : DRIFT\n")
IN_SYNC = SOURCE + "moved fields     : 0\nVERDICT          : IN SYNC\n"
UNAVAILABLE = ("ERROR: cannot read https://raw.githubusercontent.com/x: HTTP Error 404\n"
               "VERDICT: SOURCE UNAVAILABLE - refusing to report sync state\n")


class SeqRunner:
    """A fake registry_sync.py: one (exit, output) pair per call, last repeats."""

    def __init__(self, seq):
        self.seq = list(seq)
        self.calls = []

    def __call__(self, extra):
        self.calls.append(list(extra))
        return self.seq[min(len(self.calls) - 1, len(self.seq) - 1)]


class ByArgsRunner:
    """Answers the plain check and the pinned-ref check differently."""

    def __init__(self, plain, pinned):
        self.plain, self.pinned, self.calls = plain, pinned, []

    def __call__(self, extra):
        self.calls.append(list(extra))
        return self.pinned if extra[:1] == ["--fte-ref"] else self.plain


def _audit(path, in_sync=True, commit="95fbf8113ef1d81289c96dab2b07396e4cecb977"):
    doc = {"schema": "prereg-forward-audit/v2", "registry_in_sync": in_sync,
           "registry_sha256": "aaaa", "registry_fte_sha256": "bbbb",
           "registry_fte_commit": commit, "audited_at": "2026-12-08T05:04:13Z"}
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    return doc


def _tmpdir():
    return tempfile.mkdtemp(prefix="registry-sync-gate-test-")


def _run(argv, runner, sleeps):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = G.main(argv, runner=runner, sleeper=sleeps.append)
    return rc, out.getvalue()


def test_in_sync_continues_and_writes_true():
    """G0: exit 0 means the source was read and matched; continue and write true.

    This case used to assert the opposite - that a green run must leave the
    artifact alone - which was the gap, not the policy: the only writer ran on
    exit 2, so drift and in-sync both left whatever the artifact already said.
    """
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit, in_sync=False)
    sleeps = []
    rc, out = _run(["--audit", audit, "--json", evidence], SeqRunner([(0, IN_SYNC)]), sleeps)
    assert rc == 0, (rc, out)
    assert sleeps == [], sleeps
    assert "VERDICT: IN SYNC" in out
    doc = json.load(open(evidence, encoding="utf-8"))
    assert doc["registry_in_sync"] is True and doc["exit_code"] == 0
    assert len(doc["attempts"]) == 1
    published = json.load(open(audit, encoding="utf-8"))
    assert published["registry_in_sync"] is True, published
    assert published["registry_last_measured_in_sync"] is True
    assert published["registry_last_measured_by"] == "registry_sync_gate.py"
    assert published["registry_last_measured_fte_commit"] == "95fbf8113ef1"
    assert published["registry_last_measured_fte_sha256"] == "b" * 64
    assert published["registry_moved_fields"] == []
    # Timestamps and the audit's own fields are kept, not rewritten.
    assert published["audited_at"] == "2026-12-08T05:04:13Z"
    assert published["registry_sha256"] == "aaaa"
    assert published["registry_source_error"] is None
    assert doc["audit_artifact"]["agrees"] is True


def test_drift_fails_closed_and_writes_false():
    """G1: exit 1 is a measured disagreement: fail, name the fields, write false."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit, in_sync=True)
    sleeps = []
    rc, out = _run(["--audit", audit, "--json", evidence], SeqRunner([(1, MOVED)]), sleeps)
    assert rc == G.EXIT_DRIFT, (rc, out)
    assert sleeps == [], "drift must not be retried - it is a fact, not a blip"
    assert "VERDICT: DRIFT" in out
    assert "tests.KYT-06.in_sample.t" in out, "the moved field was swallowed"
    doc = json.load(open(evidence, encoding="utf-8"))
    assert doc["registry_in_sync"] is False and doc["exit_code"] == 1
    published = json.load(open(audit, encoding="utf-8"))
    assert published["registry_in_sync"] is False, (
        "drift was measured and the audit artifact still says %r"
        % published.get("registry_in_sync"))
    assert published["registry_last_measured_in_sync"] is False, \
        "the measured false must also be what 'last measured' says"
    assert published["registry_source_verdict"] == "DRIFT"
    assert published["registry_source_gate_attempts"] == [{"attempt": 1, "exit": 1,
                                                           "at": doc["attempts"][0]["at"]}]
    assert published["registry_moved_fields"] == [
        {"path": "tests.KYT-06.in_sample.t", "kind": "only_in_fte",
         "mirror": "None", "fte": "2.88"}], published["registry_moved_fields"]
    assert published["registry_last_measured_fte_commit"] == "95fbf8113ef1"
    assert published["audited_at"] == "2026-12-08T05:04:13Z", "the timestamp was rewritten"
    assert doc["audit_artifact"]["agrees"] is True


def test_unavailable_then_available_retries_20_then_60():
    """G2: exit 2 is retried, 3 attempts total, 20 s then 60 s."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit)
    sleeps = []
    runner = SeqRunner([(2, UNAVAILABLE), (2, UNAVAILABLE), (0, IN_SYNC)])
    rc, out = _run(["--audit", audit, "--json", evidence], runner, sleeps)
    assert rc == 0, (rc, out)
    assert sleeps == [20, 60], sleeps
    assert len(runner.calls) == 3, runner.calls
    assert "retry: source of record unavailable (exit 2, not drift)" in out
    doc = json.load(open(evidence, encoding="utf-8"))
    assert doc["registry_in_sync"] is True
    assert [a["exit"] for a in doc["attempts"]] == [2, 2, 0]
    assert [a.get("retry_after_seconds") for a in doc["attempts"]] == [20, 60, None]


def test_still_unavailable_is_a_distinct_exit_and_publishes_null():
    """G2 exhausted: unknown is a third state - never true, never false."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit, in_sync=True, commit="95fbf8113ef1d81289c96dab2b07396e4cecb977")
    sleeps = []
    runner = SeqRunner([(2, UNAVAILABLE)])
    rc, out = _run(["--audit", audit, "--json", evidence,
                    "--no-pinned-fallback"], runner, sleeps)
    assert rc == G.EXIT_SOURCE_UNAVAILABLE, (rc, out)
    assert rc != G.EXIT_DRIFT, "source unavailable must not share drift's exit code"
    assert sleeps == [20, 60], sleeps
    assert "VERDICT: SOURCE UNAVAILABLE" in out
    assert "NOT drift" in out
    assert "VERDICT: DRIFT" not in out
    doc = json.load(open(evidence, encoding="utf-8"))
    assert doc["registry_in_sync"] is None, doc
    assert doc["exit_code"] == G.EXIT_SOURCE_UNAVAILABLE
    published = json.load(open(audit, encoding="utf-8"))
    assert published["registry_in_sync"] is None, published
    assert published["registry_source_verdict"] == "SOURCE UNAVAILABLE"
    assert published["registry_last_measured_in_sync"] is True
    assert published["registry_last_measured_at"] == "2026-12-08T05:04:13Z"
    assert published["registry_last_measured_fte_commit"].startswith("95fbf811")
    assert "HTTP Error 404" in published["registry_source_error"]


def test_unavailable_then_drift_is_reported_as_drift():
    """G2 then drift: a retry that measures disagreement is drift, not unknown."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    _audit(audit)
    sleeps = []
    rc, out = _run(["--audit", audit, "--json", os.path.join(d, "gate.json")],
                   SeqRunner([(2, UNAVAILABLE), (1, MOVED)]), sleeps)
    assert rc == G.EXIT_DRIFT, (rc, out)
    assert sleeps == [20], sleeps
    assert "tests.KYT-06.in_sample.t" in out
    assert json.load(open(os.path.join(d, "gate.json"), encoding="utf-8"))["registry_in_sync"] is False


def test_unexpected_exit_is_a_gate_error_not_drift():
    """G3: an unmeasured failure must not be published as drift."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit, in_sync=True)
    sleeps = []
    rc, out = _run(["--audit", audit, "--json", evidence], SeqRunner([(7, "boom\n")]), sleeps)
    assert rc == G.EXIT_GATE_ERROR, (rc, out)
    assert sleeps == [], "an unexpected exit is not a transient network error"
    assert "VERDICT: GATE ERROR" in out
    assert "VERDICT: DRIFT" not in out
    doc = json.load(open(evidence, encoding="utf-8"))
    assert doc["registry_in_sync"] is None
    assert doc["audit_artifact"] is None, "nothing was measured, so nothing may be published"
    published = json.load(open(audit, encoding="utf-8"))
    assert published["registry_in_sync"] is True
    assert "registry_last_measured_in_sync" not in published


def test_pinned_fallback_is_labelled_stale_and_still_exits_2():
    """G4: a stale-but-known comparison is evidence, not the sync state."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit, commit="95fbf8113ef1d81289c96dab2b07396e4cecb977")
    sleeps = []
    runner = ByArgsRunner(plain=(2, UNAVAILABLE),
                          pinned=(0, IN_SYNC))
    rc, out = _run(["--audit", audit, "--json", evidence], runner, sleeps)
    assert rc == G.EXIT_SOURCE_UNAVAILABLE, (rc, out)
    assert sleeps == [20, 60]
    assert ["--fte-ref", "95fbf8113ef1d81289c96dab2b07396e4cecb977"] in runner.calls, runner.calls
    assert "STALE comparison" in out
    assert "pinned comparison: MATCH at 95fbf8113ef1" in out
    doc = json.load(open(evidence, encoding="utf-8"))
    assert doc["registry_in_sync"] is None
    assert doc["pinned_comparison"]["in_sync_at_pinned_commit"] is True
    assert doc["pinned_comparison"]["commit"].startswith("95fbf811")
    published = json.load(open(audit, encoding="utf-8"))
    assert published["registry_in_sync"] is None
    assert published["registry_pinned_comparison"]["in_sync_at_pinned_commit"] is True


def test_second_unavailable_run_keeps_the_first_last_measured_value():
    """G6: nulling twice must not erase the last real measurement."""
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    _audit(audit, in_sync=True)
    quiet = lambda *_: None  # noqa: E731 - a silent emitter for a direct call
    G.publish_state(audit, None, "SOURCE UNAVAILABLE", "404",
                    [{"attempt": 1, "exit": 2}], emit=quiet)
    first = json.load(open(audit, encoding="utf-8"))
    G.publish_state(audit, None, "SOURCE UNAVAILABLE", "404 again",
                    [{"attempt": 1, "exit": 2}], emit=quiet)
    second = json.load(open(audit, encoding="utf-8"))
    assert second["registry_in_sync"] is None
    assert second["registry_last_measured_in_sync"] is True
    assert second["registry_last_measured_by"] == "prereg_forward_audit.py"
    assert second["registry_last_measured_at"] == first["registry_last_measured_at"]
    assert second["registry_source_error"] == "404 again"
    assert first["registry_last_measured_at"] == "2026-12-08T05:04:13Z"


def test_drift_then_unavailable_never_leaves_a_stale_true():
    """G8: the chain, not the single cases.

    Step 1 measures a match and writes true. Step 2 measures DRIFT and must
    write false - before the fix it wrote only its evidence file, so the audit
    artifact still said true. Step 3 measures nothing, so it may only keep the
    last measurement; a stale true would be laundered into the history field.
    """
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    _audit(audit, in_sync=True)
    sleeps = []

    ev0 = os.path.join(d, "gate_good.json")
    rc, out = _run(["--audit", audit, "--json", ev0], SeqRunner([(0, IN_SYNC)]), sleeps)
    assert rc == 0, (rc, out)
    good = json.load(open(audit, encoding="utf-8"))
    assert good["registry_in_sync"] is True
    assert good["registry_last_measured_in_sync"] is True
    assert json.load(open(ev0, encoding="utf-8"))["audit_artifact"]["agrees"] is True

    ev1 = os.path.join(d, "gate_drift.json")
    rc, out = _run(["--audit", audit, "--json", ev1], SeqRunner([(1, MOVED)]), sleeps)
    assert rc == G.EXIT_DRIFT, (rc, out)
    drifted = json.load(open(audit, encoding="utf-8"))
    assert drifted["registry_in_sync"] is False
    assert drifted["registry_last_measured_in_sync"] is False, (
        "the measured DRIFT did not reach the audit artifact: %r" % drifted)
    assert json.load(open(ev1, encoding="utf-8"))["audit_artifact"]["agrees"] is True

    ev2 = os.path.join(d, "gate_unavailable.json")
    runner = ByArgsRunner(plain=(2, UNAVAILABLE), pinned=(0, IN_SYNC))
    rc, out = _run(["--audit", audit, "--json", ev2], runner, sleeps)
    assert rc == G.EXIT_SOURCE_UNAVAILABLE, (rc, out)
    final = json.load(open(audit, encoding="utf-8"))
    assert final["registry_in_sync"] is None
    assert final["registry_last_measured_in_sync"] is False, (
        "the unavailable run recorded 'last measured: true' when the last "
        "actual measurement was DRIFT")
    assert final["registry_last_measured_at"] == drifted["registry_last_measured_at"]
    assert final["registry_last_measured_fte_commit"] == drifted["registry_last_measured_fte_commit"]
    assert final["registry_pinned_comparison"]["in_sync_at_pinned_commit"] is True
    evidence = json.load(open(ev2, encoding="utf-8"))
    assert evidence["registry_in_sync"] is None
    assert evidence["audit_artifact"]["agrees"] is True

    # A later measurement must not leave the previous run's stale comparison -
    # or its null verdict - standing next to the new value.
    ev3 = os.path.join(d, "gate_drift_again.json")
    rc, out = _run(["--audit", audit, "--json", ev3], SeqRunner([(1, MOVED)]), sleeps)
    assert rc == G.EXIT_DRIFT, (rc, out)
    remeasured = json.load(open(audit, encoding="utf-8"))
    assert remeasured["registry_in_sync"] is False
    assert remeasured["registry_last_measured_in_sync"] is False
    assert "registry_pinned_comparison" not in remeasured, (
        "a stale pinned comparison outlived the run that made it")
    assert "registry_source_unavailable_at" not in remeasured
    assert remeasured["registry_source_error"] is None
    assert [a["exit"] for a in remeasured["registry_source_gate_attempts"]] == [1], (
        "the unavailable run's exit-2 history outlived the drift that replaced it")


def test_unavailable_then_drift_describes_this_run_not_the_previous_one():
    """G11: the card's exact chain - a DRIFT immediately after an UNAVAILABLE.

    Rule 4 of tri-state-artifact-writers: a field owned by the previous run must
    be replaced by this run's, never left standing beside a new measurement.
    `registry_source_verdict` and `registry_source_unavailable_at` were already
    cleared on a measured path; `registry_source_error` and
    `registry_source_gate_attempts` are the two that can survive. If they do,
    the artifact shows the right state beside the wrong explanation - a 404 and
    an exit-2 history on a run that read the record and exited 1.

    This case fails if either write is moved back under the `state is None`
    branch (the defect), even though the headline state stays correct.
    """
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    _audit(audit, in_sync=True)

    # 1. the source cannot be read: null state, a 404, and a history of exit 2.
    ev_unavailable = os.path.join(d, "gate_unavailable.json")
    rc, out = _run(["--audit", audit, "--json", ev_unavailable, "--no-pinned-fallback"],
                   SeqRunner([(2, UNAVAILABLE)]), [])
    assert rc == G.EXIT_SOURCE_UNAVAILABLE, (rc, out)
    unavailable = json.load(open(audit, encoding="utf-8"))
    assert unavailable["registry_in_sync"] is None
    assert "HTTP Error 404" in unavailable["registry_source_error"]
    assert [a["exit"] for a in unavailable["registry_source_gate_attempts"]] == [2, 2, 2]
    assert "registry_source_unavailable_at" in unavailable

    # 2. the source IS read and differs. Every explanatory field must belong to
    #    this run: a source that was read has no error, and this run's history
    #    is one attempt that exited 1.
    ev_drift = os.path.join(d, "gate_drift.json")
    rc, out = _run(["--audit", audit, "--json", ev_drift, "--no-pinned-fallback"],
                   SeqRunner([(1, MOVED)]), [])
    assert rc == G.EXIT_DRIFT, (rc, out)
    drifted = json.load(open(audit, encoding="utf-8"))
    assert drifted["registry_in_sync"] is False
    assert drifted["registry_last_measured_in_sync"] is False
    assert drifted["registry_source_verdict"] == "DRIFT"
    assert drifted["registry_source_error"] is None, (
        "the previous unavailable run's error outlived the run that read the "
        "record: %r" % (drifted["registry_source_error"],))
    assert [a["exit"] for a in drifted["registry_source_gate_attempts"]] == [1], (
        "the previous unavailable run's attempt history outlived this run: %r"
        % (drifted["registry_source_gate_attempts"],))
    assert "registry_source_unavailable_at" not in drifted
    assert json.load(open(ev_drift, encoding="utf-8"))["audit_artifact"]["agrees"] is True


def test_evidence_and_audit_artifact_agree_on_every_path():
    """G9: the two published artifacts may not disagree on any measured path."""
    cases = [
        ("IN SYNC", [(0, IN_SYNC)], 0, True),
        ("DRIFT", [(1, MOVED)], 1, False),
        ("SOURCE UNAVAILABLE", [(2, UNAVAILABLE)], 2, None),
    ]
    for label, seq, want_rc, want_state in cases:
        d = _tmpdir()
        audit = os.path.join(d, "audit.json")
        evidence = os.path.join(d, "gate.json")
        _audit(audit, in_sync=True)
        rc, out = _run(["--audit", audit, "--json", evidence, "--no-pinned-fallback"],
                       SeqRunner(seq), [])
        assert rc == want_rc, (label, rc, out)
        gate = json.load(open(evidence, encoding="utf-8"))
        published = json.load(open(audit, encoding="utf-8"))
        assert gate["registry_in_sync"] is want_state, (label, gate)
        assert published["registry_in_sync"] is want_state, (label, published)
        assert gate["audit_artifact"]["registry_in_sync"] is want_state, (label, gate)
        assert gate["audit_artifact"]["agrees"] is True, (label, gate["audit_artifact"])
        if want_state is not None:
            assert published["registry_last_measured_in_sync"] is want_state, (label, published)
    # A gate error measured nothing: no artifact write is claimed and none happens.
    d = _tmpdir()
    audit = os.path.join(d, "audit.json")
    evidence = os.path.join(d, "gate.json")
    _audit(audit, in_sync=True)
    rc, _ = _run(["--audit", audit, "--json", evidence], SeqRunner([(7, "boom\n")]), [])
    assert rc == G.EXIT_GATE_ERROR
    assert json.load(open(evidence, encoding="utf-8"))["audit_artifact"] is None
    assert json.load(open(audit, encoding="utf-8"))["registry_in_sync"] is True


def test_only_one_writer_touches_the_artifact():
    """G10: three measured paths, three values, one writer - and nothing else writes.

    publish_state is replaced by a recorder that does NOT write. If any other
    code path wrote the artifact, it would change here; the recorder also pins
    the value each path asks for, including the gate error that asks for none.
    """
    requested = []
    original = G.publish_state

    def recorder(audit_path, state, verdict, error, history, **kwargs):
        # Capture the whole call: the state and verdict each path asks for, and
        # the error/attempt history it passes - those must describe THIS run on
        # every measured path, not be inherited from an earlier one. A writer
        # restricted to the null path would leave this list empty for 0 and 1.
        requested.append((state, verdict, tuple(a["exit"] for a in history), error))
        return {"registry_in_sync": state, "registry_last_measured_in_sync": state,
                "registry_last_measured_at": "recorded"}

    cases = [([(0, IN_SYNC)], (True, "IN SYNC", (0,), None)),
             ([(1, MOVED)], (False, "DRIFT", (1,), None)),
             ([(2, UNAVAILABLE)], (None, "SOURCE UNAVAILABLE", (2, 2, 2),
                                   "cannot read https://raw.githubusercontent.com/x: HTTP Error 404")),
             ([(7, "boom\n")], None)]
    try:
        G.publish_state = recorder
        for seq, want_call in cases:
            d = _tmpdir()
            audit = os.path.join(d, "audit.json")
            evidence = os.path.join(d, "gate.json")
            _audit(audit, in_sync=True)
            before = open(audit, "rb").read()
            requested[:] = []
            _run(["--audit", audit, "--json", evidence, "--no-pinned-fallback"],
                 SeqRunner(seq), [])
            if want_call is None:
                assert requested == [], "a measured value was published for a gate error"
            else:
                assert requested == [want_call], requested
                # the recorded call is also what the evidence reports as written
                assert json.load(open(evidence, encoding="utf-8"))["audit_artifact"]["agrees"] is True
            assert open(audit, "rb").read() == before, \
                "%r wrote the audit artifact outside publish_state" % (seq,)
    finally:
        G.publish_state = original


def _registry_step_block():
    text = open(os.path.join(ROOT, ".github", "workflows", "gates.yml"),
                encoding="utf-8").read()
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith("- name: Forward registry mirror equals the source of record"):
            start = i
            break
    assert start is not None, "the registry gate step is gone from gates.yml"
    block = []
    for line in lines[start + 1:]:
        if re.match(r"^      - name:", line):
            break
        block.append(line)
    for i, line in enumerate(block):
        if re.match(r"^\s*run:\s*\|\s*$", line):
            body = block[i + 1:]
            return textwrap.dedent("\n".join(body)).rstrip() + "\n"
    raise AssertionError("the registry step has no `run: |` block: %r" % block[:5])


def test_workflow_branches_on_the_exit_code_instead_of_bash_e():
    """G5: the step must capture 0/1/2 and keep --require-sync second."""
    block = _registry_step_block()
    assert "tools/registry_sync_gate.py" in block, block
    assert "set +e" in block and "rc=$?" in block, block
    assert re.search(r'if \[ "\$rc" -eq 1 \]', block), block
    assert re.search(r'elif \[ "\$rc" -eq 2 \]', block), block
    assert re.search(r'elif \[ "\$rc" -ne 0 \]', block), block
    assert "tools/prereg_forward_audit.py --require-sync" in block, block
    assert (block.index("registry_sync_gate.py")
            < block.index("prereg_forward_audit.py --require-sync")), \
        "--require-sync must run after the gate"
    assert not re.search(r"^\s*python\s+tools/registry_sync\.py\s+--check\s*$", block, re.M), \
        "the bare check is back under bash -e; the exit-code distinction is flattened again"


def test_workflow_shell_maps_stubbed_exit_codes():
    """G7: run the step's real bash with 0/1/2/3 stubbed - the exact flattening.

    G5 checks the text; this executes it under `bash -e` (the way GitHub does),
    with the gate command replaced by a stub exit code and --require-sync
    replaced by a marker, so the mapping and the ordering are observed, not read.
    """
    bash = shutil.which("bash")
    if not bash:
        print("SKIP test_workflow_shell_maps_stubbed_exit_codes: bash not on PATH")
        return
    script = _registry_step_block()
    cases = [
        # stub exit -> step exit, message, does --require-sync run?
        (0, 0, None, True),
        (1, 1, "registry DRIFT", False),
        (2, 2, "registry SOURCE UNAVAILABLE", False),
        (3, 3, "registry sync gate errored", False),
        (137, 3, "registry sync gate errored", False),
    ]
    for stub, want, needle, prereg in cases:
        body = script.replace(
            "python tools/registry_sync_gate.py --json diag/registry_sync_gate.json",
            "%s -c 'exit %d'" % (shlex.quote(bash), stub))
        body = body.replace(
            "python tools/prereg_forward_audit.py --require-sync", "echo PREREG_RAN")
        proc = subprocess.run([bash, "-e", "-c", body], capture_output=True, text=True)
        observed = proc.stdout + proc.stderr
        assert proc.returncode == want, (stub, proc.returncode, observed)
        if needle:
            assert needle in observed, (stub, observed)
        assert ("PREREG_RAN" in observed) is prereg, (stub, observed)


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
    print("%d/%d registry-sync-gate cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
