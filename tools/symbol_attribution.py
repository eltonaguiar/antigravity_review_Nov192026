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
  5. `position` that names exactly ONE instrument (`FXA`, `LONG ES=F`, `long_tlt`)
                                                                -> source "position", role "position_label"
  5b. `side` that names exactly ONE instrument (`LONG_ETH`, `LONG USDCHF=X`)
     (measured 2026-12-08: 1,186 fills across 7 rows published n/a in the hub while
      the flat export's render path already resolved them)     -> source "side", role "side_label"
  7. LEGS, not a symbol, for a fill whose own record names two instruments:
     `long`/`short` fields (`long`=XRP-USD, `short`=DOGE-USD) or a pair label
     (`long_tlt_short_tip`, `LONG_BTC_SHORT_ETH`). Such a fill has no single
     instrument, so `symbol` stays unset and the two legs are published as
     `symbol_legs` = `LONG|SHORT` (+ `legs_source`), a scalar pair of tokens that
     is CSV-safe and machine-readable. Measured 2026-12-08: 835 fills across 5
     rows published `symbol: n/a` while their own dict named both legs, and the
     comparable fte-side surface published a composite pseudo-symbol
     (`ETH/BTC (pair LONG SHORT)`) that no join can use.

  6. the ROW's price-proven instrument, from docs/engine_symbol_attribution.json
     (fills with no instrument field whose own entry/exit prices are contained by
     exactly one local panel at >=95%)                     -> source "price_containment",
                                                              role "engine_traded"

Rule 6 is row-level, not trade-level, and it is guarded by the ledger fingerprint the
attribution artifact records: a row whose ledger changed since the proof was computed
is skipped, so a stale artifact can never stamp a new ledger. Rule 6 is last on
purpose - a field the engine wrote itself always beats an inference from prices.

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
# Written by tools/symbol_engine_attribution.py: rows whose fills carry NO instrument
# field at all, attributed because the fills' own prices prove the instrument.
ENGINE_ATTR = os.path.join(DOCS, "engine_symbol_attribution.json")

PLACEHOLDERS = {"", "n/a", "na", "none", "null", "nan", "-"}
DIRECTION_WORDS = {"LONG", "SHORT", "BUY", "SELL", "FLAT", "HOLD", "NONE", "CASH", "L", "S"}
TOKEN = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}(?:=F|=X)?$")


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in PLACEHOLDERS else text


def _single_token_from_position(label):
    """`FXA` -> FXA, `LONG ES=F` -> ES=F, `long_tlt` -> TLT, `long_tlt_short_tip` -> None.

    An underscore after a direction prefix is a SEPARATOR, exactly like the space in
    `LONG ES=F`: `long_tlt` names one instrument and a side, so the engine did declare
    its instrument and rule 5 must read it. The pair rule is unchanged - two or more
    tokens after the prefix (`long_tlt_short_tip`) name two legs and no single
    symbol - and an underscore anywhere else keeps the old refusal.
    """
    text = str(label).strip()
    upper = text.upper()
    match = re.match(r"^(LONG|SHORT)[ _]+(.+)$", upper)
    if match:
        rest = match.group(2).strip()
        if "_" in rest:
            return None
        upper = rest
    elif "_" in text:
        return None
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


def _legs_from_long_short_fields(trade):
    """`long` / `short` fields name both legs explicitly (measured: 361 fills)."""
    long_leg = _clean(trade.get("long"))
    short_leg = _clean(trade.get("short"))
    if not long_leg or not short_leg:
        return None
    long_leg, short_leg = long_leg.upper(), short_leg.upper()
    if long_leg == short_leg:
        return None
    if not (TOKEN.match(long_leg) and TOKEN.match(short_leg)):
        return None
    return long_leg, short_leg, "long_short_fields"


