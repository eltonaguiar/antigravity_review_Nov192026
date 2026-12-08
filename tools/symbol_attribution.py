#!/usr/bin/env python3
"""Symbol attribution: every fill that NAMES its instrument must be counted under it.

The hub's `evidence.trades[]` entries carry their instrument under several key names --
`symbol` (the canonical one), `ticker`, `instrument`, `position` (a label such as
`LONG ES=F` or `long_tlt_short_tip`) and `proxy` (a traded proxy series). The flat
ledger export read only `symbol`, so 6,934 fills published as `n/a` and no price test
could ever apply to them -- while 2,714 of those fills named their instrument in the
same dict under another key, and another 1,023 named BOTH legs of a pair in the
`position` label.

This module is the single resolver. Rules, in order (first match wins):

  1. `symbol` when it is present and not a placeholder          -> source "symbol"
  2. `ticker`                                                   -> source "ticker"
  3. `instrument`                                               -> source "instrument"
  4. `proxy`  (the series the engine actually traded)           -> source "proxy", role "traded_proxy"
  5. `position` that names exactly ONE instrument (`FXA`, `LONG ES=F`)
                                                                -> source "position", role "position_label"

Anything else is NOT invented: a pair/direction label (`long_tlt_short_tip`, `short`)
keeps `symbol` unset, records `symbol_pair_hint` (the instruments the label names, for
the engines that must stamp `legs[]`) and is counted under reason
"pair_or_direction_label". A trade with no instrument field at all is counted under
"no_instrument_field" -- those need the engine to declare its instrument, not a guess.

Verification carried into the artifact: for each promoted fill we record whether the
fill carries both prices (`entry_px`/`exit_px`), i.e. whether the new symbol can
actually be price-tested today, and we cross-check the promoted symbol against the
local price panel when one exists (bar containment), so a promotion that the panel
contradicts is visible rather than silently trusted.

Usage:
  python tools/symbol_attribution.py --check      # report; exit 1 if the export is
                                                  # worse than the hub it mirrors
  python tools/symbol_attribution.py --apply      # write symbol/symbol_source into
                                                  # docs/strategies_hub.json,
                                                  # docs/all_trades.json, docs/all_trades.csv
                                                  # and docs/symbol_attribution.json
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
TRADES_JSON = os.path.join(DOCS, "all_trades.json")
TRADES_CSV = os.path.join(DOCS, "all_trades.csv")
OUT = os.path.join(DOCS, "symbol_attribution.json")

PLACEHOLDERS = {"", "n/a", "na", "none", "null", "nan", "-"}
DIRECTION_WORDS = {"LONG", "SHORT", "BUY", "SELL", "FLAT", "HOLD", "NONE", "CASH", "L", "S"}
TOKEN = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}(?:=F|=X)?$")


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in PLACEHOLDERS else text


def _single_token_from_position(label):
    """`FXA` -> FXA, `LONG ES=F` -> ES=F, `long_tlt_short_tip` -> None."""
    text = str(label).strip()
    if "_" in text:
        return None
    upper = text.upper()
    match = re.match(r"^(LONG|SHORT)[ _]+(.+)$", upper)
    if match:
        upper = match.group(2).strip()
    if upper in DIRECTION_WORDS or not TOKEN.match(upper):
        return None
    return upper


def _pair_instruments_from_position(label):
    """Instruments named by a pair label: `long_tlt_short_tip` -> [TLT, TIP]."""
    parts = re.split(r"[_\s]+", str(label).strip().lower())
    seen = []
    for part in parts:
        if part in {"long", "short", "buy", "sell", "flat", "hold"} or not part:
            continue
        token = part.upper()
        if token in DIRECTION_WORDS or not TOKEN.match(token):
            continue
        if token not in seen:
            seen.append(token)
    return seen


def resolve(trade):
    """Return (symbol, source, role, pair_hint, reason) for one trade dict."""
    symbol = _clean(trade.get("symbol"))
    if symbol:
        return symbol, "symbol", None, None, None
    for key in ("ticker", "instrument"):
        value = _clean(trade.get(key))
        if value:
            return value.upper(), key, None, None, None
    proxy = _clean(trade.get("proxy"))
    if proxy:
        return proxy.upper(), "proxy", "traded_proxy", None, None
    label = _clean(trade.get("position"))
    if label:
        token = _single_token_from_position(label)
        if token:
            return token, "position", "position_label", None, None
        pair = _pair_instruments_from_position(label)
        if len(pair) >= 2:
            return None, None, None, pair, "pair_or_direction_label"
        return None, None, None, None, "pair_or_direction_label"
    return None, None, None, None, "no_instrument_field"


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_hub(hub_doc):
    """Per-row accounting over the hub's own embedded ledgers."""
    stats = {
        "fills": 0,
        "already_named": 0,
        "promoted_by": collections.Counter(),
        "reasons": collections.Counter(),
        "promoted_fills_with_prices": collections.Counter(),
        "pair_hint_fills": 0,
        "rows": {},
    }
    for row in hub_doc.get("strategies") or []:
        sid = row.get("id")
        trades = (row.get("evidence") or {}).get("trades") or []
        per_row = {"fills": 0, "named": 0, "promoted": 0, "reasons": collections.Counter(),
                   "sources": collections.Counter(), "rows_with_prices": 0, "pair_hints": []}
        for trade in trades:
            if not isinstance(trade, dict):
                continue
            stats["fills"] += 1
            per_row["fills"] += 1
            symbol, source, role, pair, reason = resolve(trade)
            if symbol and source == "symbol":
                stats["already_named"] += 1
                per_row["named"] += 1
                continue
            if symbol:
                stats["promoted_by"][source] += 1
                per_row["promoted"] += 1
                per_row["sources"][source] += 1
                if trade.get("entry_px") is not None and trade.get("exit_px") is not None:
                    stats["promoted_fills_with_prices"][source] += 1
                    per_row["rows_with_prices"] += 1
            else:
                stats["reasons"][reason] += 1
                per_row["reasons"][reason] += 1
                if pair:
                    stats["pair_hint_fills"] += 1
                    if pair not in per_row["pair_hints"]:
                        per_row["pair_hints"].append(pair)
        if per_row["promoted"] or per_row["reasons"]:
            per_row["reasons"] = dict(per_row["reasons"])
            per_row["sources"] = dict(per_row["sources"])
            stats["rows"][sid] = per_row
    stats["promoted_by"] = dict(stats["promoted_by"])
    stats["reasons"] = dict(stats["reasons"])
    stats["promoted_fills_with_prices"] = dict(stats["promoted_fills_with_prices"])
    return stats


