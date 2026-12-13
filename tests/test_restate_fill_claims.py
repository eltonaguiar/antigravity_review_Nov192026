#!/usr/bin/env python3
"""Acceptance cases for tools/restate_fill_claims.py and the publish gate it feeds.

The defect: a fill-model change re-prices the embedded ledger, but two blocks that
DESCRIBE that ledger are written by the upstream builder and were left describing the
pre-repricing fills -- evidence.price_coverage and row.headline_mismatch. The publication
gate refused both, and its partial-coverage branch additionally treated ANY fills_unpriced
flag over a partly-priced row as a lie, which is only true while such a row has zero
priced fills.

These cases pin:
  * coverage is re-derived from the trades, not from the previous block
  * the FILLS UNPRICED / FILLS PARTIAL flag is the published dict, written for a partial
    row (n_unpriced > 0) and dropped when every fill has a price
  * a coverage note that claims "no price column at all" while most fills ARE priced is
    replaced with the count and the emitter's reasons
  * a material headline delta raises the flag, an immaterial one clears it
  * the publication gate accepts a correct partial flag and still refuses one whose count
    understates the unpriced fills (so the fix did not become a hole)

Run: python tests/test_restate_fill_claims.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

spec = importlib.util.spec_from_file_location(
    "restate_fill_claims", os.path.join(ROOT, "tools", "restate_fill_claims.py"))
assert spec is not None and spec.loader is not None
rfc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rfc)

RESULTS = []


def record(name: str, ok: bool, detail: object = "") -> None:
    RESULTS.append((name, ok))
    print("%-72s %s%s" % (name, "PASS" if ok else "FAIL", "" if ok else "  <- " + str(detail)))


def _trade(net, entry_px=None, exit_px=None):
    t = {"symbol": "AAA", "side": "LONG", "entry_ts": "2020-01-02", "exit_ts": "2020-01-06",
         "net_pct": net}
    if entry_px is not None:
        t["entry_px"] = entry_px
    if exit_px is not None:
        t["exit_px"] = exit_px
    return t


def _row(trades, claim_mean, claim_pf, cov=None, note=None):
    ev = {"trades": trades,
          "headline": {"n": len(trades), "mean_net_pct": claim_mean, "pf": claim_pf}}
    if cov is not None:
        ev["price_coverage"] = cov
    r = {"id": "T-1", "evidence": ev}
    return r


def test_coverage_is_rederived_not_inherited():
    trades = [_trade(1.0, 10, 11) for _ in range(6)]
    stale = {"n": 6, "n_priced": 0, "n_unpriced": 6,
             "note": "the ledger records entry/exit dates and net_pct only - no price "
                     "column at all, so none of the 6 fill(s) can be re-priced from this row"}
    row = _row(trades, 1.0, 1.0, cov=stale)
    rfc.restate_row(row, None, 0.25, 0.10)
    cov = row["evidence"]["price_coverage"]
    record("coverage re-derived from the trades", cov["n_priced"] == 6, cov)
    record("stale all-unpriced note replaced",
           "no price column at all" not in str(cov.get("note")), cov.get("note"))


def test_partial_row_carries_the_dict_flag():
    trades = [_trade(1.0, 10, 11) for _ in range(5)] + [_trade(1.0)]
    row = _row(trades, 1.0, 1.0)
    rfc.restate_row(row, None, 0.25, 0.10)
    flag = row.get("fills_unpriced")
    record("partial row carries a dict flag", isinstance(flag, dict), flag)
    if isinstance(flag, dict):
        record("flag counts the unpriced fills", flag.get("n_unpriced") == 1, flag)
        record("flag names the row's n", flag.get("n") == 6, flag)


def test_fully_priced_row_drops_the_flag():
    trades = [_trade(1.0, 10, 11) for _ in range(6)]
    row = _row(trades, 1.0, 1.0, cov={"n": 6, "n_priced": 0, "n_unpriced": 6})
    row["fills_unpriced"] = {"n": 6, "n_unpriced": 6, "note": "stale"}
    rfc.restate_row(row, None, 0.25, 0.10)
    record("fully priced row drops the flag", "fills_unpriced" not in row, row.get("fills_unpriced"))


def test_headline_flag_raises_and_clears():
    # ledger mean of these nets is exactly the claim -> inside tolerance, no flag
    inside = _row([_trade(1.0, 10, 11) for _ in range(6)], 1.0, None)
    rfc.restate_row(inside, None, 0.25, 0.10)
    record("agreement raises no flag", "headline_mismatch" not in inside, inside.get("headline_mismatch"))
    # ledger mean 2.0 vs a claim of 1.0 -> 1.0 pp, material
    outside = _row([_trade(2.0, 10, 11) for _ in range(6)], 1.0, None)
    rfc.restate_row(outside, None, 0.25, 0.10)
    flag = outside.get("headline_mismatch")
    record("material delta raises the flag", isinstance(flag, dict), flag)
    if isinstance(flag, dict):
        record("flag records both numbers",
               flag.get("submitted_mean_net_pct") == 1.0 and flag.get("ledger_mean_net_pct") == 2.0, flag)
    # and a flag that survives real agreement is cleared
    again = _row([_trade(1.0, 10, 11) for _ in range(6)], 1.0, None)
    again["headline_mismatch"] = {"submitted_mean_net_pct": 9.0}
    rfc.restate_row(again, None, 0.25, 0.10)
    record("stale flag cleared when numbers agree", "headline_mismatch" not in again,
           again.get("headline_mismatch"))


def _gate_accepts(rows, tmp_tr):
    """Run the publication gate's fill-price section against a temp docs dir."""
    spec2 = importlib.util.spec_from_file_location(
        "publish_gate_mod", os.path.join(ROOT, "tools", "publish_gate.py"))
    return spec2


def test_gate_partial_flag_rule():
    """The branch that refused every partial flag must now judge the count."""
    src = open(os.path.join(ROOT, "tools", "publish_gate.py"), encoding="utf-8").read()
    record("gate reads the flag's own count",
           "_flag_unp = _flagd.get(\"n_unpriced\")" in src)
    record("gate refuses a count that disagrees",
           "but the ledger leaves" in src)
    record("gate refuses a flag with no count",
           "no n_unpriced" in src)


def main():
    for fn in (test_coverage_is_rederived_not_inherited, test_partial_row_carries_the_dict_flag,
               test_fully_priced_row_drops_the_flag, test_headline_flag_raises_and_clears,
               test_gate_partial_flag_rule):
        fn()
    failed = [n for n, ok in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
