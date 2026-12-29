#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Publish a per-row concentration object for every strategy hub row.

WHY
    A mean net PnL says nothing about whether one trade, one symbol or one month
    produced it. This tool measures how concentrated each hub row's net PnL is
    and writes one report artifact. It is a MEASUREMENT column only: no gate is
    added, removed or changed, and no row's status moves because of it.

WHAT IT COMPUTES (per hub row, from its closed trades at 1x cost)
    n                        count of trades
    top1_trade_share_of_net  max(net) / gross positive PnL
    top5_trade_share_of_net  sum(top 5 net) / gross positive PnL
    top_symbol_share_of_net  max(symbol net sum) / gross positive PnL
    top_month_share_of_net   max(exit-month net sum) / gross positive PnL
    eff_n_trades             1 / sum(w_i^2), w_i = positive net_i / gross+ PnL
                             (the effective number of trades, HHI inverse)
    flag                     n >= 5 AND top1_trade_share_of_net > 0.50

DENOMINATOR
    Gross positive PnL = sum of net_i over trades with net_i > 0. NOT net PnL:
    net can be ~0 or negative and a share of a zero or negative total is not a
    share of anything readable. Trades with net_i <= 0 are excluded from the
    denominator; their weight w_i is 0. When gross positive PnL <= 0 (or the row
    has no trades) every share and eff_n_trades is None and flag is false.

    Shares are NOT clamped to 0..1. The formulas are applied literally, so a
    top-5 set or top symbol whose combined net PnL is negative yields a negative
    share (the memo's "float 0-1" type describes the usual case). Rows outside
    0..1 are listed in summary.shares_outside_0_1 instead of being hidden by a
    clamp. Shares are computed for n < 5 too (they are just never flagged); the
    memo's prose says n < 5 rows could be all-None, but its spec table and
    pseudocode compute them, and this tool follows the table/pseudocode.

FLAG THRESHOLDS (memo a1, mirroring the family rule -- a flag, not a gate)
    n >= 5 and top1 > 0.50, strictly greater (a row at exactly 0.50 is not
    flagged). This reuses the T2 family rule's TOP_TRADE_LIMIT = 0.50 and
    MIN_TRADES_FOR_CONCENTRATION = 5 as measurement thresholds only.

INPUTS
    docs/strategies_hub.json   authoritative per-row ledger (evidence.trades)
    docs/all_trades.json       flat canonical ledger, cross-checked by strategy_id
                               (the brief names docs/all_trades_canonical.json;
                               the file on main is docs/all_trades.json)
OUTPUT
    docs/strategy_hub/reports/hub_concentration.json
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
LEDGER = os.path.join(DOCS, "all_trades.json")
OUT = os.path.join(DOCS, "strategy_hub", "reports", "hub_concentration.json")
TOOL_VERSION = "build_hub_concentration/1"

TOP_TRADE_LIMIT = 0.50        # same threshold as harness/engine.py TOP_TRADE_LIMIT
MIN_TRADES_FOR_CONCENTRATION = 5  # same as harness/engine.py MIN_TRADES_FOR_CONCENTRATION

SHARE_FIELDS = (
    "top1_trade_share_of_net",
    "top5_trade_share_of_net",
    "top_symbol_share_of_net",
    "top_month_share_of_net",
)


def _month_key(ts):
    """YYYY-MM from an exit timestamp, or UNKNOWN.

    exit_ts is usually an ISO date (YYYY-MM-DD) or datetime; it can be absent.
    A trade that cannot be dated still counts in n and in the denominator, but
    it is grouped under UNKNOWN rather than silently dropped.
    """
    if not ts:
        return "UNKNOWN"
    s = str(ts)
    if len(s) >= 7 and s[4] == "-" and s[:4].isdigit() and s[5:7].isdigit():
        return s[:7]
    try:
        return dt.datetime.fromisoformat(s).strftime("%Y-%m")
    except ValueError:
        return "UNKNOWN"


def concentration(trades):
    """The concentration object for one row's trades (memo a1 spec)."""
    nets = [float(t["net_pct"]) for t in trades if t.get("net_pct") is not None]
    n = len(nets)
    out = {f: None for f in SHARE_FIELDS}
    out["eff_n_trades"] = None
    out["n"] = n
    out["flag"] = False

    gross_pos = sum(x for x in nets if x > 0)
    if n == 0 or gross_pos <= 0:
        return out

    w = [(x / gross_pos if x > 0 else 0.0) for x in nets]
    top1 = max(nets) / gross_pos
    top5 = sum(sorted(nets, reverse=True)[:5]) / gross_pos

    by_symbol = collections.defaultdict(float)
    by_month = collections.defaultdict(float)
    for t, x in zip((t for t in trades if t.get("net_pct") is not None), nets):
        by_symbol[t.get("symbol") or "UNKNOWN"] += x
        by_month[_month_key(t.get("exit_ts"))] += x

    out["top1_trade_share_of_net"] = top1
    out["top5_trade_share_of_net"] = top5
    out["top_symbol_share_of_net"] = max(by_symbol.values()) / gross_pos
    out["top_month_share_of_net"] = max(by_month.values()) / gross_pos
    out["eff_n_trades"] = 1.0 / sum(wi * wi for wi in w)
    out["flag"] = n >= MIN_TRADES_FOR_CONCENTRATION and top1 > TOP_TRADE_LIMIT
    return out


def _evidence_trades(row):
    return ((row.get("evidence") or {}).get("trades")) or []


def _ledger_by_id(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        trades = json.load(fh)
    by = collections.defaultdict(list)
    for t in trades:
        by[t.get("strategy_id")].append(t)
    return by


def build():
    with open(HUB, encoding="utf-8") as fh:
        hub = json.load(fh)
    rows = hub.get("strategies") or []
    ledger = _ledger_by_id(LEDGER)

    out_rows = {}
    cross = {"ledger_present": ledger is not None, "rows_checked": 0,
             "rows_mismatched": 0, "mismatch_ids": []}
    for row in rows:
        rid = row.get("id")
        trades = _evidence_trades(row)
        if ledger is not None:
            lt = ledger.get(rid, [])
            if len(lt) == len(trades):
                cross["rows_checked"] += 1
            else:
                cross["rows_mismatched"] += 1
                cross["mismatch_ids"].append(rid)
        out_rows[rid] = concentration(trades)

    vals = [r for r in out_rows.values() if r["n"] > 0]
    with_denom = [r for r in vals if r["top1_trade_share_of_net"] is not None]
    outside = sorted({
        rid for rid, r in out_rows.items()
        for f in SHARE_FIELDS
        if r[f] is not None and not (0.0 <= r[f] <= 1.0)})
    summary = {
        "rows": len(out_rows),
        "rows_with_trades": len(vals),
        "rows_without_trades": len(out_rows) - len(vals),
        "rows_with_positive_denominator": len(with_denom),
        "rows_all_none_nonpositive_denominator": len(vals) - len(with_denom),
        "flag_true": sum(1 for r in out_rows.values() if r["flag"]),
        "flag_true_ids": sorted(k for k, r in out_rows.items() if r["flag"]),
        "n_lt_5": sum(1 for r in vals if r["n"] < MIN_TRADES_FOR_CONCENTRATION),
        "max_top1": (max((r["top1_trade_share_of_net"] for r in with_denom), default=None)),
        "shares_outside_0_1": {"count": len(outside), "ids": outside},
        "ledger_crosscheck": cross,
    }
    return {
        "schema": "hub-concentration/v1",
        "tool_version": TOOL_VERSION,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": {"hub": "docs/strategies_hub.json",
                    "ledger": "docs/all_trades.json"},
        "spec": {
            "denominator": "sum of positive net trades (gross positive PnL), 1x cost",
            "all_shares_none_when_denominator_not_positive": True,
            "flag_rule": "n >= 5 AND top1_trade_share_of_net > 0.50",
            "flag_is_a_gate": False,
            "top_trade_limit": TOP_TRADE_LIMIT,
            "min_trades_for_concentration": MIN_TRADES_FOR_CONCENTRATION,
            "eff_n_trades": "1 / sum(w_i^2), w_i = positive net_i / gross positive PnL",
            "shares_clamped_to_0_1": False,
            "shares_computed_for_n_lt_5": True,
            "note": "shares outside 0..1 are listed in summary.shares_outside_0_1, not clamped",
        },
        "summary": summary,
        "rows": out_rows,
    }


def main(argv=None):
    report = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, sort_keys=True)
        fh.write("\n")
    s = report["summary"]
    print("wrote", os.path.relpath(OUT, ROOT))
    print(f"rows {s['rows']}  with trades {s['rows_with_trades']}  "
          f"positive denom {s['rows_with_positive_denominator']}  "
          f"flagged {s['flag_true']}  n<5 {s['n_lt_5']}")
    cc = s["ledger_crosscheck"]
    print(f"ledger crosscheck: present {cc['ledger_present']}  "
          f"matched {cc['rows_checked']}  mismatched {cc['rows_mismatched']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
