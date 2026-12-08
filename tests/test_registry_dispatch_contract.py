#!/usr/bin/env python3
"""Pins the cross-repo dispatch contract, both directions.

The sender and the receiver agree on `client_payload.source_commit` by
inspection only. A rename on either side does not fail anything by itself:
GitHub accepts the dispatch, the receiver still repairs the mirror from the
source of record, and the run summary prints an empty provenance line. The
assertion in `tools/registry_dispatch_contract.py` is the only place that
failure can be seen, so it is pinned here: present -> pass, absent/blank/
malformed -> fail, and a non-dispatch run owes nothing.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "tools", "registry_dispatch_contract.py")
SHA = "062ed430741c36f096b0bcbfd03bb9013ef7e31d"


def _run(*extra):
    return subprocess.run([sys.executable, TOOL] + list(extra),
                          capture_output=True, text=True, cwd=ROOT)


def test_dispatch_with_a_source_commit_passes():
    result = _run("--event-name", "repository_dispatch", "--source-commit", SHA,
                  "--source-repo", "eltonaguiar/findtorontoevents_antigravity.ca")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK" in result.stdout


def test_dispatch_without_a_source_commit_fails_loudly():
    for commit in ("", "   ", None):
        args = ["--event-name", "repository_dispatch", "--source-commit", "" if commit is None else commit]
        result = _run(*args)
        assert result.returncode == 1, (commit, result.returncode, result.stdout)
        assert "::error::" in result.stdout, "a failure must be an annotation, not just an exit code: %r" % result.stdout
        assert "source_commit" in result.stdout


def test_a_renamed_field_reads_as_absent_not_as_an_empty_string():
    """The sender renaming `source_commit` looks exactly like a missing value."""
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "contract.json")
        result = _run("--event-name", "repository_dispatch", "--source-commit", "",
                      "--json", out)
        assert result.returncode == 1
        verdict = json.load(open(out, encoding="utf-8"))
        assert verdict["payload_required"] is True
        assert verdict["source_commit_present"] is False
        assert verdict["source_commit_shape"] == "absent"
        assert verdict["ok"] is False
        assert verdict["failures"], "the artifact must name the failure"


def test_a_non_sha_value_is_not_accepted_as_a_commit():
    result = _run("--event-name", "repository_dispatch",
                  "--source-commit", "fte-registry-changed")
    assert result.returncode == 1, result.stdout
    assert "not a git object id" in result.stdout


def test_schedule_and_manual_runs_owe_no_payload():
    for event in ("schedule", "workflow_dispatch"):
        result = _run("--event-name", event, "--source-commit", "")
        assert result.returncode == 0, (event, result.stdout)
        assert "OK" in result.stdout


def test_the_receiver_runs_the_assertion_on_dispatch_runs():
    workflow = open(os.path.join(ROOT, ".github", "workflows", "registry-sync.yml"),
                    encoding="utf-8").read()
    assert "tools/registry_dispatch_contract.py" in workflow, \
        "the receiver does not assert the payload field at all"
    assert "--source-commit" in workflow, "the assertion is not wired to the payload"
    assert "github.event.client_payload.source_commit" in workflow, \
        "the assertion must read the real payload field"
    assert "github.event_name == 'repository_dispatch'" in workflow, \
        "the assertion must be scoped to the dispatch path"
    # It has to run before the mirror is written: a renamed field must stop the
    # run, not be discovered after the commit.
    assert workflow.index("tools/registry_dispatch_contract.py") < workflow.index(
        "tools/registry_sync.py --sync"), \
        "the contract assertion must precede the repair"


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
    print("%d/%d dispatch-contract cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
