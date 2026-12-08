#!/usr/bin/env python3
"""Pins provenance reporting and the alert-on-absence watchdog.

The defect this guards is not a wrong answer, it is a missing one: with the
6-hourly net repairing the mirror, a dead `repository_dispatch` fast path looks
exactly like a healthy system. Both tools are pinned against fixed API
responses so the decision table is measurable without a network:

  provenance  -- dispatch/schedule/manual/other counts, last-run-per-path,
                 dispatch_live / dispatch_absent / no_fte_change verdicts,
                 --strict being the only thing that turns a report into a gate
  watchdog    -- dispatch_live / no_fte_change / dispatch_absent /
                 dispatch_failed, the grace window that stops it paging between
                 an FTE push and the dispatch that answers it, and the replay
                 (`--as-of`) that reproduces the pre-fast-path world

Exit codes are the contract: the watchdog fails (1) only on a measured broken
fast path, and reports unknown (0 + ::warning::) when the API does not answer,
because an outage must neither page a human nor close a page it cannot disprove.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROVENANCE = os.path.join(ROOT, "tools", "registry_sync_provenance.py")
WATCHDOG = os.path.join(ROOT, "tools", "registry_fastpath_watchdog.py")

NOW = "2026-12-08T13:00:00Z"


def _run(tool, *extra):
    return subprocess.run([sys.executable, tool] + list(extra),
                          capture_output=True, text=True, cwd=ROOT)


def _write(tmp, name, payload):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    return path


def _runs(*runs):
    return {"total_count": len(runs), "workflow_runs": [
        {"id": rid, "event": event, "conclusion": conclusion,
         "created_at": created, "status": "completed",
         "html_url": "https://github.com/example/actions/runs/%s" % rid,
         "head_sha": "0" * 40, "run_attempt": 1}
        for rid, event, conclusion, created in runs]}


def _commit(sha, when):
    return {"sha": sha, "html_url": "https://github.com/example/commit/%s" % sha,
            "commit": {"message": "registry change\n\nbody",
                       "committer": {"date": when}}}


def _fixtures(tmp, runs, commits, sender_runs=None):
    args = ["--repo", "eltonaguiar/antigravity_review_Nov192026",
            "--as-of", NOW,
            "--runs-json", _write(tmp, "runs.json", runs),
            "--fte-json", _write(tmp, "fte.json", commits)]
    if sender_runs is not None:
        args += ["--sender-runs-json", _write(tmp, "sender.json", sender_runs)]
    return args


# ---------------------------------------------------------------------------
# provenance
# ---------------------------------------------------------------------------
def test_provenance_counts_every_path_and_names_the_current_run():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "success", "2026-12-08T06:39:17Z"),
                     (2, "schedule", "success", "2026-12-08T06:46:39Z"),
                     (3, "schedule", "success", "2026-12-08T12:43:27Z"),
                     (4, "workflow_dispatch", "success", "2026-12-08T06:12:59Z"),
                     (5, "push", "success", "2026-12-08T01:00:00Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "prov.json")
        result = _run(PROVENANCE, *_fixtures(tmp, runs, commits),
                      "--event-name", "repository_dispatch", "--json", out)
        assert result.returncode == 0, result.stdout + result.stderr
        art = json.load(open(out, encoding="utf-8"))
        assert art["counts"] == {"dispatch_sourced": 1, "schedule_sourced": 2,
                                 "manual_sourced": 1, "other": 1, "total": 5}, art["counts"]
        assert art["current_run"]["is_dispatch_sourced"] is True
        assert art["current_run"]["source"] == "dispatch"
        assert art["last"]["dispatch"]["id"] == 1
        assert art["last"]["schedule"]["id"] == 3, "last must be the newest, not the first"
        assert art["verdict"] == "dispatch_live"
        assert art["fte"]["changes_in_window"] == 1
        assert "dispatch (`repository_dispatch`, fast path)" in result.stdout


def test_provenance_calls_a_green_mirror_with_no_dispatch_dispatch_absent():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((2, "schedule", "success", "2026-12-08T06:46:39Z"),
                     (3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("b" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "prov.json")
        result = _run(PROVENANCE, *_fixtures(tmp, runs, commits), "--json", out)
        assert result.returncode == 0, result.stdout
        art = json.load(open(out, encoding="utf-8"))
        assert art["verdict"] == "dispatch_absent", art["verdict"]
        assert art["counts"]["dispatch_sourced"] == 0
        assert art["counts"]["schedule_sourced"] == 2
        assert "no `repository_dispatch` sync happened" in result.stdout


def test_provenance_says_which_trigger_this_run_was():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("b" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "prov.json")
        _run(PROVENANCE, *_fixtures(tmp, runs, commits), "--event-name", "schedule",
             "--json", out)
        art = json.load(open(out, encoding="utf-8"))
        assert art["current_run"]["is_schedule_sourced"] is True
        assert art["current_run"]["is_dispatch_sourced"] is False


def test_provenance_only_gates_when_asked():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("b" * 40, "2026-12-08T06:39:06Z")]
        args = _fixtures(tmp, runs, commits)
        assert _run(PROVENANCE, *args).returncode == 0, "reporting must not gate"
        assert _run(PROVENANCE, *(args + ["--strict"])).returncode == 2, \
            "--strict must refuse a dead fast path"
        healthy = _fixtures(tmp,
                            _runs((1, "repository_dispatch", "success", "2026-12-08T07:00:00Z")),
                            commits)
        assert _run(PROVENANCE, *(healthy + ["--strict"])).returncode == 0


def test_provenance_without_a_change_owes_no_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T12:43:27Z"))
        out = os.path.join(tmp, "prov.json")
        _run(PROVENANCE, *_fixtures(tmp, runs, []), "--json", out)
        art = json.load(open(out, encoding="utf-8"))
        assert art["verdict"] == "no_fte_change", art["verdict"]
        assert art["fte"]["changes_in_window"] == 0


# ---------------------------------------------------------------------------
# watchdog
# ---------------------------------------------------------------------------
def _watchdog(tmp, runs, commits, sender_runs=None, extra=()):
    args = _fixtures(tmp, runs, commits, sender_runs)
    args += ["--dry-run", "--issue-mode", "none"]
    return _run(WATCHDOG, *(args + list(extra)))


def test_watchdog_is_quiet_when_a_dispatch_answered_the_change():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "success", "2026-12-08T06:39:17Z"),
                     (2, "schedule", "success", "2026-12-08T06:46:39Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, extra=["--json", out])
        assert result.returncode == 0, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_live", state["state"]
        assert state["sync"]["successful_dispatch_sourced"] == 1


def test_watchdog_pages_when_the_registry_moved_and_no_dispatch_followed():
    """The card's scenario: fresh mirror, green gates, dead fast path."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((2, "schedule", "success", "2026-12-08T06:46:39Z"),
                     (3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("b" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, extra=["--json", out])
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_absent", state["state"]
        assert state["reasons"], "a page must carry its reason"
        assert "::error::" in result.stdout


def test_watchdog_does_not_page_inside_the_dispatch_grace_window():
    """FTE pushed 5 minutes ago and the dispatch is still in flight."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T06:46:39Z"))
        commits = [_commit("c" * 40, "2026-12-08T12:55:00Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, extra=["--json", out])
        assert result.returncode == 0, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "no_fte_change", state["state"]
        assert state["fte"]["changes_outside_grace"] == 0


def test_watchdog_pages_on_a_failed_dispatch_sync():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "failure", "2026-12-08T06:39:17Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, extra=["--json", out])
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_failed"
        assert state["sync"]["failed_dispatch_runs"]


def test_watchdog_pages_on_a_red_sender_run():
    """A revoked PAT shows up as a red sender run; that is a page, not a log line."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        sender = _runs((9, "push", "failure", "2026-12-08T06:39:10Z"))
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, sender_runs=sender, extra=["--json", out])
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_failed"
        assert state["sender"]["failed_runs"], state["sender"]


