#!/usr/bin/env python3
"""Standalone anchor-stamp CI gate.

Verifies that the four anchor rows in docs/strategies_hub.json carry the
canonical benchmark stamps.  Designed to run on ubuntu-latest with no fte
repo / SPY cache — it only reads the hub JSON and compares stored values
against fixed constants within a 0.10 pp tolerance.

Canonical values (from origin/main's fixed generator, HERMES-N07/PC-09/BOND
LAGS benchmarks, ETF-SWEEP-1 BEATS benchmark):
  HERMES-N07: 8.6 LAGS_BENCHMARK
  PC-09:      11.9 LAGS_BENCHMARK
  BOND_TLT_TREND: 8.7 LAGS_BENCHMARK
  ETF-SWEEP-1: 9.0 BEATS_BENCHMARK

Exits non-zero on any mismatch — causing the GitHub Pages deploy to fail.
"""

import json
import sys

CANONICAL = {
    "HERMES-N07":  {"bench": 8.6,  "verdict": "LAGS_BENCHMARK"},
    "PC-09":       {"bench": 11.9, "verdict": "LAGS_BENCHMARK"},
    "BOND_TLT_TREND": {"bench": 8.7,  "verdict": "LAGS_BENCHMARK"},
    "ETF-SWEEP-1":   {"bench": 9.0,  "verdict": "BEATS_BENCHMARK"},
}

TOLERANCE = 0.10  # percentage points


def load_hub(hub_path):
    """Load strategies_hub.json; return None if missing."""
    try:
        with open(hub_path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"HUB FILE MISSING: {hub_path}", file=sys.stderr)
        sys.exit(1)


def check_anchors(hub):
    """Return list of failure dicts; empty means all pass."""
    failures = []
    strategies = hub.get("strategies", [])
    rows = {s.get("id"): s for s in strategies}

    for aid, spec in CANONICAL.items():
        row = rows.get(aid)
        if row is None:
            failures.append({
                "anchor": aid,
                "status": "MISSING_ROW",
                "stored_bench": "",
                "stored_verdict": "",
                "expected_bench": spec["bench"],
                "expected_verdict": spec["verdict"],
            })
            continue

        # Extract stored benchmark value
        bench_stored = None
        bench_obj = row.get("benchmark")
        if bench_obj and isinstance(bench_obj, dict):
            bench_stored = bench_obj.get("bench_ann_pct")

        verdict_stored = None
        if bench_obj and isinstance(bench_obj, dict):
            verdict_stored = bench_obj.get("verdict")

        # Compare benchmark value within tolerance
        bench_ok = False
        if bench_stored is not None:
            try:
                diff = abs(float(bench_stored) - spec["bench"])
                bench_ok = diff <= TOLERANCE
            except (ValueError, TypeError):
                bench_ok = False
        else:
            bench_ok = False

        # Compare verdict exactly
        verdict_ok = (verdict_stored == spec["verdict"]) if verdict_stored is not None else False

        if not bench_ok or not verdict_ok:
            failures.append({
                "anchor": aid,
                "status": "MISMATCH",
                "stored_bench": str(bench_stored) if bench_stored is not None else "",
                "stored_verdict": str(verdict_stored) if verdict_stored is not None else "",
                "expected_bench": spec["bench"],
                "expected_verdict": spec["verdict"],
                "stored_diff_pp": abs(float(bench_stored) - spec["bench"]) if bench_stored is not None else None,
            })

    return failures


def print_table(failures):
    """Print a table of anchor statuses."""
    headers = ["Anchor", "Status", "Stored Bench", "Stored Verdict", "Expected Bench", "Expected Verdict", "Diff (pp)"]
    # Simple column-aligned print
    widths = [10, 10, 14, 16, 15, 16, 10]

    def fmt_row(cells):
            items = [str(c) for c in cells]
            padded = []
            for i, it in enumerate(items):
                padded.append(f"{it:<{widths[i]}}")
            return " | ".join(padded)

    print(f"\n{'Anchor Stamp CI Gate Report'.center(sum(widths) + 3 * (len(widths) - 1))}")
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))
    print(fmt_row(headers))
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))

    if not failures:
        # Print all anchors as "OK"
        for aid in CANONICAL:
            row = [aid, "OK", str(CANONICAL[aid]["bench"]), CANONICAL[aid]["verdict"],
                   str(CANONICAL[aid]["bench"]), CANONICAL[aid]["verdict"], "0.00"]
            print(fmt_row(row))
    else:
        for f in failures:
            diff_str = f"{f.get('stored_diff_pp', ''):.2f}" if f.get('stored_diff_pp') is not None else ""
            row = [f["anchor"], f["status"], f["stored_bench"], f["stored_verdict"],
                   str(f["expected_bench"]), f["expected_verdict"], diff_str]
            print(fmt_row(row))

    print("-" * (sum(widths) + 3 * (len(widths) - 1)))
    if failures:
        print(f"ANCHOR STAMP FAILURES DETECTED ({len(failures)}/{len(CANONICAL)})")
    else:
        print("All anchor stamps verified: OK")


def main():
    hub_path = sys.argv[1] if len(sys.argv) > 1 else "docs/strategies_hub.json"

    hub = load_hub(hub_path)
    failures = check_anchors(hub)
    print_table(failures)

    if failures:
        sys.exit(1)
    print("All anchor stamps verified: OK")
    sys.exit(0)


if __name__ == "__main__":
    main()