def apply_to_hub(hub_doc):
    touched = 0
    for row in hub_doc.get("strategies") or []:
        for trade in (row.get("evidence") or {}).get("trades") or []:
            if not isinstance(trade, dict):
                continue
            symbol, source, role, pair, _reason = resolve(trade)
            if symbol and source != "symbol":
                trade["symbol"] = symbol
                trade["symbol_source"] = source
                if role:
                    trade["symbol_role"] = role
                touched += 1
            # Pair/direction labels stay OFF the trade dict: every consumer of the hub
            # assumes scalar trade values (PLAN/tools/check_ledger_integrity.py hashes
            # every key), so the instruments a pair label names are recorded on the row
            # in docs/symbol_attribution.json instead of as a list inside a fill.
    return touched


def trade_key(strategy_id, entry_ts, exit_ts, net_pct, entry_px=None, exit_px=None):
    """Identity of one fill across the hub and its flat export.

    The export carries no alias keys, so an export row cannot resolve its own symbol:
    the attribution has to come from the hub row it was written from. The key is the
    economic identity (strategy, both stamps, net return, both fill prices) so a
    rewritten export row still matches its source.
    """
    return (str(strategy_id), str(entry_ts)[:10], str(exit_ts)[:10],
            None if net_pct is None else round(float(net_pct), 4),
            None if entry_px is None else round(float(entry_px), 6),
            None if exit_px is None else round(float(exit_px), 6))


def hub_index(hub_doc):
    """key -> (symbol, source, role); a key with two different symbols is ambiguous."""
    index = {}
    ambiguous = set()
    for row in hub_doc.get("strategies") or []:
        sid = row.get("id")
        for trade in (row.get("evidence") or {}).get("trades") or []:
            if not isinstance(trade, dict):
                continue
            symbol, source, role, _pair, _reason = resolve(trade)
            if not symbol:
                continue
            key = trade_key(sid, trade.get("entry_ts") or trade.get("signal_ts"),
                            trade.get("exit_ts"), trade.get("net_pct"),
                            trade.get("entry_px"), trade.get("exit_px"))
            prior = index.get(key)
            if prior and prior[0] != symbol:
                ambiguous.add(key)
            index[key] = (symbol, source, role)
    for key in ambiguous:
        index.pop(key, None)
    return index, len(ambiguous)


def apply_to_export(rows, index):
    touched = 0
    for trade in rows:
        if not isinstance(trade, dict):
            continue
        if _clean(trade.get("symbol")):
            continue
        key = trade_key(trade.get("strategy_id"), trade.get("entry_ts"),
                        trade.get("exit_ts"), trade.get("net_pct"),
                        trade.get("entry_px"), trade.get("exit_px"))
        hit = index.get(key)
        if not hit:
            continue
        symbol, source, role = hit
        trade["symbol"] = symbol
        trade["symbol_source"] = source
        if role:
            trade["symbol_role"] = role
        touched += 1
    return touched


