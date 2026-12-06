#!/usr/bin/env python3
"""Asset-class verdicts under the tradeable next-open fill convention.

Per-strategy gaps come from docs/convention_recompute__paid.json and are joined to
docs/strategies.json by strategy id to recover asset_class and mean net return.
Both inputs are read-only; only convention_class_verdicts__b.json is written.
"""
from __future__ import annotations

import collections
import datetime
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
RECOMPUTE_JSON = os.path.join(DOCS, "convention_recompute__paid.json")
STRATEGIES_JSON = os.path.join(DOCS, "strategies.json")
OUT_JSON = os.path.join(DOCS, "convention_class_verdicts__b.json")


def r2(x):
    return round(float(x), 2) if x is not None else None


def r4(x):
    return round(float(x), 4) if x is not None else None


def header():
    return ("%-11s %9s %14s %20s %19s %13s %13s %10s %s" % (
        "CLASS", "STRATEGIES", "MEDIAN_GAP_BPS", "WMEAN_GAP_BPS",
        "SHARE_POS_AFTER_%", "MEAN_NET_BEFORE", "MEAN_NET_AFTER", "FLIPPED", "VERDICT"))


def fmt_table(classes):
    lines = [header(), "-" * len(header())]
    for cls, rec in classes.items():
        lines.append("%-11s %9d %14s %20s %19s %13s %13s %10s %s" % (
            cls,
            rec["strategies"],
            "-" if rec["median_gap_bps"] is None else "%14.2f" % rec["median_gap_bps"],
            "-" if rec["weighted_mean_gap_bps"] is None else "%20.2f" % rec["weighted_mean_gap_bps"],
            "-" if rec["share_positive_after_gap"] is None else "%19.2f" % rec["share_positive_after_gap"],
            "-" if rec["mean_net_pct_before"] is None else "%13.4f" % rec["mean_net_pct_before"],
            "-" if rec["mean_net_pct_after_gap"] is None else "%13.4f" % rec["mean_net_pct_after_gap"],
            "YES" if rec["flipped_sign"] else ("NO" if rec["stays_positive_after_gap"] is not None else "-"),
            rec["verdict"],
        ))
    return "\n".join(lines)

