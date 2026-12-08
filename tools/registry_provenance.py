#!/usr/bin/env python3
"""Shared measurement of WHICH path repaired the registry mirror.

`docs/kyt_preregistrations.json` is repaired by two paths: a
`repository_dispatch` from the FTE repo (the fast path) and a 6-hourly
`schedule` (the net). Before the sender existed the net was the fast path and a
stale mirror reddened `hardening gates`, so drift announced itself. With both
paths live the net repairs the mirror within six hours and every gate stays
green, which makes the fast path's death *less* observable than the drift it
replaced: a fresh mirror plus zero dispatches looks exactly like a healthy
system.

These primitives read the two facts that can tell those apart:

  * the `event` of every `registry-sync` run in a window (dispatch vs schedule)
  * the commits that touched the FTE registry in the same window

Both are read from the public GitHub API, so a reader needs no credential of
its own and the receiver does not need access to the sender's secrets. Every
call is bounded and raises `ApiUnavailable` rather than returning an empty list:
"no runs" and "could not ask" must never be the same answer, because the whole
defect is a silence that reads as health.
"""
from __future__ import annotations

import datetime
import json
import urllib.error
import urllib.request

API = "https://api.github.com"
FTE_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
FTE_PATH = "docs/strategy_hub/kyt_preregistrations.json"
FTE_SENDER_WORKFLOW = "dispatch-registry-changed.yml"
SYNC_WORKFLOW = "registry-sync.yml"

DISPATCH = "repository_dispatch"
SCHEDULE = "schedule"
MANUAL = "workflow_dispatch"

USER_AGENT = "hermes-registry-fastpath"


class ApiUnavailable(RuntimeError):
    """The API did not answer. Distinct from 'the answer was an empty list'."""


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def iso(moment):
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text):
    if not text:
        return None
    text = text.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    value = datetime.datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc)


def classify_event(event):
    """Map a workflow run's `event` onto the path that caused it.

    Anything unlisted is 'other' and is counted separately: a new trigger that
    silently joined the dispatch bucket would inflate the fast-path count.
    """
    if event == DISPATCH:
        return "dispatch"
    if event == SCHEDULE:
        return "schedule"
    if event == MANUAL:
        return "manual"
    return "other"


def api_get(url, token=None, timeout=45):
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": USER_AGENT,
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # noqa: PERF203 - one status, one message
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001 - the status is the message
            pass
        raise ApiUnavailable("HTTP %s from %s: %s" % (exc.code, url, body.strip()))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ApiUnavailable("cannot read %s: %s" % (url, exc))


def api_request(method, url, payload=None, token=None, timeout=45):
    """POST/PATCH for the sticky issue. A write that fails must be loud."""
    if not token:
        raise ApiUnavailable("cannot %s %s without a token" % (method, url))
    data = None
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": USER_AGENT,
               "X-GitHub-Api-Version": "2022-11-28",
               "Authorization": "Bearer " + token}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001
            pass
        raise ApiUnavailable("%s %s -> HTTP %s: %s" % (method, url, exc.code, body.strip()))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ApiUnavailable("%s %s -> %s" % (method, url, exc))


def _compact_run(run):
    return {
        "id": run.get("id"),
        "event": run.get("event"),
        "source": classify_event(run.get("event")),
        "conclusion": run.get("conclusion"),
        "status": run.get("status"),
        "created_at": run.get("created_at"),
        "head_sha": run.get("head_sha"),
        "html_url": run.get("html_url"),
        "run_attempt": run.get("run_attempt"),
    }


def list_runs(repo, workflow, since, token=None, timeout=45, max_pages=3):
    """Every run of `workflow` created at/after `since`, newest first.

    Paged and filtered here rather than with the API's `created=>=` filter: the
    count this feeds is published as evidence, so the window it was computed
    over has to be the same window the reader sees.
    """
    runs = []
    for page in range(1, max_pages + 1):
        url = ("%s/repos/%s/actions/workflows/%s/runs?per_page=100&page=%d"
               % (API, repo, workflow, page))
        payload = api_get(url, token=token, timeout=timeout)
        batch = payload.get("workflow_runs") or []
        if not batch:
            break
        oldest = None
        for run in batch:
            created = parse_iso(run.get("created_at"))
            if created is None:
                continue
            oldest = created if oldest is None else min(oldest, created)
            if created >= since:
                runs.append(_compact_run(run))
        if oldest is not None and oldest < since:
            break
    runs.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return runs