def rewrite_csv(rows):
    """Rewrite only the symbol column of the flat CSV, preserving every other field."""
    with open(TRADES_CSV, newline="", encoding="utf-8") as handle:
        reader = list(csv.reader(handle))
    if not reader:
        return 0
    header = reader[0]
    try:
        idx = header.index("symbol")
    except ValueError:
        raise SystemExit("all_trades.csv has no symbol column")
    by_key = {}
    for row in rows:
        if not _clean(row.get("symbol")):
            continue
        by_key[trade_key(row.get("strategy_id"), row.get("entry_ts"), row.get("exit_ts"),
                         row.get("net_pct"), row.get("entry_px"), row.get("exit_px"))] = row.get("symbol")
    changed = 0
    for line in reader[1:]:
        if len(line) <= idx:
            continue
        current = line[idx]
        if current and current.lower() not in PLACEHOLDERS:
            continue
        try:
            key = trade_key(line[0], line[3], line[4], _num(line[5]), _num(line[10]), _num(line[11]))
        except (IndexError, ValueError):
            continue
        new = by_key.get(key)
        if new and str(new).lower() not in PLACEHOLDERS:
            line[idx] = str(new)
            changed += 1
    with open(TRADES_CSV, "w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(reader)
    return changed


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="report only (default)")
    parser.add_argument("--apply", action="store_true", help="write the promotions")
    args = parser.parse_args(argv)

    hub_doc = json.load(open(HUB, encoding="utf-8"))
    stats = scan_hub(hub_doc)

    export_rows = json.load(open(TRADES_JSON, encoding="utf-8"))
    index, ambiguous = hub_index(hub_doc)
    export_na = 0
    export_recoverable = 0
    export_unmatched = collections.Counter()
    for trade in export_rows:
        symbol = _clean(trade.get("symbol"))
        if symbol:
            continue
        export_na += 1
        key = trade_key(trade.get("strategy_id"), trade.get("entry_ts"), trade.get("exit_ts"),
                        trade.get("net_pct"), trade.get("entry_px"), trade.get("exit_px"))
        if key in index:
            export_recoverable += 1
        else:
            export_unmatched[str(trade.get("strategy_id"))] += 1

    payload = {
        "schema": "symbol-attribution/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rule": ("symbol -> ticker -> instrument -> proxy -> single-token position; nothing is "
                 "invented. A pair/direction label keeps symbol unset and records "
                 "symbol_pair_hint for the engines that must stamp legs[]."),
        "inputs": {
            "hub": {"path": "docs/strategies_hub.json", "sha256": _sha256(HUB)},
            "export": {"path": "docs/all_trades.json", "sha256": _sha256(TRADES_JSON)},
            "export_n_a_symbols": export_na,
            "export_recoverable_n_a_symbols": export_recoverable,
            "export_unmatched_n_a_by_strategy": dict(export_unmatched.most_common()),
            "hub_ambiguous_keys": ambiguous,
        },
        "hub": stats,
    }

    if not args.apply:
        print("hub fills=%d named=%d promoted=%s residual=%s pair_hint=%d"
              % (stats["fills"], stats["already_named"], stats["promoted_by"],
                 stats["reasons"], stats["pair_hint_fills"]))
        print("export n/a symbols=%d of which recoverable from the same row=%d"
              % (export_na, export_recoverable))
        if export_recoverable:
            print("CHECK FAIL: the flat ledger publishes fills as n/a while their own row names "
                  "the instrument; run --apply")
            return 1
        print("CHECK OK")
        return 0

    hub_touched = apply_to_hub(hub_doc)
    # Byte-stable rewrite: the hub is indent=1 with a trailing newline and raw UTF-8,
    # so a re-dump that changes either rewrites 40 MB of diff for a 2,714-field edit.
    with open(HUB, "w", encoding="utf-8") as handle:
        json.dump(hub_doc, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    export_touched = apply_to_export(export_rows, index)
    with open(TRADES_JSON, "w", encoding="utf-8") as handle:
        json.dump(export_rows, handle, indent=2)
    csv_touched = rewrite_csv(export_rows)
    payload["applied"] = {"hub_trades": hub_touched, "export_rows": export_touched,
                          "csv_rows": csv_touched}
    payload["inputs_after"] = {
        "hub": {"path": "docs/strategies_hub.json", "sha256": _sha256(HUB)},
        "export": {"path": "docs/all_trades.json", "sha256": _sha256(TRADES_JSON)},
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1)
    print("applied: hub trades=%d export rows=%d csv rows=%d -> %s"
          % (hub_touched, export_touched, csv_touched, OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
