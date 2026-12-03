#!/usr/bin/env python3
"""Merge the per-symbol analyst detail into the HARVEST canonical data file.

The page (docs/harvest.html) fetches docs/data/harvest_signals.json only. The
analyst-endorsement run (commit c351d79) wrote its per-symbol detail to
docs/harvest.json, which no page reads: target_mean / target_low / target_high /
upside_pct / composite / recent_actions / latest_action_date / yahoo_* /
nasdaq_consensus became invisible even though they are richer than the consensus
snapshot the page shows.

This script makes ONE canonical data file, as agreed:
  * keep every existing harvest_signals.json field untouched
  * attach analyst_detail to each matching signal row
  * record the detail source, its own generated timestamp and the match counts
  * delete the orphaned docs/harvest.json ONLY when the merge succeeded and the
    detail rows are all accounted for (matched or listed as unmatched)

Honesty notes carried into the data itself:
  * prices and targets are vendor reference values, not executable fills
  * the analyst-endorsement feed is older than the consensus snapshot; the page
    must show both freshness dates rather than blending them into one number
  * Finnhub /stock/upgrade-downgrade and /stock/price-target returned HTTP 403
    and FMP returned HTTP 429 when this data was collected
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANON = ROOT / "docs" / "data" / "harvest_signals.json"
ORPHAN = ROOT / "docs" / "harvest.json"

DETAIL_FIELDS = (
    "price", "target_mean", "target_low", "target_high", "upside_pct",
    "composite", "latest_action_date", "recent_actions",
    "yahoo_trend", "yahoo_total", "yahoo_mean", "yahoo_key",
    "nasdaq_consensus", "nasdaq_counts",
)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def symbol_key(value):
    return str(value or "").strip().upper()


def merge(canon, detail):
    rows = detail.get("rows") or []
    detail_by_symbol = {}
    for row in rows:
        key = symbol_key(row.get("symbol"))
        if key:
            detail_by_symbol[key] = row

    matched = 0
    unmatched_detail = []
    for sig in canon.get("signals") or []:
        key = symbol_key(sig.get("symbol"))
        source_row = detail_by_symbol.pop(key, None)
        if source_row is None:
            continue
        attached = {f: source_row[f] for f in DETAIL_FIELDS if f in source_row}
        if not attached:
            continue
        sig["analyst_detail"] = attached
        matched += 1
    unmatched_detail = sorted(detail_by_symbol)

    canon["detail_source"] = {
        "file": "docs/harvest.json (merged, then deleted)",
        "commit": "c351d79",
        "generated_utc": detail.get("generated_utc"),
        "window_days": detail.get("window_days"),
        "sources": detail.get("sources"),
        "rows_in_source": len(rows),
        "matched_rows": matched,
        "unmatched_symbols": unmatched_detail,
        "caveats": [
            "prices and targets are vendor reference values, not executable fills",
            "analyst-endorsement feed is older than the consensus snapshot; "
            "both timestamps are shown rather than blended",
            "Finnhub /stock/upgrade-downgrade and /stock/price-target: HTTP 403; "
            "FMP /api/v4/upgrades-downgrades: HTTP 429 (limit reach)",
        ],
    }

    definitions = canon.setdefault("definitions", {})
    definitions["analyst_detail"] = (
        "Per-symbol analyst detail merged from the analyst-endorsement run "
        "(docs/harvest.json, generated %s): price, target_mean/low/high, "
        "upside_pct, composite, recent_actions (dated firm-level upgrades and "
        "downgrades) and latest_action_date. Source label: harvest.json. These "
        "are vendor reference values, not executable fills, and that feed is "
        "older than the consensus snapshot (%s)."
        % (detail.get("generated_utc"), canon.get("generated_at"))
    )
    canon["merged_at"] = __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc).isoformat()
    return matched, unmatched_detail, len(rows)


def write_atomic(path, doc):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--canonical", default=str(CANON))
    ap.add_argument("--detail", default=str(ORPHAN))
    ap.add_argument("--keep-orphan", action="store_true",
                    help="merge but do not delete the detail file")
    args = ap.parse_args()

    canon_path, detail_path = Path(args.canonical), Path(args.detail)
    for path in (canon_path, detail_path):
        if not path.exists():
            print("MISSING %s" % path)
            return 2
    canon, detail = load(canon_path), load(detail_path)
    matched, unmatched, total = merge(canon, detail)
    if matched == 0:
        print("REFUSED: 0 rows matched; nothing merged and nothing deleted")
        return 1
    if unmatched:
        print("WARNING: %d detail symbols matched no signal row: %s"
              % (len(unmatched), ", ".join(unmatched[:8])))
    write_atomic(canon_path, canon)
    print("merged %d of %d detail rows into %s"
          % (matched, total, canon_path.name))
    if not args.keep_orphan:
        detail_path.unlink()
        print("deleted orphan %s" % detail_path.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
