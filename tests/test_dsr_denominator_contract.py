#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acceptance tests for tools/dsr_denominator_contract.py (both directions).

The gate exists because the hub's published per-row DSR is minted at the board's
own variant count while the promotion gate binds N=110 AND N=296. It must FAIL on a
row that publishes a passing headline DSR beside a failing N=296 gate value AND
PASS once that row discloses the gate value - a one-directional check would pass
every wave.
"""
import os
import random
import statistics  # noqa: F401  (documented sd normalisation)
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import dsr_mint  # noqa: E402
import dsr_denominator_contract as C  # noqa: E402


def _nets_near_hurdle():
    """Deterministic per-trade returns whose DSR straddles 0.95 between N=237 and N=296.

    Measured with these constants: dsr@237 = 0.950202, dsr@296 = 0.942862 - the same
    shape as the two rows this gate was written for (KYT-04 / HEN-TAC-CRY-VOLBRK:
    0.9519 at the 237 headline, 0.9422 at the binding N=296).
    """
    rnd = random.Random(20261208)
    base = [rnd.gauss(0.0, 1.0) for _ in range(157)]
    sd = (sum(b * b for b in base) / len(base)) ** 0.5
    nets = [0.2876 + (b / sd) for b in base]
    d237 = C._dsr_at(nets, 237)
    d296 = C._dsr_at(nets, 296)
    assert d237 is not None and d296 is not None
    assert d237 >= 0.95 > d296, (d237, d296)
    return nets, d237, d296


def _row(nets, dsr, status="OBSERVE", gate=None):
    ev = {"dsr": round(dsr, 4), "dsr_trials": 237,
          "trades": [{"net_pct": v} for v in nets]}
    if gate is not None:
        ev["dsr_gate"] = gate
    return {"id": "SYN", "status": status, "evidence": ev, "status_source": "test"}


def _hub(row):
    return {"strategies": [row], "generated_at": "test"}


def test_undisclosed_headline_pass_is_a_violation():
    nets, d237, d296 = _nets_near_hurdle()
    assert d237 >= 0.95 > d296
    rec, viol, block = C.evaluate(_hub(_row(nets, d237)), "synthetic.json")
    assert rec["verdict"] == "FAIL"
    assert block and block[0]["disclosed"] is False
    assert any("no dsr_gate disclosure" in v for v in viol), viol


def test_disclosed_row_passes():
    nets, d237, d296 = _nets_near_hurdle()
    gate = {"n": 296, "dsr": round(d296, 6), "passes": False, "hurdle": 0.95}
    rec, viol, block = C.evaluate(_hub(_row(nets, d237, gate=gate)), "synthetic.json")
    assert rec["verdict"] == "PASS", viol
    assert block[0]["disclosed"] is True


def test_gated_status_below_binding_n_fails():
    nets, d237, d296 = _nets_near_hurdle()
    gate = {"n": 296, "dsr": round(d296, 6), "passes": False, "hurdle": 0.95}
    row = _row(nets, d237, status="CANDIDATE", gate=gate)
    rec, viol, _ = C.evaluate(_hub(row), "synthetic.json")
    assert rec["verdict"] == "FAIL"
    assert any("binding N=296" in v for v in viol), viol


def test_republished_dsr_that_does_not_reproduce_fails():
    nets, d237, d296 = _nets_near_hurdle()
    row = _row(nets, 0.10)          # published number the ledger contradicts
    rec, viol, _ = C.evaluate(_hub(row), "synthetic.json")
    assert any("do not reproduce" in v for v in viol), viol


def test_survivor_counts_are_reported_per_denominator():
    nets, d237, d296 = _nets_near_hurdle()
    rec, _, _ = C.evaluate(_hub(_row(nets, d237)), "synthetic.json")
    counts = rec["survivor_counts"]
    assert counts["237"] == 1 and counts["296"] == 0, counts
