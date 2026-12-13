#!/usr/bin/env python3
"""Invariants for the forward paper ledger: idempotency, frozen model window, pre-registration."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

try:
    import pandas as pd  # noqa: F401
    HAVE = True
except Exception:
    HAVE = False

if not HAVE:
    print("SKIP: pandas/numpy unavailable")
    sys.exit(0)

if not os.path.isdir(os.environ.get("EDGE_DATA", r"C:/Users/zerou/diag/edge/data")):
    print("SKIP: panel data not present on this machine")
    sys.exit(0)

from tools import risk_product_ledger as rp  # noqa: E402

tmp = tempfile.mkdtemp()
rp.LEDGER = os.path.join(tmp, "ledger.jsonl")
rp.REGISTRY = os.path.join(tmp, "spec.json")

failures = []


def check(name, fn):
    try:
        fn()
        print("PASS", name)
    except AssertionError as e:
        failures.append(name)
        print("FAIL", name, e)


def t_one_mark_per_date():
    rp.append_mark()
    rp.append_mark()
    rp.append_mark()
    rows = [json.loads(l) for l in open(rp.LEDGER, encoding="utf-8") if l.strip()]
    assert len(rows) == 1, "expected exactly one row after three appends, got %d" % len(rows)
    assert rows[0]["asof"], "row must carry an asof date"


def t_claim_is_preregistered():
    spec = json.load(open(rp.REGISTRY, encoding="utf-8"))
    assert "drawdown" in spec["claim"].lower()
    assert "beats buy-and-hold" not in spec["claim"].lower(), "the claim must not be superiority"
    assert spec["variants"] == ["hold", "rsi_vol"], spec["variants"]
    assert spec["forward_bar_z"] == 2.5
    assert "promotion_rule" in spec and "kill_rule" in spec


def t_model_window_is_frozen():
    row = json.loads(open(rp.LEDGER, encoding="utf-8").readline())
    assert row["model_fit_window"] == "..2019-12-31", row["model_fit_window"]
    assert len(row["code"]) == 12


def t_marks_are_bounded():
    row = json.loads(open(rp.LEDGER, encoding="utf-8").readline())
    for m in row["marks"]:
        assert 0.0 <= m["hold_weight"] <= 1.0
        assert 0.0 <= m["rsi_vol_weight"] <= 1.0, m
        assert m["pred_vol_ann"] > 0


check("exactly one mark per date (idempotent append)", t_one_mark_per_date)
check("claim is a drawdown/return trade, not superiority", t_claim_is_preregistered)
check("vol model window is frozen at IS end", t_model_window_is_frozen)
check("exposure weights are bounded", t_marks_are_bounded)

print("%d/%d checks passed" % (4 - len(failures), 4))
sys.exit(1 if failures else 0)
