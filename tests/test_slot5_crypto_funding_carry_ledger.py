#!/usr/bin/env python3
"""Slot 5 (CRYPTO crypto_funding_carry) forward ledger invariants.

Standalone: needs only pandas/numpy + the in-repo Binance CSVs (no EDGE_DATA panels).
Checks the registered rule shape, the gate (trailing-30d mean funding > 0 -> carry), weight
bounds, one-mark-per-date idempotency and slot isolation.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

try:
    import pandas  # noqa: F401
    import numpy  # noqa: F401
except Exception:
    print("SKIP: pandas/numpy unavailable")
    sys.exit(0)

from tools import risk_product_ledger as rp  # noqa: E402

SLOT = "crypto_funding_carry"
failures = []


def check(name, fn):
    try:
        fn()
        print("PASS", name)
    except AssertionError as e:
        failures.append(name)
        print("FAIL", name, e)


def t_registered_slot_and_isolated():
    assert SLOT in rp.SLOTS, "slot missing from SLOTS"
    cfg = rp.SLOTS[SLOT]
    assert cfg["model"] == "funding_carry" and cfg["asset_class"] == "CRYPTO"
    assert cfg["universe"] == ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT"]
    assert cfg["lookback_days"] == 30 and cfg["fee_rt_bps"] == 20.0
    assert cfg["registered"] == "2026-12-15"
    for other in ("etf_xsmom", "futures", "commodity", "commodity_trail20"):
        assert cfg["ledger"] != rp.SLOTS[other]["ledger"]
        assert cfg["spec"] != rp.SLOTS[other]["spec"]


def t_marks_follow_the_frozen_gate():
    tmp = tempfile.mkdtemp()
    cfg = rp.SLOTS[SLOT]
    real_ledger, real_spec = cfg["ledger"], cfg["spec"]
    cfg["ledger"] = os.path.join(tmp, "slot5.jsonl")
    cfg["spec"] = os.path.join(tmp, "slot5_spec.json")
    try:
        for _ in range(3):
            rp.append_mark(SLOT)
        rows = [json.loads(l) for l in open(cfg["ledger"], encoding="utf-8") if l.strip()]
        assert len(rows) == 1, "expected one mark per asof date, got %d" % len(rows)
        row = rows[0]
        assert row["slot"] == SLOT and row["asset_class"] == "CRYPTO"
        assert row["vol_model"] == "funding_carry" and len(row["code"]) == 12
        assert row["model_fit_window"].startswith("n/a")
        assert row["params"] == {"universe": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT"],
                                 "lookback_days": 30, "fee_rt_bps": 20.0}
        marks = row["marks"]
        assert len(marks) == 4 and [m["symbol"] for m in marks] == cfg["universe"]
        for m in marks:
            assert m["gate_on"] == (m["funding_mean_30d"] > 0.0), m
            assert m["hold_weight"] == 0.25
            assert m["sized_weight"] == (0.25 if m["gate_on"] else 0.0), m
            assert m["funding_ann_pct"] == round(m["funding_mean_30d"] * 365.0 * 100.0, 2)
        assert sum(m["sized_weight"] for m in marks) <= 1.0 + 1e-9
        spec = json.load(open(cfg["spec"], encoding="utf-8"))
        assert spec["registered"] == "2026-12-15" and spec["vol_model"] == "funding_carry"
        assert "12 monthly marks" in spec["promotion_rule"]
        assert "12 months" in spec["kill_rule"]
        assert spec["params"]["fee_rt_bps"] == 20.0
    finally:
        cfg["ledger"], cfg["spec"] = real_ledger, real_spec


def main():
    check("slot 5 registered, frozen inputs and isolated ledger/spec files", t_registered_slot_and_isolated)
    check("slot 5 marks follow the funding gate, weights bounded, append idempotent", t_marks_follow_the_frozen_gate)
    print("%d checks, %d failed" % (2, len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
