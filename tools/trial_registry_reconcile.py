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

import json
import os

#: The committed rounds snapshot, relative to the repo root.
SNAPSHOT_REL = os.path.join("data", "edge_rounds", "results.jsonl")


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
