#!/usr/bin/env python3
"""Invariants for the slot-based forward ledger: idempotency, frozen model, pre-registration,
and slot isolation (a new claim must never edit an existing registration)."""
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
for slot in rp.SLOTS:
    rp.SLOTS[slot]["ledger"] = os.path.join(tmp, "%s.jsonl" % slot)
    rp.SLOTS[slot]["spec"] = os.path.join(tmp, "%s_spec.json" % slot)

failures = []


def check(name, fn):
    try:
        fn()
        print("PASS", name)
    except AssertionError as e:
        failures.append(name)
        print("FAIL", name, e)


def t_one_mark_per_date():
    for _ in range(3):
        rp.append_mark("futures")
    rows = [json.loads(l) for l in open(rp.SLOTS["futures"]["ledger"], encoding="utf-8") if l.strip()]
    assert len(rows) == 1, "expected exactly one row after three appends, got %d" % len(rows)
    assert rows[0]["asof"], "row must carry an asof date"


def t_claim_is_a_trade_not_superiority():
    rp.append_mark("commodity")
    spec = json.load(open(rp.SLOTS["commodity"]["spec"], encoding="utf-8"))
    assert "drawdown" in spec["claim"].lower()
    assert "beats buy-and-hold" not in spec["claim"].lower(), spec["claim"]
    assert spec["bar_z"] == 2.5
    assert "promotion_rule" in spec and "kill_rule" in spec
    assert spec["params"]["cap"] == 1.5 and spec["params"]["target_vol"] == 0.20


def t_model_window_is_frozen():
    row = json.loads(open(rp.SLOTS["futures"]["ledger"], encoding="utf-8").readline())
    assert row["model_fit_window"] == "..2019-12-31", row["model_fit_window"]
    assert len(row["code"]) == 12


def t_slots_do_not_share_files():
    assert rp.SLOTS["futures"]["ledger"] != rp.SLOTS["commodity"]["ledger"]
    assert rp.SLOTS["futures"]["spec"] != rp.SLOTS["commodity"]["spec"]
    f = json.loads(open(rp.SLOTS["futures"]["ledger"], encoding="utf-8").readline())
    c = json.loads(open(rp.SLOTS["commodity"]["ledger"], encoding="utf-8").readline())
    assert f["asset_class"] == "FUTURES" and c["asset_class"] == "COMMODITY"
    assert f["claim"] != c["claim"], "slots must register different claims"


def t_trail20_slot_is_separate_and_param_free():
    rp.append_mark("commodity_trail20")
    spec = json.load(open(rp.SLOTS["commodity_trail20"]["spec"], encoding="utf-8"))
    assert spec["vol_model"] == "trail20", spec
    assert spec["params"]["cap"] == 1.5 and spec["params"]["target_vol"] == 0.20
    assert rp.SLOTS["commodity_trail20"]["ledger"] != rp.SLOTS["commodity"]["ledger"]
    assert rp.SLOTS["commodity_trail20"]["spec"] != rp.SLOTS["commodity"]["spec"]
    c2 = json.loads(open(rp.SLOTS["commodity"]["ledger"], encoding="utf-8").readline())
    assert "trailing" not in c2["claim"].lower(), "slot 2 registration must stay untouched"
    row = json.loads(open(rp.SLOTS["commodity_trail20"]["ledger"], encoding="utf-8").readline())
    assert row["vol_model"] == "trail20" and row["model_fit_window"] == "..2019-12-31"
    assert len(row["marks"]) == 2


def t_weights_are_bounded():
    for slot in rp.SLOTS:
        row = json.loads(open(rp.SLOTS[slot]["ledger"], encoding="utf-8").readline())
        cap = row["params"]["cap"]
        for m in row["marks"]:
            n = len(row["marks"])
            assert 0.0 <= m["hold_weight"] <= 1.0
            assert 0.0 <= m["sized_weight"] <= cap / n + 1e-6, (slot, m, cap, n)
            assert m["pred_vol_ann"] > 0


check("exactly one mark per date (idempotent append)", t_one_mark_per_date)
check("claim is a drawdown/return trade, not superiority", t_claim_is_a_trade_not_superiority)
check("vol model window is frozen at IS end", t_model_window_is_frozen)
check("slots are isolated (new claim cannot edit old registration)", t_slots_do_not_share_files)
check("trail20 slot is separate, parameter-free and bounded", t_trail20_slot_is_separate_and_param_free)
check("exposure weights are bounded by the registered cap", t_weights_are_bounded)

print("%d checks, %d failed" % (6, len(failures)))
sys.exit(1 if failures else 0)
