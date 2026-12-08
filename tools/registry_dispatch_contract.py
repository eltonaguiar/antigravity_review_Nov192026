#!/usr/bin/env python3
"""Pin the cross-repo dispatch contract: `client_payload.source_commit`.

Two repositories agree on one field by inspection only. The sender
(`eltonaguiar/findtorontoevents_antigravity.ca` `.github/workflows/dispatch-registry-changed.yml`)
posts

    {"event_type": "fte-registry-changed",
     "client_payload": {"source_commit": "<40 hex>", "source_repo": "<owner/name>"}}

and this repository's `registry-sync.yml` reads
`${{ github.event.client_payload.source_commit }}` only to print it. If either
side renames the field, GitHub accepts the dispatch, the job runs, the mirror is
repointed from the source of record, and the summary says "FTE dispatch says its
registry moved to: " with nothing after it. Nothing fails, nothing is paged, and
the fast path is silently back to being a 6-hourly net.

This assertion runs before anything else in a `repository_dispatch` run and
fails closed:

    python tools/registry_dispatch_contract.py \
        --event-name "$GITHUB_EVENT_NAME" \
        --source-commit "$DISPATCH_SOURCE_COMMIT" \
        --source-repo "$DISPATCH_SOURCE_REPO" \
        --json diag/registry_dispatch_contract.json

The field must be present, non-empty and shaped like a git object id. A
`schedule`/`workflow_dispatch` run owes no payload and passes.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys

SCHEMA = "registry-dispatch-contract/v1"
EVENT = "repository_dispatch"
SHA = re.compile(r"^[0-9a-f]{7,40}$")


def check(event_name, source_commit, source_repo):
    """Return the verdict dict. `ok` is the only field the exit code reads."""
    commit = (source_commit or "").strip()
    repo = (source_repo or "").strip()
    required = event_name == EVENT
    verdict = {
        "schema": SCHEMA,
        "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                                 .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event_name": event_name,
        "payload_required": required,
        "source_commit_present": bool(commit),
        "source_commit_shape": "git-object-id" if commit and SHA.match(commit)
                               else ("not-a-git-object-id" if commit else "absent"),
        "source_commit": commit or None,
        "source_commit_length": len(commit),
        "source_repo": repo or None,
        "ok": True,
        "failures": [],
    }
    if not required:
        return verdict
    if not commit:
        verdict["ok"] = False
        verdict["failures"].append(
            "event=%s but client_payload.source_commit is missing or empty" % EVENT)
    elif not SHA.match(commit):
        verdict["ok"] = False
        verdict["failures"].append(
            "client_payload.source_commit is not a git object id: %r" % commit[:64])
    if not repo:
        verdict["failures"].append(
            "client_payload.source_repo is missing or empty (recorded, not fatal)")
    return verdict


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event-name", default=os.environ.get("GITHUB_EVENT_NAME"),
                        help="this run's event (default $GITHUB_EVENT_NAME)")
    parser.add_argument("--source-commit", default=None,
                        help="client_payload.source_commit as received")
    parser.add_argument("--source-repo", default=None,
                        help="client_payload.source_repo as received")
    parser.add_argument("--json", dest="json_out")
    parser.add_argument("--step-summary", default=None)
    args = parser.parse_args(argv)

    verdict = check(args.event_name, args.source_commit, args.source_repo)
    if args.json_out:
        directory = os.path.dirname(os.path.abspath(args.json_out))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(verdict, handle, indent=2, ensure_ascii=False)
            handle.write("\n")

    line = ("dispatch contract: event=%s source_commit=%s (%s) source_repo=%s -> %s"
            % (verdict["event_name"], verdict["source_commit_present"],
               verdict["source_commit_shape"], verdict["source_repo"] or "absent",
               "OK" if verdict["ok"] else "BROKEN"))
    print(line)
    if args.step_summary:
        with open(args.step_summary, "a", encoding="utf-8") as handle:
            handle.write("- %s\n" % line)
    if not verdict["ok"]:
        print("::error::cross-repo dispatch contract broken: %s - the sender "
              "(eltonaguiar/findtorontoevents_antigravity.ca "
              ".github/workflows/dispatch-registry-changed.yml) and this receiver "
              "disagree on the payload field; the mirror would still repair from the "
              "source of record, so this is the only place the rename can fail loudly"
              % "; ".join(verdict["failures"]))
        return 1
    if verdict["payload_required"]:
        print("::notice::dispatch payload pinned to source_commit %s"
              % verdict["source_commit"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
