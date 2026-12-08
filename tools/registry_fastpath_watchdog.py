#!/usr/bin/env python3
"""Alert on ABSENCE of the registry fast path, not on its failure.

The fast path (`repository_dispatch` -> `registry-sync`) has no failure mode
this repository can see: when the sender's PAT is rotated, revoked or
mis-scoped the dispatch never arrives, the 6-hourly net repairs the mirror, and
every gate stays green. "A fresh mirror" is therefore not evidence of health,
and the only durable signal is that the FTE registry *moved* and nothing
dispatch-sourced followed it.

This tool asks exactly that question and pages when the answer is wrong:

    FTE registry changed at T  ->  a repository_dispatch sync at/after T

States (`state` in the artifact):

    dispatch_live           a dispatch-sourced sync succeeded in the window
    no_fte_change           nothing changed in the window, so nothing was owed
    dispatch_absent         FTE changed and NO dispatch-sourced sync happened
    dispatch_failed         a dispatch-sourced sync ran and failed, or the FTE
                            sender (`dispatch-registry-changed.yml`) ran and
                            failed - a red sender run is a page, not a log line
    provenance_unavailable  the API did not answer; unknown is not healthy

`dispatch_absent` / `dispatch_failed` -> exit 1 and a sticky issue (open,
commented once per distinct evidence fingerprint, closed when the state
clears). `provenance_unavailable` -> exit 0 with a warning annotation: an API
hiccup must not page a human, and must not close an open page either.

The `--as-of` knob replays the decision at a past instant against live API data,
which is how the pre-fast-path world was measured: at 2026-12-08T05:00Z the FTE
registry had changed and no dispatch existed, so this watchdog pages - even
though the mirror was in sync and every gate was green.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import registry_provenance as rp  # noqa: E402

SCHEMA = "registry-fastpath-watchdog/v1"
ISSUE_PREFIX = "[fast-path]"
ISSUE_TITLE = ("%s the registry fast path is not repairing the mirror"
               % ISSUE_PREFIX)
BROKEN = ("dispatch_absent", "dispatch_failed")


def measure(args, as_of, since, token, repo):
    state = {
        "schema": SCHEMA,
        "generated_utc": rp.iso(rp.utcnow()),
        "as_of_utc": rp.iso(as_of),
        "window": {"hours": args.window_hours, "since_utc": rp.iso(since),
                   "until_utc": rp.iso(as_of),
                   "grace_minutes": args.grace_minutes},
        "repository": repo,
        "fte": {"repo": args.fte_repo, "path": args.fte_path,
                "changes_in_window": None, "last_change": None},
        "sync": {"runs_in_window": None, "dispatch_sourced": None,
                 "successful_dispatch_sourced": None, "schedule_sourced": None,
                 "failed_dispatch_runs": [], "last_dispatch": None,
                 "last_schedule": None},
        "sender": {"workflow": rp.FTE_SENDER_WORKFLOW, "runs_in_window": None,
                   "failed_runs": [], "last_run": None},
        "contract": None,
        "state": "provenance_unavailable",
        "reasons": [],
        "action": "none",
        "issue": None,
        "unavailable_reason": None,
    }

    # This run's own contract verdict, when the receiver asserted one. It is the
    # only evidence a failing dispatch can produce about itself: the run is still
    # in flight, so the runs API reports conclusion=null for it.
    if args.contract_json and os.path.exists(args.contract_json):
        try:
            with open(args.contract_json, encoding="utf-8") as handle:
                verdict = json.load(handle)
            state["contract"] = {
                "path": args.contract_json,
                "ok": verdict.get("ok"),
                "event_name": verdict.get("event_name"),
                "source_commit": verdict.get("source_commit"),
                "failures": verdict.get("failures") or [],
            }
        except (OSError, ValueError) as exc:
            state["contract"] = {"path": args.contract_json, "ok": False,
                                 "failures": ["cannot read this run's contract verdict: %s" % exc]}

    try:
        if args.runs_json:
            runs = rp.list_runs_from_fixture(args.runs_json, since)
        else:
            runs = rp.list_runs(repo, rp.SYNC_WORKFLOW, since, token=token,
                                timeout=args.timeout)
    except rp.ApiUnavailable as exc:
        state["unavailable_reason"] = "sync runs: %s" % exc
        return state
    runs = rp.window_filter(runs, since, as_of)

    try:
        if args.fte_json:
            changes = rp.list_fte_changes_from_fixture(args.fte_json, since)
        else:
            changes = rp.list_fte_changes(since, token=token, timeout=args.timeout)
        changes = rp.window_filter(changes, since, as_of, key="committed_at")
        state["fte"]["changes_in_window"] = len(changes)
        state["fte"]["last_change"] = changes[0] if changes else None
        state["fte"]["changes"] = changes[:10]
    except rp.ApiUnavailable as exc:
        state["unavailable_reason"] = "fte commits: %s" % exc
        return state

    # The run this step lives in is the newest evidence there is, and the runs
    # API cannot report it: it is still in flight (conclusion=null). Its own job
    # status can, so a dispatch run that got all the way here pages/clears on what
    # it just did instead of on whatever the previous run happened to leave behind.
    if args.event_name == rp.DISPATCH and args.this_run_status in ("success", "failure"):
        mine = {
            "id": args.this_run_id or "this-run",
            "event": rp.DISPATCH,
            "source": "dispatch",
            "conclusion": args.this_run_status,
            "status": "completed",
            "created_at": rp.iso(as_of),
            "head_sha": None,
            "html_url": args.run_url,
            "run_attempt": None,
            "this_run": True,
        }
        runs = [mine] + [r for r in runs if str(r.get("id")) != str(mine["id"])]
    state["this_run"] = {"id": args.this_run_id, "event": args.event_name,
                        "status": args.this_run_status,
                        "counted_as_evidence": bool(args.event_name == rp.DISPATCH
                                                    and args.this_run_status in ("success", "failure"))}

    counts, failed, last = rp.summarise(runs)
    dispatch_runs = [r for r in runs if r["source"] == "dispatch"]
    failed_dispatch = [r for r in dispatch_runs if r.get("conclusion") == "failure"]
    state["sync"].update({
        "runs_in_window": len(runs),
        "dispatch_sourced": len(dispatch_runs),
        "successful_dispatch_sourced": len([r for r in dispatch_runs
                                            if r.get("conclusion") == "success"]),
        "schedule_sourced": counts["schedule"],
        "failed_dispatch_runs": failed_dispatch,
        "last_dispatch": last.get("dispatch"),
        "last_schedule": last.get("schedule"),
    })

    sender_runs = []
    failed_sender = []
    try:
        if args.sender_runs_json:
            sender_runs = rp.list_sender_runs_from_fixture(args.sender_runs_json, since)
        else:
            sender_runs = rp.list_runs(args.fte_repo, rp.FTE_SENDER_WORKFLOW, since,
                                       token=token, timeout=args.timeout)
        sender_runs = rp.window_filter(sender_runs, since, as_of)
        failed_sender = [r for r in sender_runs if r.get("conclusion") == "failure"]
        state["sender"]["runs_in_window"] = len(sender_runs)
        state["sender"]["failed_runs"] = failed_sender
        state["sender"]["last_run"] = sender_runs[0] if sender_runs else None
    except rp.ApiUnavailable as exc:
        # The sender's history is a second opinion, not the measurement: its
        # absence must not turn "no dispatch arrived" into "unknown".
        state["sender"]["unavailable_reason"] = str(exc)
        failed_sender = []
        sender_runs = []

    grace_cutoff = as_of - datetime.timedelta(minutes=args.grace_minutes)
    countable = [c for c in changes
                 if (rp.parse_iso(c.get("committed_at")) or as_of) <= grace_cutoff]
    state["fte"]["changes_outside_grace"] = len(countable)

    # Only COMPLETED runs may judge the path, and only the newest one on each
    # side. Two failure modes this avoids:
    #   * a run still in flight (always the case for the run this step lives in)
    #     has conclusion=null and must not be mistaken for success;
    #   * a failure followed by a success is history - paging on it would keep
    #     the issue open for the whole window after the path recovered, and a
    #     page that cannot clear itself is a page people mute.
    completed = [r for r in dispatch_runs
                 if r.get("conclusion") in ("success", "failure", "cancelled", "timed_out")]
    successful_dispatch = [r for r in completed if r.get("conclusion") == "success"]
    newest_completed = completed[0] if completed else None
    newest_sender = sender_runs[0] if sender_runs else None
    newest_sender_failed = bool(newest_sender and newest_sender.get("conclusion") == "failure")

    newest_change = countable[0] if countable else None
    dispatch_answered_change = bool(
        newest_change and any((r.get("created_at") or "") > (newest_change.get("committed_at") or "")
                              for r in successful_dispatch))

    if state["contract"] and state["contract"].get("ok") is False:
        # This run measured the contract itself and it failed: the payload field
        # was renamed, so the dispatch arrived but could not be trusted. The
        # failure is knowable NOW, which is why it pages NOW and not an hour later.
        state["state"] = "dispatch_failed"
        fatal = [failure for failure in (state["contract"].get("failures") or [])
                 if "not fatal" not in failure]
        state["reasons"].extend(
            "dispatch contract broken: %s" % failure
            for failure in (fatal or ["payload field missing"]))
    elif newest_completed and newest_completed.get("conclusion") == "failure":
        state["state"] = "dispatch_failed"
        state["reasons"].append(
            "the newest completed dispatch-sourced sync run FAILED (run #%s at %s); the "
            "failure is the current state of the fast path, not history"
            % (newest_completed.get("id"), newest_completed.get("created_at")))
    elif newest_sender_failed and not any(
            (r.get("created_at") or "") > (newest_sender.get("created_at") or "")
            for r in successful_dispatch):
        state["state"] = "dispatch_failed"
        state["reasons"].append(
            "the newest sender run of `%s` FAILED (run #%s at %s) and no dispatch-sourced "
            "sync succeeded afterwards - a revoked or mis-scoped PAT does not announce "
            "itself any other way"
            % (rp.FTE_SENDER_WORKFLOW, newest_sender.get("id"),
               newest_sender.get("created_at")))
    elif newest_change and not dispatch_answered_change:
        state["state"] = "dispatch_absent"
        state["reasons"].append(
            "the FTE registry changed %d time(s) in the last %gh (newest `%s` at %s) and no "
            "dispatch-sourced sync succeeded after that change"
            % (len(countable), args.window_hours,
               (newest_change.get("sha") or "?")[:12],
               newest_change.get("committed_at")))
    elif successful_dispatch:
        state["state"] = "dispatch_live"
        if failed_dispatch or failed_sender:
            state["reasons"].append(
                "%d earlier dispatch failure(s) in the window are history: the newest "
                "dispatch-sourced sync succeeded at %s"
                % (len(failed_dispatch) + len(failed_sender),
                   successful_dispatch[0].get("created_at")))
    else:
        state["state"] = "no_fte_change"
        state["reasons"].append(
            "no FTE registry change outside the %d-minute grace window, so no "
            "dispatch was owed" % args.grace_minutes)
    return state


def fingerprint(state):
    material = json.dumps({
        "state": state["state"],
        "window": state["window"]["since_utc"],
        "changes": [c.get("sha") for c in (state["fte"].get("changes") or [])],
        "failed_dispatch": [r.get("id") for r in state["sync"]["failed_dispatch_runs"]],
        "failed_sender": [r.get("id") for r in state["sender"]["failed_runs"]],
        "dispatch": state["sync"].get("successful_dispatch_sourced"),
    }, sort_keys=True)
    return hashlib.sha1(material.encode("utf-8")).hexdigest()[:12]


def issue_body(state, run_url):
    lines = ["<!-- registry-fastpath-watchdog -->",
             "## The registry fast path is not repairing the mirror",
             "",
             "The 6-hourly `schedule` is repairing `docs/kyt_preregistrations.json`, so "
             "every gate can be green while the `repository_dispatch` fast path is dead. "
             "This issue is the signal for that state; it is opened on absence, not on a "
             "red gate.",
             "",
             "| field | value |",
             "| --- | --- |",
             "| state | **%s** |" % state["state"],
             "| window | last %sh (since `%s`) |"
             % (state["window"]["hours"], state["window"]["since_utc"]),
             "| evaluated at | `%s` |" % state["as_of_utc"],
             "| sync runs in window | %s (dispatch %s, of which successful %s; schedule %s) |"
             % (state["sync"]["runs_in_window"], state["sync"]["dispatch_sourced"],
                state["sync"]["successful_dispatch_sourced"], state["sync"]["schedule_sourced"]),
             "| last dispatch sync | `%s` |"
             % ((state["sync"]["last_dispatch"] or {}).get("created_at") or "never"),
             "| last schedule sync | `%s` |"
             % ((state["sync"]["last_schedule"] or {}).get("created_at") or "never"),
             "| FTE registry changes in window | %s |" % state["fte"]["changes_in_window"],
             "| newest FTE change | `%s` at `%s` |"
             % (((state["fte"]["last_change"] or {}).get("sha") or "?")[:12],
                (state["fte"]["last_change"] or {}).get("committed_at") or "n/a"),
             "| sender runs in window | %s |" % state["sender"]["runs_in_window"],
             "| this run's dispatch contract | %s |"
             % ("not asserted (not a dispatch run)" if not state.get("contract")
                else ("**BROKEN**" if state["contract"].get("ok") is False else "ok")),
             ]
    if run_url:
        lines.append("| reported by run | %s |" % run_url)
    lines.append("")
    lines.append("### Why this fired")
    lines.append("")
    for reason in state["reasons"] or ["(no reason recorded)"]:
        lines.append("- %s" % reason)
    lines.append("")
    lines.append("### What to check")
    lines.append("")
    lines.append("1. `GH_PAT` in `eltonaguiar/findtorontoevents_antigravity.ca`: rotated, "
                 "revoked or mis-scoped? Its expiry and owner are recorded in "
                 "`docs/secret_rotation_registry.json` there.")
    lines.append("2. The sender run: `dispatch-registry-changed.yml` on the FTE repo, and "
                 "the `client_payload.source_commit` field it posts.")
    lines.append("3. The receiver assertion: a `repository_dispatch` without "
                 "`client_payload.source_commit` fails the sync job loudly.")
    lines.append("")
    lines.append("This issue closes itself the next time a dispatch-sourced sync succeeds.")
    return "\n".join(lines)


def sync_issue(state, args, token, repo, run_url, dry_run):
    """Open/comment/close the sticky issue. Returns the action taken."""
    if args.issue_mode == "none":
        state["action"] = "skipped (--issue-mode none)"
        return state["action"]
    if not token:
        state["action"] = "skipped (no token)"
        return state["action"]
    base = "%s/repos/%s/issues" % (rp.API, repo)
    open_issues = []
    try:
        for page in (1, 2, 3):
            batch = rp.api_get("%s?state=open&per_page=100&page=%d" % (base, page),
                               token=token, timeout=args.timeout)
            if not batch:
                break
            open_issues.extend(batch)
    except rp.ApiUnavailable as exc:
        state["action"] = "issue API unavailable: %s" % exc
        return state["action"]
    tracked = [issue for issue in open_issues
               if "pull_request" not in issue
               and str(issue.get("title") or "").startswith(ISSUE_PREFIX)]
    state["issue"] = {"open": [{"number": i.get("number"), "title": i.get("title")}
                               for i in tracked]}

    body = issue_body(state, run_url)
    stamp = "<!-- fingerprint: %s -->" % fingerprint(state)

    if state["state"] in BROKEN:
        if tracked:
            issue = tracked[0]
            comments = rp.api_get("%s/%s/comments?per_page=100" % (base, issue["number"]),
                                  token=token, timeout=args.timeout) or []
            last = comments[-1].get("body") if comments else ""
            if last and fingerprint(state) in last:
                state["action"] = "issue #%s already carries this evidence" % issue["number"]
                return state["action"]
            if dry_run:
                state["action"] = "would comment on #%s" % issue["number"]
                return state["action"]
            rp.api_request("POST", "%s/%s/comments" % (base, issue["number"]),
                           {"body": body + "\n" + stamp}, token=token,
                           timeout=args.timeout)
            state["action"] = "commented on issue #%s" % issue["number"]
            return state["action"]
        if dry_run:
            state["action"] = "would open the sticky issue"
            return state["action"]
        created = rp.api_request("POST", base, {"title": ISSUE_TITLE,
                                                "body": body + "\n" + stamp},
                                 token=token, timeout=args.timeout)
        state["issue"]["opened"] = created.get("number")
        state["action"] = "opened issue #%s" % created.get("number")
        return state["action"]

    # Healthy: close a stale page, but only when the page's own condition is
    # measurably gone (a dispatch succeeded). `provenance_unavailable` never
    # reaches here, so an API hiccup cannot close a page it cannot disprove.
    for issue in tracked:
        if dry_run:
            state["action"] = "would close issue #%s" % issue["number"]
            return state["action"]
        rp.api_request("POST", "%s/%s/comments" % (base, issue["number"]),
                       {"body": "Closing: a dispatch-sourced sync succeeded at `%s` "
                                "(state `%s`).\n<!-- fingerprint: %s -->"
                                % ((state["sync"]["last_dispatch"] or {}).get("created_at"),
                                   state["state"], fingerprint(state))},
                       token=token, timeout=args.timeout)
        rp.api_request("PATCH", "%s/%s" % (base, issue["number"]),
                       {"state": "closed", "state_reason": "completed"},
                       token=token, timeout=args.timeout)
        state["action"] = "closed issue #%s" % issue["number"]
        return state["action"]
    state["action"] = "no open page to clear"
    return state["action"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--window-hours", type=float, default=12.0)
    parser.add_argument("--grace-minutes", type=int, default=20,
                        help="ignore FTE changes younger than this (a dispatch is in flight)")
    parser.add_argument("--as-of", default=None,
                        help="evaluate as if now were this UTC instant (replay)")
    parser.add_argument("--fte-repo", default=rp.FTE_REPO)
    parser.add_argument("--fte-path", default=rp.FTE_PATH)
    parser.add_argument("--token", default=None)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--json", dest="json_out")
    parser.add_argument("--step-summary", default=None)
    parser.add_argument("--issue-mode", choices=("sticky", "none"), default="sticky")
    parser.add_argument("--run-url", default=None,
                        help="link to the run reporting this (default: built from GITHUB_*)")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the issue action without touching the issue tracker")
    parser.add_argument("--print", dest="print_json", action="store_true")
    parser.add_argument("--runs-json", default=None)
    parser.add_argument("--fte-json", default=None)
    parser.add_argument("--sender-runs-json", default=None)
    parser.add_argument("--event-name", default=os.environ.get("GITHUB_EVENT_NAME"),
                        help="this run's event (default $GITHUB_EVENT_NAME)")
    parser.add_argument("--this-run-id", default=os.environ.get("GITHUB_RUN_ID"))
    parser.add_argument("--this-run-status", default=os.environ.get("THIS_RUN_STATUS"),
                        help="this job's own status (${{ job.status }}): the run cannot "
                             "see itself in the runs API, so it is told")
    parser.add_argument("--contract-json", default=None,
                        help="this run's tools/registry_dispatch_contract.py verdict, when it ran")
    args = parser.parse_args(argv)

    as_of = rp.parse_iso(args.as_of) if args.as_of else rp.utcnow()
    since = as_of - datetime.timedelta(hours=args.window_hours)
    token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    repo = args.repo or os.environ.get("GITHUB_REPOSITORY")
    if not repo and not args.runs_json:
        parser.error("--repo (or $GITHUB_REPOSITORY) is required unless --runs-json is given")

    run_url = args.run_url
    if not run_url and os.environ.get("GITHUB_RUN_ID"):
        run_url = "%s/%s/actions/runs/%s" % (os.environ.get("GITHUB_SERVER_URL",
                                                            "https://github.com"),
                                             os.environ.get("GITHUB_REPOSITORY"),
                                             os.environ.get("GITHUB_RUN_ID"))

    state = measure(args, as_of, since, token, repo)
    if state["state"] != "provenance_unavailable":
        try:
            sync_issue(state, args, token, repo, run_url, args.dry_run)
        except rp.ApiUnavailable as exc:
            state["action"] = "issue API failed: %s" % exc
            state.setdefault("reasons", []).append(
                "could not page: the issue tracker rejected the write (%s)" % exc)

    if args.json_out:
        directory = os.path.dirname(os.path.abspath(args.json_out))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(state, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    if args.print_json:
        print(json.dumps(state, indent=2))

    lines = ["### Registry fast path watchdog", "",
             "| field | value |", "| --- | --- |",
             "| state | **%s** |" % state["state"],
             "| window | last %sh (since `%s`) |"
             % (state["window"]["hours"], state["window"]["since_utc"]),
             "| dispatch-sourced syncs | %s (%s successful) |"
             % (state["sync"]["dispatch_sourced"], state["sync"]["successful_dispatch_sourced"]),
             "| FTE registry changes | %s |" % state["fte"]["changes_in_window"],
             "| dispatch contract | %s |"
             % ("not asserted" if not state.get("contract")
                else ("**BROKEN**" if state["contract"].get("ok") is False else "ok")),
             "| page | %s |" % state["action"]]
    for reason in state["reasons"]:
        lines.append("- %s" % reason)
    body = "\n".join(lines)
    print(body)
    if args.step_summary:
        with open(args.step_summary, "a", encoding="utf-8") as handle:
            handle.write("\n" + body + "\n")

    if state["state"] == "provenance_unavailable":
        print("::warning::fast-path watchdog is UNKNOWN - %s"
              % state["unavailable_reason"])
        return 0
    if state["state"] in BROKEN:
        print("::error::registry fast path is BROKEN (%s): %s"
              % (state["state"], "; ".join(state["reasons"])))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
