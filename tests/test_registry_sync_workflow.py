#!/usr/bin/env python3
"""Pins the registry REPAIR job, not just the registry check.

The 2026-12-08 defect was not in the gate: `gates.yml` only checked the mirror
and no workflow ever ran `tools/registry_sync.py --sync`, so every FTE registry
change reddened the hardening gates until someone edited the mirror by hand.
The fix is a workflow, and a workflow can regress in the same silent way the
check did - by being deleted, by being wired to push so it becomes another
per-push writer, or by committing more than the one file it is allowed to move.

Cases
  A trigger     -- schedule + repository_dispatch (+ workflow_dispatch), never push/PR
  B repair      -- runs `registry_sync.py --sync` and keeps its exit-2 refusal
  C only mirror -- commits docs/kyt_preregistrations.json by pathspec, only when changed
  D verifier    -- runs the gate in the same job, before the commit and after the push
  E no pinning  -- never pins the source to a fixed ref/commit, never loosens the gate

Text assertions on purpose: this suite is run by gates.yml, which installs no
YAML parser, and a workflow that stops containing one of these strings is the
defect, not a formatting preference.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "registry-sync.yml")


def _text():
    with open(WORKFLOW, encoding="utf-8") as fh:
        return fh.read()


def test_trigger_is_dispatch_or_schedule_never_push():
    """A: a per-push sync would be a second writer racing the ordinary commits."""
    t = _text()
    assert "schedule:" in t, "no schedule - nothing repairs the mirror if a dispatch is lost"
    assert "repository_dispatch:" in t, "no dispatch hook - the fast path from FTE is missing"
    assert "fte-registry-changed" in t, "the dispatch type an FTE sender has to use is not named"
    assert "workflow_dispatch:" in t, "no manual trigger for an operator"
    for forbidden in ("\n  push:", "\n  pull_request:"):
        assert forbidden not in t, "registry sync must not run on %r" % forbidden.strip()


def test_repair_runs_sync_and_keeps_the_provenance_refusal():
    """B: the tool that repairs is --sync, and exit 2 must fail the job."""
    t = _text()
    assert "tools/registry_sync.py --sync" in t, "the job does not actually run the repair"
    assert 'if [ "$rc" -eq 2 ]' in t, "exit 2 (unreadable source / lost provenance) is not handled"
    assert "provenance" in t.lower(), "the refusal is not explained where it is handled"
    assert "exit 2" in t, "a refusal must fail the job, not continue to a commit"


def test_commits_only_the_mirror_and_only_when_it_changed():
    """C: one path, pathspec-addressed, behind a change check with an early exit."""
    t = _text()
    change_check = "git diff --quiet HEAD -- docs/kyt_preregistrations.json"
    assert change_check in t, "commits without first proving the mirror changed"
    assert "git add -- docs/kyt_preregistrations.json" in t, "the add is not path-scoped"
    assert "git commit" in t and "-- docs/kyt_preregistrations.json" in t, \
        "the commit is not path-scoped to the mirror"
    assert t.index(change_check) < t.index("git add -- docs/kyt_preregistrations.json"), \
        "the change check must precede the add"
    noop = t.index("nothing to commit")
    assert t.index(change_check) < noop < t.index("git add -- docs/kyt_preregistrations.json"), \
        "the no-op path must exit before staging anything"
    for forbidden in ("git add -A", "git add .", "git commit -a", "git commit -am"):
        assert forbidden not in t, "%r would sweep unrelated artifacts into the sync commit" % forbidden


def test_gate_verifies_before_the_commit_and_after_the_push():
    """D: the gate is the verifier in the same job, on both sides of the commit."""
    t = _text()
    assert t.count("tools/registry_sync_gate.py") >= 2, \
        "the gate must run before committing and again after the push"
    first_gate = t.index("tools/registry_sync_gate.py")
    commit = t.index("git commit")
    push = t.index("git push")
    last_gate = t.rindex("tools/registry_sync_gate.py")
    assert first_gate < commit, "a mirror the gate would reject can be committed"
    assert push < last_gate, "the pushed tree is never re-verified"
    assert "--no-audit" not in t, "the gate's measured-state write must not be disabled"


def test_never_pins_the_source_and_never_loosens_the_gate():
    """E: pinning trades recurring red for recurring staleness; the card forbids it."""
    t = _text()
    for forbidden in ("--fte-ref", "--fte-registry", "FTE_REF"):
        assert forbidden not in t, "%r pins the mirror to a fixed source" % forbidden
    assert "contents: write" in t, "the job cannot commit the repair without contents: write"
    assert "cancel-in-progress: false" in t, "a sync in flight must queue, not be cancelled"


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
    print("%d/%d registry-sync-workflow cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