def test_watchdog_does_not_keep_paging_after_a_dispatch_succeeds():
    """A page that cannot clear itself is a page people mute."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "failure", "2026-12-08T06:39:17Z"),
                     (7, "repository_dispatch", "success", "2026-12-08T09:10:00Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, extra=["--json", out])
        assert result.returncode == 0, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_live", state["state"]
        assert state["sync"]["failed_dispatch_runs"], \
            "history must stay in the evidence even when it no longer pages"
        assert "history" in " ".join(state["reasons"])


def test_watchdog_pages_on_this_runs_own_broken_contract():
    """A dispatch run cannot see its own failure in the runs API - it is in flight.

    The receiver's contract assertion writes its verdict before failing, and the
    watchdog reads it, so the deliberate broken dispatch pages in the SAME
    reporting cycle instead of an hour later.
    """
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "success", "2026-12-08T06:39:17Z"),
                     (8, "repository_dispatch", "in_progress", "2026-12-08T12:50:00Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        contract = os.path.join(tmp, "contract.json")
        with open(contract, "w", encoding="utf-8") as handle:
            json.dump({"ok": False, "event_name": "repository_dispatch",
                       "failures": ["event=repository_dispatch but "
                                    "client_payload.source_commit is missing or empty"]}, handle)
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits,
                           extra=["--json", out, "--contract-json", contract])
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_failed", state["state"]
        assert state["contract"]["ok"] is False
        assert any("contract broken" in reason for reason in state["reasons"]), state["reasons"]


def test_watchdog_calls_a_change_the_last_dispatch_did_not_answer_absent():
    """A dispatch that answered yesterday's change does not cover today's."""
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "success", "2026-12-08T07:00:00Z"),
                     (3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("e" * 40, "2026-12-08T10:30:00Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits, extra=["--json", out])
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_absent", state["state"]
        assert "after that change" in " ".join(state["reasons"])


def test_watchdog_counts_the_running_dispatch_run_as_its_own_evidence():
    """A recovery dispatch must clear the page in the run that recovers it.

    The runs API cannot report the current run (conclusion=null until it ends),
    so without this every recovery attempt reads as "the newest completed
    dispatch failed" - the page could only clear an hour later, on a run that
    changes nothing.
    """
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "failure", "2026-12-08T11:43:39Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits,
                           extra=["--json", out, "--event-name", "repository_dispatch",
                                  "--this-run-id", "999", "--this-run-status", "success"])
        assert result.returncode == 0, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_live", state["state"]
        assert state["this_run"]["counted_as_evidence"] is True


def test_watchdog_pages_when_this_dispatch_run_failed():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T12:43:27Z"))
        commits = [_commit("a" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, commits,
                           extra=["--json", out, "--event-name", "repository_dispatch",
                                  "--this-run-id", "998", "--this-run-status", "failure"])
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "dispatch_failed", state["state"]
        assert "999" in json.dumps(state) or state["this_run"]["status"] == "failure"


def test_replay_does_not_see_runs_that_had_not_happened_yet():
    """`--as-of` is a replay, not a hindsight machine.

    Evaluated at 05:00 on 2026-12-08 nothing had happened yet: the registry moved
    at 05:11 and the dispatch landed at 06:39. A window that only filters from the
    left would read both and "prove" the fast path was healthy an hour and a half
    before it existed.
    """
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((1, "repository_dispatch", "success", "2026-12-08T06:39:17Z"))
        commits = [_commit("f" * 40, "2026-12-08T06:39:06Z")]
        out = os.path.join(tmp, "wd.json")
        result = _run(WATCHDOG, "--repo", "example/repo",
                      "--as-of", "2026-12-08T05:00:00Z",
                      "--runs-json", _write(tmp, "runs.json", runs),
                      "--fte-json", _write(tmp, "fte.json", commits),
                      "--dry-run", "--issue-mode", "none",
                      "--json", out)
        assert result.returncode == 0, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["sync"]["runs_in_window"] == 0, state["sync"]
        assert state["fte"]["changes_in_window"] == 0, state["fte"]
        assert state["state"] == "no_fte_change", state["state"]


def test_watchdog_replays_the_pre_fast_path_world():
    """At 06:00Z on 2026-12-08 the registry had moved and no dispatch existed yet.

    Replay is the point: the same live API data, evaluated at the instant before
    the sender went live, has to page - otherwise the alert only fires for the
    states someone thought to imagine.
    """
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((2, "schedule", "success", "2026-12-08T00:41:00Z"))
        commits = [_commit("d" * 40, "2026-12-08T05:11:09Z")]
        args = _fixtures(tmp, runs, commits, _runs()) + ["--as-of", "2026-12-08T06:00:00Z",
                                                        "--dry-run", "--issue-mode", "none"]
        out = os.path.join(tmp, "wd.json")
        result = _run(WATCHDOG, *(args + ["--json", out]))
        assert result.returncode == 1, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["as_of_utc"] == "2026-12-08T06:00:00Z"
        assert state["state"] == "dispatch_absent", state["state"]


def test_watchdog_is_quiet_with_no_change_and_no_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        runs = _runs((3, "schedule", "success", "2026-12-08T12:43:27Z"))
        out = os.path.join(tmp, "wd.json")
        result = _watchdog(tmp, runs, [], extra=["--json", out])
        assert result.returncode == 0, result.stdout
        state = json.load(open(out, encoding="utf-8"))
        assert state["state"] == "no_fte_change"


def test_the_sync_job_publishes_provenance_and_runs_the_watchdog():
    workflow = open(os.path.join(ROOT, ".github", "workflows", "registry-sync.yml"),
                    encoding="utf-8").read()
    assert "tools/registry_sync_provenance.py" in workflow, \
        "the run summary still cannot say which path repaired the mirror"
    assert "tools/registry_fastpath_watchdog.py" in workflow, \
        "the sync job does not alert on an absent dispatch"
    assert "--contract-json" in workflow, \
        "the failing dispatch run cannot see its own failure without this"
    assert "THIS_RUN_STATUS" in workflow and "job.status" in workflow, \
        "the running dispatch cannot be judged without its own status"
    assert "actions: read" in workflow, \
        "the runs API needs actions: read once permissions are narrowed"
    assert "issues: write" in workflow, "the page cannot be opened without issues: write"
    assert workflow.count("if: always()") >= 2, \
        "provenance and the watchdog must report even when an earlier step failed"


def test_the_watchdog_runs_on_its_own_schedule():
    path = os.path.join(ROOT, ".github", "workflows", "registry-fastpath-watchdog.yml")
    assert os.path.exists(path), \
        "absence must be checked on a clock, not only when a sync happens to run"
    text = open(path, encoding="utf-8").read()
    assert "schedule:" in text and "cron:" in text
    assert "tools/registry_fastpath_watchdog.py" in text
    assert "actions: read" in text and "issues: write" in text
    assert "timeout-minutes:" in text, "every job in this repo carries a timeout"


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
    print("%d/%d registry fast-path cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