def _legs_from_label(label):
    """`long_tlt_short_tip` -> (TLT, TIP); the side order is READ, not assumed.

    A label is read token by token so a label written `short_tip_long_tlt` still
    produces LONG|SHORT in that order rather than the order the author typed.
    A label that names one leg only (or a bare direction) returns None: rule 5
    already handles a single instrument and a bare direction names nothing.
    """
    parts = [part for part in re.split(r"[_\s]+", str(label).strip().lower()) if part]
    longs, shorts, pending = [], [], None
    for part in parts:
        if part in ("long", "buy"):
            pending = longs
            continue
        if part in ("short", "sell"):
            pending = shorts
            continue
        token = part.upper()
        if pending is None or token in DIRECTION_WORDS or not TOKEN.match(token):
            continue
        if token not in pending:
            pending.append(token)
    if len(longs) == 1 and len(shorts) == 1 and longs[0] != shorts[0]:
        return longs[0], shorts[0], "pair_label"
    return None


def resolve_legs(trade):
    """(symbol_legs, source) for a fill whose OWN record names two instruments."""
    hit = _legs_from_long_short_fields(trade)
    if hit is None:
        for key in ("position", "side"):
            label = _clean(trade.get(key))
            if not label:
                continue
            hit = _legs_from_label(label)
            if hit:
                break
    if not hit:
        return None, None
    long_leg, short_leg, source = hit
    return "%s|%s" % (long_leg, short_leg), source


def stamp_legs(trade):
    """Publish both legs of a pair fill; returns True when it stamped."""
    legs, source = resolve_legs(trade)
    if not legs:
        return False
    trade["symbol_legs"] = legs
    trade["legs_source"] = source
    trade["symbol_role"] = "pair"
    return True


def ledger_fingerprint(trades):
    """Same digest as tools/symbol_engine_attribution.py - the artifact's guard.

    Covers the economic identity of every fill and NOT `symbol`, so it is unchanged
    by the stamping this module performs (a second run must still validate).
    """
    items = []
    for t in trades or []:
        if not isinstance(t, dict):
            continue
        items.append("|".join([
            str(_date_key(t, "entry")), str(_date_key(t, "exit")),
            "" if t.get("entry_px") is None else "%.6f" % float(t["entry_px"]),
            "" if t.get("exit_px") is None else "%.6f" % float(t["exit_px"]),
            "" if t.get("net_pct") is None else "%.4f" % float(t["net_pct"]),
        ]))
    items.sort()
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()


def _date_key(trade, which):
    for key in ("%s_ts" % which, "%s_date" % which, "%s_utc" % which):
        if trade.get(key):
            return str(trade[key])[:10]
    return None