def _normalise_changes(payload, since=None):
    if not isinstance(payload, list):
        raise ApiUnavailable("unexpected commits payload: %r" % (type(payload).__name__,))
    changes = []
    for entry in payload:
        commit = entry.get("commit") or {}
        committer = (commit.get("committer") or {}).get("date")
        author = (commit.get("author") or {}).get("date")
        when = committer or author
        if since is not None:
            parsed = parse_iso(when)
            if parsed is None or parsed < since:
                continue
        message = commit.get("message") or ""
        changes.append({
            "sha": entry.get("sha"),
            "committed_at": when,
            "message": message.splitlines()[0][:160] if message else None,
            "html_url": entry.get("html_url"),
        })
    changes.sort(key=lambda c: c.get("committed_at") or "", reverse=True)
    return changes


def list_fte_changes(since, token=None, timeout=45, per_page=100):
    """Commits that touched the FTE registry at/after `since`, newest first."""
    url = ("%s/repos/%s/commits?path=%s&since=%s&per_page=%d"
           % (API, FTE_REPO, FTE_PATH, iso(since), per_page))
    return _normalise_changes(api_get(url, token=token, timeout=timeout), since)


def newest_fte_change(token=None, timeout=45):
    url = ("%s/repos/%s/commits?path=%s&per_page=1" % (API, FTE_REPO, FTE_PATH))
    payload = api_get(url, token=token, timeout=timeout)
    if not isinstance(payload, list) or not payload:
        return None
    entry = payload[0]
    commit = entry.get("commit") or {}
    return {
        "sha": entry.get("sha"),
        "committed_at": ((commit.get("committer") or {}).get("date")
                         or (commit.get("author") or {}).get("date")),
        "message": (commit.get("message") or "").splitlines()[0][:160] if commit.get("message") else None,
        "html_url": entry.get("html_url"),
    }


def window_filter(items, since, until, key="created_at"):
    """Keep only items whose `key` timestamp falls inside [since, until].

    `--as-of` replays a decision at a past instant. Without the upper bound the
    replay would see runs that had not happened yet - it would "prove" the fast
    path was alive at 06:00 by reading the dispatch that landed at 06:39, which
    is the exact class of hindsight this tool exists to avoid.
    """
    kept = []
    for item in items:
        when = parse_iso(item.get(key))
        if when is None or when < since or when > until:
            continue
        kept.append(item)
    return kept


def summarise(runs):
    counts = {"dispatch": 0, "schedule": 0, "manual": 0, "other": 0}
    failed = {"dispatch": 0, "schedule": 0, "manual": 0, "other": 0}
    last = {}
    for run in runs:
        source = run.get("source") or classify_event(run.get("event"))
        counts[source] = counts.get(source, 0) + 1
        if run.get("conclusion") == "failure":
            failed[source] = failed.get(source, 0) + 1
        if source not in last:
            last[source] = run
    return counts, failed, last


def load_fixture(path):
    """A saved API response, for tests and for replaying a measured window."""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def list_runs_from_fixture(path, since):
    """`list_runs` over a saved response, applying the same window filter."""
    payload = load_fixture(path)
    batch = (payload.get("workflow_runs") if isinstance(payload, dict) else payload) or []
    runs = []
    for run in batch:
        created = parse_iso(run.get("created_at"))
        if created is None or created < since:
            continue
        runs.append(_compact_run(run))
    runs.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return runs


def list_fte_changes_from_fixture(path, since):
    return _normalise_changes(load_fixture(path), since)


def list_sender_runs_from_fixture(path, since):
    return list_runs_from_fixture(path, since)
