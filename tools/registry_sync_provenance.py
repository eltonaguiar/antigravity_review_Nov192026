#!/usr/bin/env python3
"""Publish WHICH path repaired the mirror, per run and as a rolling count.

The `registry-sync` job has two triggers and they mean different things:
`repository_dispatch` is the fast path (FTE changed the registry and told us
within seconds), `schedule` is the 6-hourly net, `workflow_dispatch` is a human.
Before this tool the run summary named the trigger string and stopped there, so
"the mirror is fresh" said nothing about whether the fast path still works: the
net repairs any mirror within six hours and every gate stays green.

What it publishes, into the run summary and into the artifact:

  * this run classified as dispatch-sourced / schedule-sourced / manual / other
  * a rolling count of each path over the window (default 7 days), read from the
    runs API at publish time - not from a cached field that could go stale
  * the newest run of each path, so a dead path shows as an age and not a zero
  * how many times the FTE registry actually changed in the window, because
    "no dispatches" only means "broken" when there was something to dispatch

Verdicts, in the artifact's `verdict` field:

    dispatch_live           a dispatch-sourced sync exists in the window
    no_fte_change           no FTE registry change in the window; nothing owed
    dispatch_absent         FTE changed and NO dispatch-sourced sync happened
    provenance_unavailable  the runs or commits API did not answer

`dispatch_absent` is the state the card is about, and it is a *green-gate*
state: the mirror is fine, the fast path is dead. This tool reports it; the
watchdog (`tools/registry_fastpath_watchdog.py`) opens the sticky issue.

Exit codes: 0 on everything it could measure (reporting is not a gate), 2 when
`--strict` is set and the fast path is either absent or unmeasurable.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import registry_provenance as rp  # noqa: E402

SCHEMA = "registry-sync-provenance/v1"


def build(args):
    as_of = rp.parse_iso(args.as_of) if args.as_of else rp.utcnow()
    since = as_of - datetime.timedelta(days=args.window_days)
    token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    repo = args.repo or os.environ.get("GITHUB_REPOSITORY")

    artifact = {
        "schema": SCHEMA,
        "generated_utc": rp.iso(rp.utcnow()),
        "as_of_utc": rp.iso(as_of),
        "window": {"days": args.window_days, "since_utc": rp.iso(since),
                   "until_utc": rp.iso(as_of)},
        "repository": repo,
        "workflow": args.workflow,
        "current_run": {
            "id": args.run_id or os.environ.get("GITHUB_RUN_ID"),
            "event": args.event_name or os.environ.get("GITHUB_EVENT_NAME"),
        },
        "counts": {"dispatch_sourced": None, "schedule_sourced": None,
                   "manual_sourced": None, "other": None, "total": None},
        "failed": {"dispatch_sourced": None, "schedule_sourced": None,
                   "manual_sourced": None, "other": None},
        "last": {},
        "runs": [],
        "fte": {"repo": args.fte_repo, "path": args.fte_path,
                "changes_in_window": None, "last_change": None},
        "verdict": "provenance_unavailable",
        "unavailable_reason": None,
    }

    current_event = artifact["current_run"]["event"]
    current_source = rp.classify_event(current_event) if current_event else "other"
    artifact["current_run"]["source"] = current_source
    artifact["current_run"]["is_dispatch_sourced"] = current_source == "dispatch"
    artifact["current_run"]["is_schedule_sourced"] = current_source == "schedule"
    artifact["current_run"]["is_manual_sourced"] = current_source == "manual"

    try:
        if args.runs_json:
            runs = rp.list_runs_from_fixture(args.runs_json, since)
        else:
            runs = rp.list_runs(repo, args.workflow, since, token=token,
                                timeout=args.timeout)
        runs = rp.window_filter(runs, since, as_of)
        artifact["runs"] = runs
        counts, failed, last = rp.summarise(runs)
        artifact["counts"] = {
            "dispatch_sourced": counts["dispatch"],
            "schedule_sourced": counts["schedule"],
            "manual_sourced": counts["manual"],
            "other": counts["other"],
            "total": len(runs),
        }
        artifact["failed"] = {
            "dispatch_sourced": failed["dispatch"],
            "schedule_sourced": failed["schedule"],
            "manual_sourced": failed["manual"],
            "other": failed["other"],
        }
        artifact["last"] = {key: value for key, value in last.items()}
    except rp.ApiUnavailable as exc:
        artifact["unavailable_reason"] = "sync runs: %s" % exc
        return artifact

    try:
        if args.fte_json:
            changes = rp.window_filter(
                rp.list_fte_changes_from_fixture(args.fte_json, since),
                since, as_of, key="committed_at")
            artifact["fte"]["last_change"] = changes[0] if changes else None
        else:
            changes = rp.window_filter(
                rp.list_fte_changes(since, token=token, timeout=args.timeout),
                since, as_of, key="committed_at")
            artifact["fte"]["last_change"] = (changes[0] if changes else None)
        artifact["fte"]["changes_in_window"] = len(changes)
        artifact["fte"]["changes"] = changes[:10]
    except rp.ApiUnavailable as exc:
        artifact["unavailable_reason"] = "fte commits: %s" % exc
        return artifact

    dispatch_runs = artifact["counts"]["dispatch_sourced"] or 0
    if dispatch_runs:
        artifact["verdict"] = "dispatch_live"
    elif changes:
        artifact["verdict"] = "dispatch_absent"
    else:
        artifact["verdict"] = "no_fte_change"
    return artifact


def markdown(artifact):
    lines = []
    lines.append("### Which path repaired the mirror")
    lines.append("")
    lines.append("| path | runs in last %sd | last run |" % artifact["window"]["days"])
    lines.append("| --- | --- | --- |")
    labels = {"dispatch_sourced": ("dispatch", "dispatch (`repository_dispatch`, fast path)"),
              "schedule_sourced": ("schedule", "schedule (`schedule`, 6h net)"),
              "manual_sourced": ("manual", "manual (`workflow_dispatch`)" )}
    counts = artifact["counts"]
    last = artifact.get("last") or {}
    for key, (source, label) in labels.items():
        newest = last.get(source) or {}
        stamp = ("`%s` %s" % (newest.get("created_at"), newest.get("conclusion") or "in flight")
                 if newest else "never")
        lines.append("| %s | %s | %s |" % (label, counts.get(key), stamp))
    if counts.get("other"):
        newest = last.get("other") or {}
        lines.append("| other triggers | %s | `%s` |"
                     % (counts["other"], newest.get("event")))
    failed = artifact.get("failed") or {}
    # A rolling count that hides failures reads as "the fast path ran N times",
    # which is exactly the confusion this block exists to end.
    if any(failed.get(key) for key in ("dispatch_sourced", "schedule_sourced", "manual_sourced")):
        lines.append("| failed runs (dispatch / schedule / manual) | %s / %s / %s | %s |"
                     % (failed.get("dispatch_sourced"), failed.get("schedule_sourced"),
                        failed.get("manual_sourced"), "**a failed dispatch is a page**"))
    lines.append("")
    current = artifact["current_run"]
    lines.append("- this run: `%s` -> **%s-sourced**"
                 % (current.get("event") or "unknown", current.get("source")))
    fte = artifact.get("fte") or {}
    newest_change = fte.get("last_change") or {}
    lines.append("- FTE registry changes in window: **%s** (newest `%s` at `%s`)"
                 % (fte.get("changes_in_window"),
                    (newest_change.get("sha") or "?")[:12],
                    newest_change.get("committed_at") or "n/a"))
    lines.append("- verdict: **%s**" % artifact["verdict"])
    if artifact.get("unavailable_reason"):
        lines.append("- unavailable: %s" % artifact["unavailable_reason"])
    if artifact["verdict"] == "dispatch_absent":
        lines.append("")
        lines.append("> The FTE registry changed in this window and no `repository_dispatch` "
                     "sync happened. The mirror is fresh only because the 6-hourly net repaired "
                     "it, so every gate is green while the fast path is dead. The watchdog owns "
                     "the page.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"),
                        help="repository whose registry-sync runs are counted")
    parser.add_argument("--workflow", default=rp.SYNC_WORKFLOW)
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--event-name", default=os.environ.get("GITHUB_EVENT_NAME"),
                        help="this run's event (default $GITHUB_EVENT_NAME)")
    parser.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID"))
    parser.add_argument("--as-of", default=None,
                        help="evaluate as if now were this UTC instant (replay)")
    parser.add_argument("--fte-repo", default=rp.FTE_REPO)
    parser.add_argument("--fte-path", default=rp.FTE_PATH)
    parser.add_argument("--token", default=None,
                        help="API token (default $GITHUB_TOKEN/$GH_TOKEN)")
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--json", dest="json_out", help="write the artifact here")
    parser.add_argument("--step-summary", default=None,
                        help="append the human summary to this file ($GITHUB_STEP_SUMMARY)")
    parser.add_argument("--print", dest="print_json", action="store_true",
                        help="print the artifact to stdout")
    parser.add_argument("--strict", action="store_true",
                        help="exit 2 when the fast path is absent or unmeasurable")
    parser.add_argument("--runs-json", default=None,
                        help="offline: a saved workflow-runs response (tests/replay)")
    parser.add_argument("--fte-json", default=None,
                        help="offline: a saved commits response (tests/replay)")
    args = parser.parse_args(argv)

    if not args.repo and not args.runs_json:
        parser.error("--repo (or $GITHUB_REPOSITORY) is required unless --runs-json is given")

    artifact = build(args)

    if args.json_out:
        directory = os.path.dirname(os.path.abspath(args.json_out))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(artifact, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    if args.print_json:
        print(json.dumps(artifact, indent=2))
    body = markdown(artifact)
    print(body)
    if args.step_summary:
        with open(args.step_summary, "a", encoding="utf-8") as handle:
            handle.write("\n" + body + "\n")
    if artifact["verdict"] == "provenance_unavailable":
        print("::warning::registry provenance is UNKNOWN - %s" % artifact["unavailable_reason"])
    return 2 if (args.strict and artifact["verdict"] in ("dispatch_absent",
                                                         "provenance_unavailable")) else 0


if __name__ == "__main__":
    sys.exit(main())
