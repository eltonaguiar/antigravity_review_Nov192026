#!/usr/bin/env python3
"""Single source of truth for the trial-count reconciliation.

Two published surfaces ask the same question -- does the registry summary's declared trial
total equal what the committed rounds snapshot actually contains?

  * ``check_T5()`` in tools/verify_action_plan.py (the CI gate), and
  * ``condition_breakdown()`` in tools/gate_render.py (the per-row display breakdown).

Both call :func:`reconcile` here, so the gate path and the display path cannot drift. The
comparison reads only committed files (the summary plus ``data/edge_rounds/results.jsonl``),
so any reader -- and CI -- reproduces it from the checkout. No live ledger is consulted.

Presence is a DIFFERENT question and must never be published as reconciliation:
``{"n_enumerated": 1, "trials_reported": 999999}`` declares both keys and reconciles nothing.
:func:`present` answers presence; :func:`reconcile` answers reconciliation.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess

#: The committed rounds snapshot, relative to the repo root.
SNAPSHOT_REL = os.path.join("data", "edge_rounds", "results.jsonl")

#: The summary that records the snapshot's digest, relative to the repo root.
SUMMARY_REL = os.path.join("docs", "trial_registry_summary.json")


def snapshot_sums(path):
    """(sum of trials_total, distinct (round_id, family) pairs, row count) for a results.jsonl."""
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return (sum(int(r.get("trials_total") or 0) for r in rows),
            len({(r.get("round_id"), r.get("family")) for r in rows}),
            len(rows))


def present(registry):
    """Both trial counts are DECLARED (existence only). This is not a reconciliation claim."""
    registry = registry or {}
    return bool(registry.get("n_enumerated")) and bool(registry.get("trials_reported"))


def git_blob(repo_root, rel=SNAPSHOT_REL):
    """The bytes git stores for ``rel`` (index blob first, else HEAD's). None when unnamed.

    The digest can never come from the working file: ``core.autocrlf`` checks the blob out as
    CRLF on a Windows host while the committed bytes are LF, which is how the summary came to
    record f934f2c7... for a blob that hashes 7211dfdb.... The blob is the only host-independent
    answer, and it is also exactly what a fresh Linux clone hashes.
    """
    rel = rel.replace(os.sep, "/")
    for ref in (":" + rel, "HEAD:" + rel):
        try:
            p = subprocess.run(["git", "-C", repo_root, "cat-file", "blob", ref],
                               capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        if p.returncode == 0:
            return p.stdout
    return None


def digest_matches(summary, repo_root, snapshot_path):
    """Does the summary's recorded digest name the bytes the repository commits?

    Returns ``(ok, basis)``. A missing digest, a missing snapshot, or a repository that cannot
    name the blob is NOT verified: the claim is about committed bytes, and only those bytes can
    substantiate it. Fail closed rather than pass on an unread input.
    """
    summary = summary or {}
    want = str((summary.get("inputs") or {}).get("results_sha256") or "")
    rel = os.path.relpath(snapshot_path, repo_root).replace(os.sep, "/")
    blob = git_blob(repo_root, rel)
    if blob is None:
        if not snapshot_path or not os.path.exists(snapshot_path):
            return False, "committed rounds snapshot missing: %s" % rel
        # No git here: the LF-normalised file is the best available copy of the blob bytes.
        with open(snapshot_path, "rb") as fh:
            blob = fh.read().replace(b"\r\n", b"\n")
        basis = "working file (git cannot name the blob; LF-normalised)"
    else:
        basis = "blob %s" % rel
    got = hashlib.sha256(blob).hexdigest()
    if not want:
        return False, "%s records no inputs.results_sha256" % SUMMARY_REL.replace(os.sep, "/")
    if want != got:
        return False, ("inputs.results_sha256=%s but %s hashes %s: the summary cites bytes no "
                       "clone reproduces; re-run tools/build_trial_registry.py (never hand-edit "
                       "the digest)" % (want[:12], basis, got[:12]))
    return True, "sha256(%s)=%s matches the recorded digest" % (basis, got[:12])


def reconcile(summary, snapshot_path):
    """Compare a registry summary against the committed snapshot.

    Returns ``(ok, basis, sums)``. ``ok`` is True only when BOTH declared counts equal the
    snapshot's recomputed sums; a missing or unreadable snapshot is NOT reconciled (the
    comparison cannot be made, so the claim is false). ``sums`` is the snapshot's
    ``(trials, pairs, rows)`` tuple, or None when the snapshot is missing.
    """
    summary = summary or {}
    if not snapshot_path or not os.path.exists(snapshot_path):
        return False, "committed rounds snapshot missing: %s" % (snapshot_path or "<unset>"), None
    try:
        want_trials, want_pairs, want_rows = snapshot_sums(snapshot_path)
    except Exception as exc:  # unreadable/corrupt snapshot is not a reconciliation
        return False, "committed rounds snapshot unreadable: %s (%s)" % (snapshot_path, exc), None
    got_trials = summary.get("trials_reported")
    got_pairs = summary.get("family_rounds")
    sums = (want_trials, want_pairs, want_rows)
    if got_trials != want_trials:
        return False, ("trials_reported=%r but the committed snapshot sums to %d"
                       % (got_trials, want_trials)), sums
    if got_pairs != want_pairs:
        return False, ("family_rounds=%r but the committed snapshot has %d (round_id, family) pairs"
                       % (got_pairs, want_pairs)), sums
    return True, ("trials_reported=%d family_rounds=%d match the committed snapshot (%d rows)"
                  % (want_trials, want_pairs, want_rows)), sums
