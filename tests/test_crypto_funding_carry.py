#!/usr/bin/env python3
"""Deterministic unit checks for the funding-carry return plumbing (no market data needed)."""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.crypto_funding_carry import run_config  # noqa: E402

failures = []


def check(name, fn):
    try:
        fn()
        print("PASS", name)
    except AssertionError as e:
        failures.append(name)
        print("FAIL", name, e)


idx = pd.date_range("2022-01-03", "2022-06-30", freq="B")
cols = [f"S{i}" for i in range(12)]


def flat_panel():
    F = pd.DataFrame(0.0001, index=idx, columns=cols)   # +1bp per day funding
    S = pd.DataFrame(100.0, index=idx, columns=cols)
    P = pd.DataFrame(100.0, index=idx, columns=cols)
    rf = pd.Series(0.0, index=idx)
    return F, S, P, rf


def t_short_perp_receives_positive_funding():
    F, S, P, rf = flat_panel()
    net, w = run_config({"name": "c1", "kind": "always", "freq": "monthly"}, F, S, P, rf, cost=0.0)
    assert abs(w.sum(axis=1).iloc[-1] - 1.0) < 1e-9, "always-on must be fully allocated"
    assert abs(net.iloc[-1] - 0.0001) < 1e-9, net.iloc[-1]
    assert abs(net.mean() - 0.0001) < 5e-6, net.mean()


def t_negative_funding_costs_money():
    F, S, P, rf = flat_panel()
    F[:] = -0.0001
    net, _ = run_config({"name": "c1", "kind": "always", "freq": "monthly"}, F, S, P, rf, cost=0.0)
    assert abs(net.iloc[-1] + 0.0001) < 1e-9, net.iloc[-1]


def t_basis_gain_is_paid_by_perp_leg():
    F, S, P, rf = flat_panel()
    F[:] = 0.0
    P.iloc[1:] = 99.0          # perp drops 100 -> 99 on day 1, flat afterwards; spot stays 100
    net, _ = run_config({"name": "c1", "kind": "always", "freq": "monthly"}, F, S, P, rf, cost=0.0)
    assert abs(net.iloc[1] - 0.01) < 1e-9, net.iloc[1]


def t_topk_puts_weight_on_high_funding():
    F, S, P, rf = flat_panel()
    F["S3"] = 0.001
    net, w = run_config({"name": "top1", "kind": "topk", "k": 1, "freq": "monthly"}, F, S, P, rf, cost=0.0)
    assert w.iloc[-1]["S3"] == 1.0 and w.iloc[-1].sum() == 1.0, w.iloc[-1]
    assert abs(net.iloc[-1] - 0.001) < 1e-9, net.iloc[-1]


def t_costs_are_charged_on_turnover():
    F, S, P, rf = flat_panel()
    net0, w = run_config({"name": "c1", "kind": "always", "freq": "monthly"}, F, S, P, rf, cost=0.0)
    net1, _ = run_config({"name": "c1", "kind": "always", "freq": "monthly"}, F, S, P, rf, cost=15e-4)
    diff = (net0 - net1)
    assert abs(diff.iloc[0]) < 1e-12, "no cost on the very first day with zero weights"
    assert abs(diff.iloc[1] - 15e-4) < 1e-9, diff.iloc[1]   # entry: 15 bps on turnover 1
    assert abs(diff.iloc[-1]) < 1e-12, "no turnover, no cost"


def main():
    check("short perp receives positive funding", t_short_perp_receives_positive_funding)
    check("negative funding costs the short perp", t_negative_funding_costs_money)
    check("delta-neutral basis gain lands in the P&L", t_basis_gain_is_paid_by_perp_leg)
    check("top-k selects the highest-funding symbol", t_topk_puts_weight_on_high_funding)
    check("cost is charged on turnover only", t_costs_are_charged_on_turnover)
    print("%d checks, %d failed" % (5, len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
