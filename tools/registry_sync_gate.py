#!/usr/bin/env python3
"""Exit-code policy for the forward-registry sync gate.

`tools/registry_sync.py --check` already separates three outcomes:

    0  the source of record was read and the mirror matches it
    1  drift, or lost KYT-05R provenance - the moved fields are named
    2  the source of record could not be read; the tool refuses to report state

GitHub runs a `run: |` step under `bash -e`, so ANY non-zero exit aborts the
step: 2 (a foreign repo's transient 404) and 1 (our content disagreeing with
the record) both read as "step failed" and the distinction is discarded. The
step sits first so it cannot be hidden, which makes a network blip the step
that starves every later one.

This wrapper owns the policy instead of the shell:

    0 -> exit 0, continue (the source was read and matches)
    1 -> exit 1, DRIFT: fail closed, moved fields printed
    2 -> retry: 3 attempts total, 20 s then 60 s between them. If the source is
         still unreadable, exit 2 with a DISTINCT verdict and publish
         `registry_in_sync: null` - unknown is a third state, never `true`
         (nothing current was read) and never `false` (drift was not observed).
    * -> exit 3, GATE ERROR: the gate itself broke; never report drift that was
         not measured.

When the current ref is unreadable the last audit's `registry_fte_commit` is
tried once, so the log can say whether the mirror matches the last known
record. That comparison is labelled stale, recorded as evidence, and still
exits 2: a green run that measured nothing current is the defect this gate
exists to stop.

Usage:

    python tools/registry_sync_gate.py --json diag/registry_sync_gate.json
    python tools/prereg_forward_audit.py --require-sync    # still second

Offline / tests:

    python tools/registry_sync_gate.py --fte-registry /path/to/fte.json
    python tools/registry_sync_gate.py --attempts 1 --backoff 0
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECKER = os.path.join(HERE, "registry_sync.py")
DEFAULT_AUDIT = os.path.join(ROOT, "docs", "prereg_forward_audit.json")

FTE_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
FTE_PATH = "docs/strategy_hub/kyt_preregistrations.json"

EXIT_IN_SYNC = 0
EXIT_DRIFT = 1
EXIT_SOURCE_UNAVAILABLE = 2
EXIT_GATE_ERROR = 3

DEFAULT_ATTEMPTS = 3
DEFAULT_BACKOFF = (20, 60)


def _utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _emit(text=""):
    print(text)
    sys.stdout.flush()


def _run_checker(python, extra, timeout):
    """Run registry_sync.py --check once. A hang is treated as unavailable."""
    cmd = [python, CHECKER, "--check"] + list(extra)
    try:
        cp = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return cp.returncode, (cp.stdout or "") + (cp.stderr or "")
    except subprocess.TimeoutExpired:
        return EXIT_SOURCE_UNAVAILABLE, "ERROR: %s timed out after %ss" % (
            " ".join(cmd), timeout)
    except OSError as exc:
        # The interpreter or the tool could not be started: that is the gate
        # breaking, not evidence of drift.
        return EXIT_GATE_ERROR, "ERROR: cannot run %s: %s" % (" ".join(cmd), exc)


def _echo_log(text, emit):
    for line in (text or "").rstrip().splitlines():
        emit("  | " + line)


def run_with_retries(runner, attempts, backoff, sleeper, emit=_emit):
    """Run the check until it stops returning 2, or attempts run out.

    Returns (last_exit, last_output, history). Only exit 2 is retried: 1 is a
    measured disagreement and 0 is a measurement, neither can improve by
    waiting.
    """
    history = []
    exit_code, output = None, ""
    for index in range(attempts):
        exit_code, output = runner([])
        emit("gate attempt %d/%d: registry_sync.py --check exit %d"
             % (index + 1, attempts, exit_code))
        _echo_log(output, emit)
        item = {"attempt": index + 1, "exit": exit_code, "at": _utc()}
        history.append(item)
        if exit_code != EXIT_SOURCE_UNAVAILABLE:
            break
        if index + 1 < attempts:
            delay = backoff[min(index, len(backoff) - 1)]
            item["retry_after_seconds"] = delay
            emit("retry: source of record unavailable (exit 2, not drift); "
                 "attempt %d/%d in %ds" % (index + 2, attempts, delay))
            sleeper(delay)
    return exit_code, output, history


def verdict_for(exit_code):
    """Map the checker's exit code to a named verdict and the step's exit code."""
    if exit_code == EXIT_IN_SYNC:
        return "IN SYNC", EXIT_IN_SYNC
    if exit_code == EXIT_DRIFT:
        return "DRIFT", EXIT_DRIFT
    if exit_code == EXIT_SOURCE_UNAVAILABLE:
        return "SOURCE UNAVAILABLE", EXIT_SOURCE_UNAVAILABLE
    return "GATE ERROR", EXIT_GATE_ERROR


def published_state(verdict):
    """True/False only for states that were actually measured; None otherwise."""
    if verdict == "IN SYNC":
        return True
    if verdict == "DRIFT":
        return False
    return None


def last_good_commit(audit_path):
    """The commit the last measured audit compared against, and its timestamp."""
    try:
        with open(audit_path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None, None
    commit = doc.get("registry_fte_commit")
    if not isinstance(commit, str) or not commit.strip():
        return None, None
    return commit.strip(), doc.get("audited_at")


def pinned_comparison(runner, commit, audited_at, emit=_emit):
    """Compare against the last audit's commit when the current ref is unreadable.

    Stale but known beats unknown for diagnosis - it does NOT become the sync
    state: the caller still exits 2 and publishes null.
    """
    emit("pinned fallback: current ref unreadable; comparing against "
         "registry_fte_commit %s from the last audit (%s)" % (commit[:12], audited_at))
    emit("pinned fallback: STALE comparison - it is not the current sync state")
    exit_code, output = runner(["--fte-ref", commit])
    _echo_log(output, emit)
    at_pinned = {0: True, 1: False}.get(exit_code)
    emit("pinned comparison: %s at %s"
         % ("MATCH" if at_pinned else ("DIFFERS" if at_pinned is False else "UNREADABLE"),
            commit[:12]))
    return {"commit": commit, "audited_at": audited_at, "exit": exit_code,
            "in_sync_at_pinned_commit": at_pinned,
            "note": "stale comparison against the last audit's commit; not the current "
                    "sync state"}


def _first_error(output):
    for line in (output or "").splitlines():
        if line.startswith("ERROR:"):
            return line[len("ERROR:"):].strip()
    return None


def publish_unknown(audit_path, error, history, pinned, emit=_emit):
    """Set registry_in_sync to null in the audit artifact; keep the last measurement.

    The defect this replaces published `true` while the state was unknown. The
    mirror of that defect is publishing `false`: drift was not observed either.
    """
    if not audit_path:
        emit("state: no audit artifact configured - nothing published")
        return None
    if not os.path.exists(audit_path):
        emit("state: no audit artifact at %s - nothing published" % audit_path)
        return None
    try:
        with open(audit_path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        emit("state: cannot read %s (%s) - nothing published" % (audit_path, exc))
        return None

    # Preserve the last MEASURED value once. A second unavailable run must not
    # overwrite it with the null the first one wrote.
    if doc.get("registry_in_sync") is not None and "registry_last_measured_in_sync" not in doc:
        doc["registry_last_measured_in_sync"] = doc.get("registry_in_sync")
        doc["registry_last_measured_at"] = doc.get("audited_at")
        doc["registry_last_measured_fte_commit"] = doc.get("registry_fte_commit")
        doc["registry_last_measured_fte_sha256"] = doc.get("registry_fte_sha256")

    doc["registry_in_sync"] = None
    doc["registry_source_verdict"] = "SOURCE UNAVAILABLE"
    doc["registry_source_error"] = error
    doc["registry_source_unavailable_at"] = _utc()
    doc["registry_source_gate_attempts"] = history
    if pinned:
        doc["registry_pinned_comparison"] = pinned

    tmp = audit_path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, audit_path)
    emit("state: %s now publishes registry_in_sync=null (last measured %r at %s)"
         % (os.path.relpath(audit_path, ROOT).replace(os.sep, "/"),
            doc.get("registry_last_measured_in_sync"),
            doc.get("registry_last_measured_at")))
    return doc


def build_evidence(verdict, exit_code, history, pinned, error, attempts, backoff, ref):
    return {
        "schema": "registry-sync-gate/v1",
        "generated_utc": _utc(),
        "verdict": verdict,
        "exit_code": exit_code,
        "registry_in_sync": published_state(verdict),
        "policy": ("0=in sync, 1=drift (fail closed), 2=source unavailable after retries "
                   "(registry_in_sync null - unknown, never true or false), 3=gate error"),
        "attempts_allowed": attempts,
        "attempts": history,
        "backoff_seconds": list(backoff),
        "source_of_record": {"repo": FTE_REPO, "path": FTE_PATH, "ref": ref},
        "last_error": error,
        "pinned_comparison": pinned,
    }


def _parse_backoff(text):
    if text is None or not str(text).strip():
        return ()
    values = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        value = int(part)
        if value < 0:
            raise ValueError("backoff seconds must be >= 0: %r" % text)
        values.append(value)
    return tuple(values)


def main(argv=None, runner=None, sleeper=None, emit=_emit):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--attempts", type=int, default=DEFAULT_ATTEMPTS,
                    help="attempts including the first (default %d)" % DEFAULT_ATTEMPTS)
    ap.add_argument("--backoff", default="20,60",
                    help="comma-separated seconds between attempts (default 20,60)")
    ap.add_argument("--json", dest="json_out", help="write the gate evidence here")
    ap.add_argument("--audit", default=DEFAULT_AUDIT,
                    help="artifact whose registry_in_sync is set to null when the "
                         "source is unavailable (default docs/prereg_forward_audit.json)")
    ap.add_argument("--no-audit", action="store_true",
                    help="do not touch the audit artifact (offline / tests)")
    ap.add_argument("--no-pinned-fallback", action="store_true",
                    help="do not retry against the last audit's commit when the ref is down")
    ap.add_argument("--registry", default=None, help="mirror path passed to registry_sync.py")
    ap.add_argument("--fte-registry", default=None,
                    help="offline FTE copy passed to registry_sync.py (disables pinned fallback)")
    ap.add_argument("--fte-ref", default=None, help="FTE ref/branch/commit to read")
    ap.add_argument("--timeout", type=int, default=None, help="per-request timeout for registry_sync.py")
    ap.add_argument("--tool-timeout", type=int, default=300,
                    help="whole-check timeout; a hang counts as source unavailable")
    ap.add_argument("--python", default=None, help="interpreter for registry_sync.py (default: this one)")
    a = ap.parse_args(argv)

    attempts = max(1, a.attempts)
    try:
        backoff = _parse_backoff(a.backoff)
    except ValueError as exc:
        emit("ERROR: %s" % exc)
        return EXIT_GATE_ERROR

    extra = []
    if a.registry:
        extra += ["--registry", a.registry]
    if a.fte_registry:
        extra += ["--fte-registry", a.fte_registry]
    if a.fte_ref:
        extra += ["--fte-ref", a.fte_ref]
    if a.timeout is not None:
        extra += ["--timeout", str(a.timeout)]

    if runner is None:
        python = a.python or sys.executable
        runner = lambda more: _run_checker(python, extra + list(more), a.tool_timeout)
    if sleeper is None:
        sleeper = time.sleep

    ref = a.fte_ref or os.environ.get("FTE_REF") or "main"
    emit("registry sync gate: mirror %s vs %s %s"
         % ("docs/kyt_preregistrations.json", FTE_REPO, FTE_PATH))
    emit("policy: exit 0 in sync / 1 drift (fail closed) / 2 source unavailable "
         "(unknown, retried %dx at %ss)" % (attempts, ",".join(str(x) for x in backoff) or "0"))

    try:
        exit_code, output, history = run_with_retries(runner, attempts, backoff, sleeper, emit)
        verdict, gate_exit = verdict_for(exit_code)
        error, pinned = _first_error(output), None

        if gate_exit == EXIT_SOURCE_UNAVAILABLE:
            if a.no_pinned_fallback:
                emit("pinned fallback: disabled")
            elif a.fte_registry:
                emit("pinned fallback: skipped - an offline --fte-registry was supplied")
            else:
                commit, audited_at = last_good_commit(a.audit)
                if commit:
                    pinned = pinned_comparison(runner, commit, audited_at, emit)
                else:
                    emit("pinned fallback: no registry_fte_commit in the last audit")
            publish_unknown(None if a.no_audit else a.audit, error, history, pinned, emit)

        if a.json_out:
            path = a.json_out if os.path.isabs(a.json_out) else os.path.join(ROOT, a.json_out)
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(build_evidence(verdict, gate_exit, history, pinned, error,
                                         attempts, backoff, ref),
                          fh, indent=2, ensure_ascii=False)
                fh.write("\n")
    except Exception as exc:  # noqa: BLE001 - a broken gate is not a measured drift
        emit("ERROR: registry sync gate crashed: %r" % (exc,))
        emit("VERDICT: GATE ERROR - refusing to report a sync state it did not measure")
        return EXIT_GATE_ERROR

    if verdict == "IN SYNC":
        emit("VERDICT: IN SYNC - the mirror matches the source of record that was read")
    elif verdict == "DRIFT":
        emit("VERDICT: DRIFT - the mirror differs from the source of record; the moved "
             "fields are named above and this fails closed")
    elif verdict == "SOURCE UNAVAILABLE":
        emit("VERDICT: SOURCE UNAVAILABLE - the source of record was not read after %d "
             "attempt(s); registry_in_sync is null (unknown), NOT drift" % len(history))
    else:
        emit("VERDICT: GATE ERROR - registry_sync.py exited %r; refusing to report drift "
             "it did not measure" % (exit_code,))
    return gate_exit


if __name__ == "__main__":
    sys.exit(main())
