#!/usr/bin/env python3
"""The flat CSV and the flat JSON must be the same ledger, or one of them is lying.

docs/all_trades.json and docs/all_trades.csv are two publications of one ledger. They
drifted: the CSV carried the PRE-restatement cost (a flat 5 bps) while the JSON carried
each row's declared round-trip cost, so 4,374 fills published a better return in the CSV
than in the ledger of record (HERMES-N01 44.5455 vs 44.4955 at a declared 10 bps; OP-10
0.826 vs 0.656 at a declared 25 bps). A reader who downloads the CSV gets numbers the
site's hub contradicts.

This tool is the parity gate and the repair:

  --check   compare the two artifacts fill-by-fill and exit 1 on any disagreement.
            Identity resolves across the date key families (entry_ts / entry_date /
            entry_utc) exactly as the hub's own readers do, so a key-family difference
            is never reported as a missing row.
  --write   regenerate the CSV from the JSON (JSON is the restated ledger: it agrees
            with the hub on 105,014 of 105,029 keyed fills), then re-verify.

Both directions are checked: a JSON fill missing from the CSV and a CSV fill missing
from the JSON are separate counters, and a net_pct disagreement is a third.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
TRADES_JSON = os.path.join(DOCS, "all_trades.json")
TRADES_CSV = os.path.join(DOCS, "all_trades.csv")

COLS = ["strategy_id", "symbol", "side", "entry_ts", "exit_ts", "net_pct", "gross_pct",
        "cost_bps_rt", "exit_reason", "hold_days", "entry_px", "exit_px", "lev", "tier"]

DATE_KEYS = ("entry_ts", "entry_date", "entry_utc")
EXIT_KEYS = ("exit_ts", "exit_date", "exit_utc")


def _date(value):
    if value is None:
        return ""
    text = str(value).strip()
    return text[:10] if len(text) >= 10 else text


def _first(trade, keys):
    for key in keys:
        if trade.get(key):
            return _date(trade.get(key))
    return ""


def identity(strategy_id, entry, exit_):
    return (str(strategy_id), _date(entry), _date(exit_))


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_json_rows():
    return json.load(open(TRADES_JSON, encoding="utf-8"))


def load_csv_rows():
    with open(TRADES_CSV, newline="", encoding="utf-8") as handle:
        reader = list(csv.reader(handle))
    if not reader:
        return [], []
    header = reader[0]
    return header, reader[1:]


def compare(json_rows, csv_header, csv_rows):
    pos = {name: i for i, name in enumerate(csv_header)}
    need = ("strategy_id", "entry_ts", "exit_ts", "net_pct")
    missing_cols = [c for c in need if c not in pos]
    if missing_cols:
        raise SystemExit("all_trades.csv is missing columns: %s" % ", ".join(missing_cols))

    jmap = collections.defaultdict(list)
    for row in json_rows:
        jmap[identity(row.get("strategy_id"), _first(row, DATE_KEYS), _first(row, EXIT_KEYS))].append(row)

    stats = {"csv_rows": len(csv_rows), "json_rows": len(json_rows),
             "matched": 0, "net_pct_disagreements": 0, "symbol_disagreements": 0,
             "csv_only": 0, "json_only": 0,
             "by_strategy": collections.Counter(), "cost_bps_deltas": collections.Counter()}
    seen = set()
    for line in csv_rows:
        if len(line) < len(csv_header):
            continue
        entry = _date(line[pos["entry_ts"]])
        exit_ = _date(line[pos["exit_ts"]])
        key = identity(line[pos["strategy_id"]], entry, exit_)
        cands = jmap.get(key)
        if not cands:
            stats["csv_only"] += 1
            stats["by_strategy"][line[pos["strategy_id"]]] += 1
            continue
        seen.add(key)
        csv_net = _num(line[pos["net_pct"]])
        nets = [r.get("net_pct") for r in cands if r.get("net_pct") is not None]
        ok = bool(nets) and any(csv_net is not None and abs(float(n) - csv_net) < 5e-4 for n in nets)
        if not ok:
            stats["net_pct_disagreements"] += 1
            stats["by_strategy"][line[pos["strategy_id"]]] += 1
            if "cost_bps_rt" in pos:
                csv_cost = _num(line[pos["cost_bps_rt"]])
                json_costs = {r.get("cost_bps_rt") for r in cands}
                if csv_cost is not None and len(json_costs) == 1:
                    only = next(iter(json_costs))
                    if only is not None:
                        stats["cost_bps_deltas"]["%s->%s" % (int(csv_cost), int(only))] += 1
        else:
            stats["matched"] += 1
        if "symbol" in pos:
            csv_sym = (line[pos["symbol"]] or "").strip()
            jsyms = {(r.get("symbol") or "") for r in cands}
            if csv_sym and csv_sym.lower() not in ("n/a", "na", "none") and csv_sym not in jsyms:
                stats["symbol_disagreements"] += 1
    stats["json_only"] = len(set(jmap) - seen)
    stats["by_strategy"] = dict(stats["by_strategy"].most_common(20))
    stats["cost_bps_deltas"] = dict(stats["cost_bps_deltas"].most_common(10))
    return stats


def write_csv(json_rows):
    tmp = TRADES_CSV + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLS)
        for row in json_rows:
            writer.writerow([
                row.get("strategy_id") or "",
                row.get("symbol") or "n/a",
                row.get("side") or "",
                _first(row, DATE_KEYS),
                _first(row, EXIT_KEYS),
                "" if row.get("net_pct") is None else row.get("net_pct"),
                "" if row.get("gross_pct") is None else row.get("gross_pct"),
                "" if row.get("cost_bps_rt") is None else row.get("cost_bps_rt"),
                row.get("exit_reason") or "",
                "" if row.get("hold_days") is None else row.get("hold_days"),
                "" if row.get("entry_px") is None else row.get("entry_px"),
                "" if row.get("exit_px") is None else row.get("exit_px"),
                "" if row.get("lev") is None else row.get("lev"),
                row.get("tier") or "",
            ])
    os.replace(tmp, TRADES_CSV)
    return len(json_rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    json_rows = load_json_rows()
    if args.write:
        written = write_csv(json_rows)
        print("rewrote %s from the JSON ledger: %d rows" % (TRADES_CSV, written))
        json_rows = load_json_rows()
    header, rows = load_csv_rows()
    stats = compare(json_rows, header, rows)
    print("flat-ledger parity: csv=%d json=%d matched=%d net_pct_disagree=%d "
          "symbol_disagree=%d csv_only=%d json_only=%d"
          % (stats["csv_rows"], stats["json_rows"], stats["matched"],
             stats["net_pct_disagreements"], stats["symbol_disagreements"],
             stats["csv_only"], stats["json_only"]))
    if stats["cost_bps_deltas"]:
        print("  cost_bps csv->json on disagreeing fills: %s" % stats["cost_bps_deltas"])
    if stats["by_strategy"]:
        print("  worst strategies: %s" % list(stats["by_strategy"].items())[:8])
    bad = stats["net_pct_disagreements"] + stats["symbol_disagreements"] + stats["csv_only"] + stats["json_only"]
    if bad:
        print("PARITY FAIL: the two flat ledgers are not the same ledger (%d disagreements)" % bad)
        return 1
    print("PARITY OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
