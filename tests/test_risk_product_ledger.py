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
    # Fresh 2026-12-28 snapshot: GLD, SLV and USO all pass the >400-row filter and are marked gate_on.
    assert sorted(m["symbol"] for m in row["marks"]) == ["GLD", "SLV", "USO"], row["marks"]


def t_weights_are_bounded():
    for slot in rp.SLOTS:
        if rp.SLOTS[slot].get("model") in ("xsmom", "funding_carry", "sweep2"):
            continue
        row = json.loads(open(rp.SLOTS[slot]["ledger"], encoding="utf-8").readline())
        cap = row["params"]["cap"]
        for m in row["marks"]:
            n = len(row["marks"])
            assert 0.0 <= m["hold_weight"] <= 1.0
            assert 0.0 <= m["sized_weight"] <= cap / n + 1e-6, (slot, m, cap, n)
            assert m["pred_vol_ann"] > 0


def t_etf_xsmom_slot_marks_top8():
    rp.append_mark("etf_xsmom")
    spec = json.load(open(rp.SLOTS["etf_xsmom"]["spec"], encoding="utf-8"))
    assert spec["vol_model"] == "xsmom" and spec["params"]["k"] == 8, spec
    for other in ("commodity", "commodity_trail20", "futures"):
        assert rp.SLOTS["etf_xsmom"]["ledger"] != rp.SLOTS[other]["ledger"]
        assert rp.SLOTS["etf_xsmom"]["spec"] != rp.SLOTS[other]["spec"]
    row = json.loads(open(rp.SLOTS["etf_xsmom"]["ledger"], encoding="utf-8").readline())
    assert row["asset_class"] == "EQUITY_ETF"
    assert len(row["marks"]) == 25, len(row["marks"])
    picks = [m for m in row["marks"] if m["gate_on"]]
    assert len(picks) == 8, len(picks)
    assert abs(sum(m["sized_weight"] for m in row["marks"]) - 1.0) < 1e-6
    assert abs(sum(m["hold_weight"] for m in row["marks"]) - 1.0) < 1e-6
    # top-k by trailing return: smallest picked signal must exceed largest unpicked signal
    assert min(m["trail252_ret"] for m in picks) > max(m["trail252_ret"] for m in row["marks"]
                                                        if not m["gate_on"])
    rp.append_mark("etf_xsmom")   # idempotent
    n = sum(1 for _ in open(rp.SLOTS["etf_xsmom"]["ledger"], encoding="utf-8") if _.strip())
    assert n == 1, n


def t_etf_sweep2_slot_marks_top3():
    rp.append_mark("etf_sweep2")
    spec = json.load(open(rp.SLOTS["etf_sweep2"]["spec"], encoding="utf-8"))
    assert spec["vol_model"] == "sweep2" and spec["params"]["topn"] == 3, spec
    assert spec["params"]["cost_bps_rt"] == 8.0 and spec["params"]["hold_days"] == 42
    for other in ("etf_xsmom", "commodity", "futures"):
        assert rp.SLOTS["etf_sweep2"]["ledger"] != rp.SLOTS[other]["ledger"]
        assert rp.SLOTS["etf_sweep2"]["spec"] != rp.SLOTS[other]["spec"]
    row = json.loads(open(rp.SLOTS["etf_sweep2"]["ledger"], encoding="utf-8").readline())
    assert row["asset_class"] == "EQUITY_ETF"
    picks = [m for m in row["marks"] if m["gate_on"]]
    assert len(picks) == 3, len(picks)
    assert abs(sum(m["sized_weight"] for m in row["marks"]) - 1.0) < 1e-6
    assert abs(sum(m["hold_weight"] for m in row["marks"]) - 1.0) < 1e-6
    # PIT top-3: every pick's momentum beats every eligible non-pick's
    assert min(m["momentum_231d"] for m in picks) > max(
        m["momentum_231d"] for m in row["marks"] if m["eligible"] and not m["gate_on"])
    rp.append_mark("etf_sweep2")   # idempotent
    assert sum(1 for _ in open(rp.SLOTS["etf_sweep2"]["ledger"], encoding="utf-8")) == 1


def t_slot4_weekly_columns():
    rp.append_mark("etf_xsmom")
    w = rp.weekly_columns("etf_xsmom")
    assert w["n_marks"] >= 1 and w["asof"], w
    for col in rp.WEEKLY_COLUMNS:
        assert col in w["columns"], col
    se = w["columns"]["sector_exposure_top8"]
    assert se["top_sector"] == "Energy" and se["top_sector_pct"] == 37.5, se
    assert se["by_sector"]["Energy"]["n"] == 3 and set(se["by_sector"]["Energy"]["symbols"]) == {"USO", "XLE", "XOP"}
    assert se["flagged"] is True and "ENERGY 3/8 = 37.5%" in w["promote_kill_status"]
    sig = w["columns"]["bottom5_random8_sign"]
    assert sig["n_draws"] == 10000 and 0.0 <= sig["p_random8_ge_top8"] <= 1.0
    assert sig["bottom5_sign_reversed"] is False and sig["top8_mean_trail252_pct"] > sig["bottom5_mean_trail252_pct"]
    assert "no CI yet" in w["columns"]["excess_vs_hold_ci95"] and w["n_marks"] == 1
    assert "0.137" in w["columns"]["dsr_on_excess_hold"] and "0.051" in w["columns"]["dsr_on_excess_spy"]
    spec = json.load(open(os.path.join(ROOT, "docs", "risk_product_spec_etf_xsmom.json"), encoding="utf-8"))
    assert "weekly_columns" in spec and len(spec["weekly_columns"]["sector_map"]) == 25


check("slots 4 weekly columns: sector flag 3/8 energy 37.5%, random-8 null, n=1 CI note", t_slot4_weekly_columns)
check("exactly one mark per date (idempotent append)", t_one_mark_per_date)
check("claim is a drawdown/return trade, not superiority", t_claim_is_a_trade_not_superiority)
check("vol model window is frozen at IS end", t_model_window_is_frozen)
check("slots are isolated (new claim cannot edit old registration)", t_slots_do_not_share_files)
check("trail20 slot is separate, parameter-free and bounded", t_trail20_slot_is_separate_and_param_free)
check("exposure weights are bounded by the registered cap", t_weights_are_bounded)
check("etf_xsmom slot marks top-8 of the frozen 25 and is isolated", t_etf_xsmom_slot_marks_top8)
check("etf_sweep2 slot marks top-3 of the PIT panel and is isolated", t_etf_sweep2_slot_marks_top3)

print("%d checks, %d failed" % (9, len(failures)))
sys.exit(1 if failures else 0)