def main():
    with open(RECOMPUTE_JSON, encoding="utf-8") as fh:
        recompute = json.load(fh)
    with open(STRATEGIES_JSON, encoding="utf-8") as fh:
        hub = json.load(fh)

    rows_by_id = {row["id"]: row for row in hub["rows"]}
    class_perf = hub.get("class_performance", {})
    all_classes = sorted({row["asset_class"] for row in hub["rows"] if row.get("asset_class")})

    by_class = collections.defaultdict(list)
    for sid, gap_rec in recompute["strategies"].items():
        row = rows_by_id.get(sid)
        if row is None or not row.get("asset_class"):
            continue
        if (gap_rec.get("median_gap_bps") is None
                or gap_rec.get("mean_gap_bps") is None
                or not gap_rec.get("n_matched")):
            continue
        by_class[row["asset_class"]].append((sid, gap_rec, row))

    classes = {}
    for cls in all_classes:
        items = by_class.get(cls, [])
        perf = class_perf.get(cls, {})
        mean_before = perf.get("mean_net_pct")
        strategies_in_class = perf.get("strategies")

        if items:
            med_gaps = [g["median_gap_bps"] for _, g, _ in items]
            matched = sum(g["n_matched"] for _, g, _ in items)
            median_gap = r2(statistics.median(med_gaps))
            weighted_mean_gap = r2(
                sum(g["mean_gap_bps"] * g["n_matched"] for _, g, _ in items) / matched
            ) if matched else None
            share_pos = r2(
                100.0 * sum(
                    1 for _, g, row in items
                    if float(row.get("mean_net_pct_per_trade") or 0.0) - g["median_gap_bps"] / 100.0 > 0.0
                ) / len(items)
            )
            joined_equal_mean = statistics.mean(
                float(row.get("mean_net_pct_per_trade") or 0.0) for _, _, row in items)
            joined_weighted_mean = (
                sum(float(row.get("mean_net_pct_per_trade") or 0.0) * g["n_matched"]
                    for _, g, row in items) / matched if matched else None)
        else:
            matched = 0
            median_gap = weighted_mean_gap = share_pos = None
            joined_equal_mean = joined_weighted_mean = None

        mean_after = r4(mean_before - median_gap / 100.0) if mean_before is not None and median_gap is not None else None
        stays_pos = (mean_after > 0) if mean_after is not None else None
        flipped = bool(mean_before is not None and mean_before > 0 and mean_after is not None and mean_after <= 0)

        if not items:
            verdict = "NO_RECOMPUTED_GAPS"
        elif flipped:
            verdict = "FLIPS_NEGATIVE"
        elif stays_pos:
            verdict = "STAYS_POSITIVE"
        else:
            verdict = "NEGATIVE_BEFORE_AND_AFTER"

        classes[cls] = {
            "asset_class": cls,
            "strategies": len(items),
            "strategies_in_class": strategies_in_class,
            "matched_trades": matched,
            "median_gap_bps": median_gap,
            "weighted_mean_gap_bps": weighted_mean_gap,
            "share_positive_after_gap": share_pos,
            "mean_net_pct_before": r4(mean_before),
            "mean_net_pct_after_gap": mean_after,
            "stays_positive_after_gap": stays_pos,
            "flipped_sign": flipped,
            "verdict": verdict,
            "joined_only_mean_net_pct_equal_weight": r4(joined_equal_mean),
            "joined_only_mean_net_pct_trade_weighted": r4(joined_weighted_mean),
        }

    flipped_classes = sorted(c for c, v in classes.items() if v["flipped_sign"])
    table = fmt_table(classes)

    payload = {
        "schema": "convention-class-verdicts/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source": {
            "gaps": "docs/convention_recompute__paid.json (strategy -> mean/median gap bps, n_matched)",
            "strategy_metadata": "docs/strategies.json (rows joined by id for asset_class; class_performance for canonical class mean net pct)",
            "gap_definition": recompute.get("config", {}).get("gap_definition"),
            "input_file_not_modified": True,
        },
        "methodology": {
            "strategies": "count of recomputed strategies with a usable (non-null) median gap and n_matched > 0, joined to strategies.json by id",
            "median_gap_bps": "median of those strategies' median_gap_bps",
            "weighted_mean_gap_bps": "n_matched-weighted mean of those strategies' mean_gap_bps",
            "share_positive_after_gap": "percent of those strategies with mean_net_pct_per_trade - own median_gap_bps/100 > 0",
            "mean_net_pct_before": "class_performance.mean_net_pct from strategies.json (canonical class verdict mean)",
            "mean_net_pct_after_gap": "mean_net_pct_before - median_gap_bps/100",
            "flipped_sign": "mean_net_pct_before > 0 and mean_net_pct_after_gap <= 0",
        },
        "classes": classes,
        "flipped_classes": flipped_classes,
        "summary": {
            "classes": len(classes),
            "classes_with_recomputed_gaps": sum(1 for v in classes.values() if v["strategies"]),
            "strategies_aggregated": sum(v["strategies"] for v in classes.values()),
            "matched_trades_aggregated": sum(v["matched_trades"] for v in classes.values()),
            "classes_staying_positive": sorted(c for c, v in classes.items() if v["stays_positive_after_gap"]),
            "classes_flipped_negative": flipped_classes,
        },
        "table": table,
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")

    print("=== ASSET-CLASS VERDICTS: TRADEABLE NEXT-OPEN FILL CONVENTION ===")
    print(table)
    print()
    print("CLASSES THAT FLIP SIGN AFTER MEDIAN GAP:", ", ".join(flipped_classes) if flipped_classes else "NONE")
    print("WROTE:", OUT_JSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
