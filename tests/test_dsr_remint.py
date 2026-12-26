#!/usr/bin/env python3
"""Acceptance cases for the evidence.dsr re-mint.

The defect being pinned: the hub publishes a deflated Sharpe per row, and a
restatement that republishes ``net_pct`` (cost basis, gap-through-stop fills,
ledger merge) used to leave the old DSR in place. The published number was then
a measurement of a ledger the file no longer carried: 14 of 224 rows on
2026-12-07.

Cases
  A formula        -- the mint matches the hub convention (population moments,
                      SR0 = bracket(N)/sqrt(n)) and reproduces the shipped rows
  B restatement    -- a repriced ledger is detected, re-minting repairs it, and a
                      second pass is a no-op (idempotent)
  C provenance     -- the previous value and the reason are stamped on the row
  D annotation     -- the non-cost stale cause is appended to status_source once
  E wiring         -- the cost-restatement writer calls the same mint before it
                      writes the hub, because that writer is what broke it

Runs standalone (python tests/test_dsr_remint.py) and under pytest.
"""
from __future__ import annotations

import copy
import inspect
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import dsr_mint  # noqa: E402
import remint_hub_dsr  # noqa: E402
import cost_basis_restatement as cost_tool  # noqa: E402


def _row(nets, rid="SYNTH", trials=237, status_source="computed from ledger"):
    return {
        "id": rid,
        "status": "OBSERVE",
        "status_source": status_source,
        "evidence": {
            "n": len(nets),
            "mean_net_pct": round(sum(nets) / len(nets), 4),
            "t": 1.0,
            "pf": 1.1,
            "dsr_trials": trials,
            "trades": [{"net_pct": v} for v in nets],
        },
    }


def _nets(n=120, step=0.05):
    # Deterministic, non-degenerate, positive mean: DSR > 0.5 and stable.
    return [((i * 37) % 101 - 50) * step / 50.0 for i in range(n)]


def test_formula_reproduces_the_hub_convention():
    """A: population moments and sr0 = bracket(N)/sqrt(n), as the hub mints."""
    nets = _nets(240)
    got = dsr_mint.deflated_sharpe(nets, 237)
    assert got["n_trials"] == 237
    assert abs(got["sr0"] - dsr_mint.bracket(237) / (len(nets) ** 0.5)) < 1e-15
    # Recomputing the same series is deterministic and the sr0 depends only on
    # (n, N), not on the returns: a re-mint must never move the hurdle.
    got2 = dsr_mint.deflated_sharpe(nets, 237)
    assert got == got2

    hub = cost_tool.load_hub()
    audit = dsr_mint.audit_payload(hub)
    assert audit["residual_rows"] == 0, audit["residual"][:5]
    assert audit["sr0_mismatches"] == [], audit["sr0_mismatches"][:5]
    # The count tracks the hub of record (225 rows publish a DSR - the same set
    # as the upstream hub). The invariants that matter are residual_rows and
    # sr0_mismatches above; this pin only catches a silent change in how many
    # rows publish one.
    assert audit["rows_with_published_dsr"] == 225


def test_restatement_is_detected_and_repaired():
    """B: repricing net_pct invalidates the DSR; a re-mint repairs it exactly."""
    nets = _nets(180)
    row = _row(nets)
    minted = dsr_mint.mint_row(row)
    assert minted["changed"] and row["evidence"]["dsr"] == minted["after"]["dsr"]

    payload = {"strategies": [row]}
    assert dsr_mint.audit_payload(payload)["residual_rows"] == 0

    # A cost restatement charges 10 bps more on every trade.
    for t in row["evidence"]["trades"]:
        t["net_pct"] = t["net_pct"] - 0.10
    assert dsr_mint.audit_payload(payload)["residual_rows"] == 1

    res = dsr_mint.remint_payload(payload, reason="unit test cost restatement")
    assert len(res["changed"]) == 1
    expected = dsr_mint.deflated_sharpe([t["net_pct"] for t in row["evidence"]["trades"]], 237)
    assert row["evidence"]["dsr"] == round(expected["dsr"], 4)
    assert dsr_mint.audit_payload(payload)["residual_rows"] == 0

    # Idempotent: the same ledger produces no change a second time.
    again = dsr_mint.remint_payload(payload, reason="unit test cost restatement")
    assert again["changed"] == []


def test_provenance_is_stamped_on_the_changed_row():
    """C: the previous value and the reason survive beside the new number."""
    row = _row(_nets(60))
    dsr_mint.mint_row(row)
    old = row["evidence"]["dsr"]
    for t in row["evidence"]["trades"]:
        t["net_pct"] = t["net_pct"] - 0.25
    dsr_mint.remint_payload({"strategies": [row]}, reason="gap-through-stop fill restatement")
    stamp = row["evidence"]["dsr_remint"]
    assert stamp["previous_dsr"] == old
    assert stamp["reason"] == "gap-through-stop fill restatement"
    assert stamp["n"] == 60 and stamp["n_trials"] == 237
    assert stamp["at"].endswith("Z")


def test_annotation_is_named_once():
    """D: a stale cause that is not cost is written into status_source once."""
    row = _row(_nets(30), rid="HERMES-N04")
    payload = {"strategies": [row]}
    note = ("DSR re-minted after the gap-through-stop fill restatement, not cost")
    assert dsr_mint.annotate_status_source(payload, {"HERMES-N04": note}) == ["HERMES-N04"]
    assert note in row["status_source"]
    assert dsr_mint.annotate_status_source(payload, {"HERMES-N04": note}) == []
    assert row["status_source"].count(note) == 1


def test_cost_writer_calls_the_same_mint():
    """E: the writer that republishes net_pct invokes the mint before writing."""
    assert cost_tool._remint_dsr_payload is dsr_mint.remint_payload
    src = inspect.getsource(cost_tool.apply)
    assert "_remint_dsr_payload(" in src
    assert src.index("_remint_dsr_payload(") < src.index("_write_atomic(")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all dsr re-mint tests passed")