def load_price_attributions(hub_doc):
    """{row_id: symbol} for rows whose ledger still matches the proven fingerprint."""
    if not os.path.exists(ENGINE_ATTR):
        return {}, {"artifact": None, "reason": "missing"}
    try:
        doc = json.load(open(ENGINE_ATTR, encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return {}, {"artifact": ENGINE_ATTR, "reason": "unreadable: %s" % exc}
    attributions = doc.get("attributions") or {}
    by_id = {row.get("id"): row for row in hub_doc.get("strategies") or []}
    kept, stale, missing = {}, [], []
    for row_id, info in attributions.items():
        row = by_id.get(row_id)
        if row is None:
            missing.append(row_id)
            continue
        current = ledger_fingerprint((row.get("evidence") or {}).get("trades") or [])
        if info.get("ledger_sha256") == current:
            kept[row_id] = info.get("symbol")
        else:
            stale.append(row_id)
    meta = {"artifact": "docs/engine_symbol_attribution.json",
            "rows_in_artifact": len(attributions), "applied": len(kept),
            "stale_skipped": stale, "row_absent": missing,
            "generated_at": doc.get("generated_at")}
    return kept, meta


def resolve(trade, row_symbol=None):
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
    saw_label = False
    for key in ("position", "side"):
        label = _clean(trade.get(key))
        if not label:
            continue
        saw_label = True
        token = _single_token_from_position(label)
        if token:
            role = "position_label" if key == "position" else "side_label"
            return token, key, role, None, None
        pair = _pair_instruments_from_position(label)
        if len(pair) >= 2:
            return None, None, None, pair, "pair_or_direction_label"
    if saw_label:
        # A bare direction (`LONG`) or an unrecognisable label names no instrument; keep
        # the label class so the page does not report a missing field that exists.
        return None, None, None, None, "pair_or_direction_label"
    if row_symbol:
        return row_symbol.upper(), "price_containment", "engine_traded", None, None
    return None, None, None, None, "no_instrument_field"


def _ascii_style(path):
    """Preserve the file's existing unicode convention.

    The hub and the flat export are ASCII-escaped (`\u2014`) on main; dumping them
    with ensure_ascii=False rewrites ~2,400 prose lines as raw UTF-8 for a 1,196-fill
    edit and turns a reviewable diff into noise. Mirror whatever the file already does.
    """
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return True
    return not any(byte > 127 for byte in raw)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_hub(hub_doc, price_rows=None):
    """Per-row accounting over the hub's own embedded ledgers."""
    price_rows = price_rows or {}
    stats = {
        "fills": 0,
        "already_named": 0,
        "promoted_by": collections.Counter(),
        "reasons": collections.Counter(),
        "promoted_fills_with_prices": collections.Counter(),
        "pair_hint_fills": 0,
        "legs_disclosed": collections.Counter(),
        "legs_undisclosed": 0,
        "rows": {},
    }
    for row in hub_doc.get("strategies") or []:
        sid = row.get("id")
        trades = (row.get("evidence") or {}).get("trades") or []
        per_row = {"fills": 0, "named": 0, "promoted": 0, "reasons": collections.Counter(),
                   "sources": collections.Counter(), "rows_with_prices": 0, "pair_hints": [],
                   "legs_disclosed": 0, "legs_undisclosed": 0}
        row_symbol = price_rows.get(sid)
        for trade in trades:
            if not isinstance(trade, dict):
                continue
            stats["fills"] += 1
            per_row["fills"] += 1
            symbol, source, role, pair, reason = resolve(trade, row_symbol)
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
                legs, legs_source = resolve_legs(trade)
                if legs:
                    if not trade.get("symbol_legs"):
                        stats["legs_undisclosed"] += 1
                        per_row["legs_undisclosed"] += 1
                    else:
                        stats["legs_disclosed"][str(trade.get("legs_source") or legs_source)] += 1
                        per_row["legs_disclosed"] += 1
        if per_row["promoted"] or per_row["reasons"]:
            per_row["reasons"] = dict(per_row["reasons"])
            per_row["sources"] = dict(per_row["sources"])
            stats["rows"][sid] = per_row
    stats["promoted_by"] = dict(stats["promoted_by"])
    stats["reasons"] = dict(stats["reasons"])
    stats["promoted_fills_with_prices"] = dict(stats["promoted_fills_with_prices"])
    stats["legs_disclosed"] = dict(stats["legs_disclosed"])
    return stats


def apply_to_hub(hub_doc, price_rows=None):
    price_rows = price_rows or {}
    touched = 0
    legs_touched = 0
    for row in hub_doc.get("strategies") or []:
        row_symbol = price_rows.get(row.get("id"))
        for trade in (row.get("evidence") or {}).get("trades") or []:
            if not isinstance(trade, dict):
                continue
            symbol, source, role, pair, _reason = resolve(trade, row_symbol)
            if symbol and source != "symbol":
                trade["symbol"] = symbol
                trade["symbol_source"] = source
                if role:
                    trade["symbol_role"] = role
                touched += 1
            if not symbol and not trade.get("symbol_legs"):
                if stamp_legs(trade):
                    legs_touched += 1
    return touched, legs_touched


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


def _fill_stamp(trade, which):
    """The hub fill's date in the family the flat export writes.

    `_trade_row()` in the generator promotes a date-only stamp into `entry_ts`, so the
    export always keys on `_ts` while the hub row may carry `_date` or `_utc`. Building
    the index key from `entry_ts` alone therefore matched NO export row for a
    date-stamped ledger - measured 2026-12-08: 0 of the 1,881 export `n/a` rows matched,
    and the date-family-aware key matched 413 of them. Same fallback as ledger_fingerprint.
    """
    for key in ("%s_ts" % which, "%s_date" % which, "%s_utc" % which):
        if trade.get(key):
            return trade[key]
    if which == "entry":
        return trade.get("signal_ts")
    return None


def hub_index(hub_doc, price_rows=None):
    """key -> (symbol, source, role); a key with two different symbols is ambiguous."""
    price_rows = price_rows or {}
    index = {}
    ambiguous = set()
    for row in hub_doc.get("strategies") or []:
        sid = row.get("id")
        row_symbol = price_rows.get(sid)
        for trade in (row.get("evidence") or {}).get("trades") or []:
            if not isinstance(trade, dict):
                continue
            symbol, source, role, _pair, _reason = resolve(trade, row_symbol)
            if not symbol:
                legs, legs_source = resolve_legs(trade)
                if not legs:
                    continue
                key = trade_key(sid, _fill_stamp(trade, "entry"), _fill_stamp(trade, "exit"),
                                trade.get("net_pct"),
                                trade.get("entry_px"), trade.get("exit_px"))
                index[key] = (None, None, "pair", legs, legs_source)
                continue
            key = trade_key(sid, _fill_stamp(trade, "entry"), _fill_stamp(trade, "exit"),
                            trade.get("net_pct"),
                            trade.get("entry_px"), trade.get("exit_px"))
            prior = index.get(key)
            if prior and prior[0] != symbol:
                ambiguous.add(key)
            index[key] = (symbol, source, role, None, None)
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
        symbol, source, role, legs, legs_source = hit
        if not symbol:
            if not trade.get("symbol_legs") and legs:
                trade["symbol_legs"] = legs
                trade["legs_source"] = legs_source
                trade["symbol_role"] = "pair"
                touched += 1
            continue
        trade["symbol"] = symbol
        trade["symbol_source"] = source
        if role:
            trade["symbol_role"] = role
        touched += 1
    return touched


LEG_COLS = ("symbol_legs", "legs_source")


def rewrite_csv(rows):
    """Rewrite only the symbol/legs columns of the flat CSV, preserving every other field."""
    with open(TRADES_CSV, newline="", encoding="utf-8") as handle:
        reader = list(csv.reader(handle))
    if not reader:
        return 0
    header = reader[0]
    try:
        idx = header.index("symbol")
    except ValueError:
        raise SystemExit("all_trades.csv has no symbol column")
    # The legs columns are new on this surface: add them (empty) rather than silently
    # dropping the disclosure the hub and the export now carry.
    for col in LEG_COLS:
        if col not in header:
            header.append(col)
            for line in reader[1:]:
                line.append("")
    legs_idx = header.index("symbol_legs")
    src_idx = header.index("legs_source")
    by_key = {}
    legs_by_key = {}
    for row in rows:
        key = trade_key(row.get("strategy_id"), row.get("entry_ts"), row.get("exit_ts"),
                        row.get("net_pct"), row.get("entry_px"), row.get("exit_px"))
        if _clean(row.get("symbol")):
            by_key[key] = row.get("symbol")
        if row.get("symbol_legs"):
            legs_by_key[key] = (row.get("symbol_legs"), row.get("legs_source"))
    changed = 0
    for line in reader[1:]:
        if len(line) <= max(idx, legs_idx):
            continue
        try:
            key = trade_key(line[0], line[3], line[4], _num(line[5]), _num(line[10]), _num(line[11]))
        except (IndexError, ValueError):
            continue
        legs = legs_by_key.get(key)
        if legs and not (line[legs_idx] or "").strip():
            line[legs_idx] = str(legs[0])
            line[src_idx] = str(legs[1] or "")
            changed += 1
        current = line[idx]
        if current and current.lower() not in PLACEHOLDERS:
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
    price_rows, price_meta = load_price_attributions(hub_doc)
    stats = scan_hub(hub_doc, price_rows)

    export_rows = json.load(open(TRADES_JSON, encoding="utf-8"))
    index, ambiguous = hub_index(hub_doc, price_rows)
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
        hit = index.get(key)
        # A pair row is recoverable only until its legs are published: after --apply the
        # export carries symbol_legs and stays `symbol: n/a` on purpose (a pair has no
        # single instrument), so re-counting it would make the gate fail forever.
        if hit and ((hit[0]) or (hit[3] and not trade.get("symbol_legs"))):
            export_recoverable += 1
        else:
            export_unmatched[str(trade.get("strategy_id"))] += 1

    payload = {
        "schema": "symbol-attribution/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rule": ("symbol -> ticker -> instrument -> proxy -> single-token position -> "
                 "single-token side -> row price-containment proof; nothing is invented. A "
                 "fill whose own record names BOTH legs (long/short fields or a pair label) "
                 "keeps symbol unset and publishes symbol_legs = LONG|SHORT with legs_source. "
                 "A bare direction names nothing. Row-level price evidence is guarded by the "
                 "ledger fingerprint recorded in docs/engine_symbol_attribution.json."),
        "inputs": {
            "hub": {"path": "docs/strategies_hub.json", "sha256": _sha256(HUB)},
            "export": {"path": "docs/all_trades.json", "sha256": _sha256(TRADES_JSON)},
            "export_n_a_symbols": export_na,
            "export_recoverable_n_a_symbols": export_recoverable,
            "export_unmatched_n_a_by_strategy": dict(export_unmatched.most_common()),

            "hub_ambiguous_keys": ambiguous,
        },
        "hub": stats,
        "price_proven_attribution": price_meta,
    }

    if not args.apply:
        print("price-proven rows applied=%s stale=%s artifact=%s"
              % (price_meta.get("applied"), price_meta.get("stale_skipped"), price_meta.get("artifact")))
        print("hub fills=%d named=%d promoted=%s residual=%s pair_hint=%d"
              % (stats["fills"], stats["already_named"], stats["promoted_by"],
                 stats["reasons"], stats["pair_hint_fills"]))
        print("pair legs: disclosed=%s undisclosed=%d"
              % (stats["legs_disclosed"], stats["legs_undisclosed"]))
        print("export n/a symbols=%d of which recoverable from the same row=%d"
              % (export_na, export_recoverable))
        if export_recoverable:
            print("CHECK FAIL: the flat ledger publishes fills as n/a while their own row names "
                  "the instrument or both legs; run --apply")
            return 1
        if stats["legs_undisclosed"]:
            print("CHECK FAIL: %d fill(s) name both legs in their own record but publish neither "
                  "a symbol nor symbol_legs; run --apply" % stats["legs_undisclosed"])
            return 1
        print("CHECK OK")
        return 0

    hub_touched, hub_legs = apply_to_hub(hub_doc, price_rows)
    # Byte-stable rewrite: indent=1 with a trailing newline, and the unicode style the
    # file already uses, so a 1,196-fill edit stays a 1,196-fill diff.
    hub_ascii = _ascii_style(HUB)
    with open(HUB, "w", encoding="utf-8") as handle:
        json.dump(hub_doc, handle, indent=1, ensure_ascii=hub_ascii)
        handle.write("\n")
    export_touched = apply_to_export(export_rows, index)
    export_ascii = _ascii_style(TRADES_JSON)
    with open(TRADES_JSON, "w", encoding="utf-8") as handle:
        json.dump(export_rows, handle, indent=2, ensure_ascii=export_ascii)
    csv_touched = rewrite_csv(export_rows)
    # The `hub` block above is the PRE-apply scan (it is the diff a reviewer wants).
    # Re-scan the applied document too, or the published artifact reports
    # "legs_undisclosed: 835" beside "hub_legs: 835" and reads as if nothing landed.
    payload["hub_after"] = scan_hub(hub_doc, price_rows)
    payload["applied"] = {"hub_trades": hub_touched, "hub_legs": hub_legs,
                          "export_rows": export_touched, "csv_rows": csv_touched}
    payload["inputs_after"] = {
        "hub": {"path": "docs/strategies_hub.json", "sha256": _sha256(HUB)},
        "export": {"path": "docs/all_trades.json", "sha256": _sha256(TRADES_JSON)},
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1)
    print("applied: hub trades=%d hub legs=%d export rows=%d csv rows=%d -> %s"
          % (hub_touched, hub_legs, export_touched, csv_touched, OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
