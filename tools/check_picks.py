#!/usr/bin/env python3
"""The active-pick TRACKER: enforce each leg's bracket and publish the corrected book.

Why this exists: the tracker used to print ``picks.length`` as "open positions" and hand-
maintain a ``summary`` block. That counted the FOREX-F3 USD-basket memo (no entry price, no
stop) as a position (12 instead of 11) and counted SPY's three legs as three positions
instead of one instrument at 27.3% of the book. The stale ``summary.mean_pnl_pct`` (-2.824)
came from summing all 12 rows' pnl and dividing by the 11 *priced* rows on an older mark.

This tool now runs the aggregation stage in ``tools/live_picks_book.py`` and writes the
derived book into ``docs/data/live_picks_tracker.json``:

  * ``summary.positions`` is the LEG count (11), not the row count (12);
  * ``summary.instruments`` is the distinct-symbol count (9);
  * ``summary.mean_pnl_pct`` is the mean over legs, recomputed every run;
  * every leg carries ``action`` = EXIT | HOLD, decided on the daily close through
    ``stop_px`` (entry - 2*atr14) and stamped with ``action_basis``;
  * ``book`` / ``post_exit`` / ``by_instrument`` / ``excluded`` / ``cash_hurdle`` are
    written so the page and any downstream consumer stop re-deriving them from raw rows.

The old 12-row headline path is DEAD: ``legacy_row_view()`` in live_picks_book.py exists only
to reproduce the -2.824 bug in tests, is never called here, and is not written to the file.

Rules
  * a row without a numeric entry_px is a non-position memo (the USD basket), excluded from
    every count and every mean - not a schema violation;
  * a leg's stop is the canonical ``stop_px``; ``sl_px`` is retained for audit only (D-b) and
    never governs the action;
  * ``--close`` optionally records the assumed fill on an EXIT leg (status, exit_px=stop_px),
    using the canonical stop. It is off by default: the action field is the record.
Nothing here is a real fill; assumed fills are flagged ``assumed_fill=true``.

Usage
  python tools/check_picks.py                                  # live file, rewrite it
  python tools/check_picks.py --ref a892cac --out - --expect-pinned   # reproducible book
  python tools/check_picks.py --ref a892cac --out /tmp/tracker.json   # write elsewhere
  python tools/check_picks.py --legacy-view                    # DEAD diagnostic only

Exit codes
  0  book derived and written; no leg-level schema violations
  1  a leg has no stop/mark (reported in schema_violations), or --expect-pinned failed
  2  the source could not be read
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from live_picks_book import (  # noqa: E402
    PINNED_REF,
    SOURCE_PATH,
    derive_book,
    invariant_failures,
    is_num,
    legacy_row_view,
    load_source,
    pinned_failures,
    summarize,
)

NOW = datetime.datetime.now(datetime.timezone.utc)


def _leg_rows(data: dict) -> tuple[list[dict], list[dict]]:
    """Split picks[] into legs and non-position rows (spec SS1)."""
    rows = data.get("picks", []) or []
    legs = [r for r in rows if is_num(r.get("entry_px"))]
    nonpos = [r for r in rows if not is_num(r.get("entry_px"))]
    return legs, nonpos


def annotate_rows(data: dict, book: dict, close: bool = False) -> list[dict]:
    """Write the canonical per-leg fields onto the source rows, in file order.

    The derived legs are zipped with the source rows by leg_id; a non-position row gets no
    action at all. Returns the real schema violations (a leg with no stop or no mark).
    """
    violations: list[dict] = []
    for row in data.get("picks", []) or []:
        if not is_num(row.get("entry_px")):
            # Non-position memo: never given an action, never closed.
            row.pop("action", None)
            row.pop("action_basis", None)
            row.pop("breach_kind", None)
            continue
        # Match the canonical leg by identity; fall back to position for duplicate oddities.
        leg = next((l for l in book["positions"]
                    if l["symbol"] == row.get("symbol")
                    and l["strategy"] == row.get("strategy")
                    and l["entry_px"] == row.get("entry_px")), None)
        if leg is None:
            violations.append({"symbol": row.get("symbol"), "strategy": row.get("strategy"),
                               "why": "leg could not be canonicalised"})
            continue
        row["stop_px"] = leg["stop_px"]
        if is_num(leg.get("target_px")):
            row["target_px"] = leg["target_px"]
        row["margin_to_stop_px"] = leg["margin_to_stop_px"]
        row["breach_kind"] = leg["breach_kind"]
        row["action"] = leg["action"]          # EXIT | HOLD, exactly two values
        row["action_basis"] = leg["action_basis"]
        if not is_num(leg.get("stop_px")):
            violations.append({"symbol": leg["symbol"], "strategy": leg["strategy"],
                               "why": "no stop_px - the action cannot be evaluated"})
        if not is_num(leg.get("mark_px")):
            violations.append({"symbol": leg["symbol"], "strategy": leg["strategy"],
                               "why": "no mark_px - the close cannot be evaluated"})
        if close and leg["action"] == "EXIT":
            # Optional enforcement: record the assumed fill at the canonical stop.
            row["status"] = "CLOSED_STOP_ASSUMED"
            row["exit_px"] = leg["stop_px"]
            row["exit_note"] = f"close {row.get('mark_date')} at or below stop {leg['stop_px']}"
            row["assumed_fill"] = True
            row["closed_utc"] = NOW.isoformat(timespec="seconds")
    return violations


BETA_SYMBOLS = ("SPY", "QQQ", "DIA", "IWM", "EFA", "EEM")


def market_beta_exposure(legs, book_block, cash_hurdle=None):
    """The share of the book that is broad-index beta rather than strategy edge.

    A reader who takes the headline mean as strategy performance is reading a market
    return: these are index instruments, so their contribution is beta, not skill.
    """
    is_beta = [l for l in legs if str(l.get("symbol", "")).upper() in BETA_SYMBOLS]
    ex_beta = [l for l in legs if str(l.get("symbol", "")).upper() not in BETA_SYMBOLS]
    beta_pnls = [l["pnl_pct"] for l in is_beta if is_num(l.get("pnl_pct"))]
    ex_pnls = [l["pnl_pct"] for l in ex_beta if is_num(l.get("pnl_pct"))]
    hurdle = cash_hurdle
    if isinstance(hurdle, dict):
        hurdle = hurdle.get("pct")
    if hurdle is None:
        hurdle = book_block.get("cash_hurdle")
        if isinstance(hurdle, dict):
            hurdle = hurdle.get("pct")
    n_legs = len(legs) or 1
    beta_inst = {str(l.get("symbol", "")).upper() for l in is_beta}
    all_inst = {str(l.get("symbol", "")).upper() for l in legs} or {""}
    beta_mean = round(sum(beta_pnls) / len(beta_pnls), 3) if beta_pnls else None
    ex_mean = round(sum(ex_pnls) / len(ex_pnls), 3) if ex_pnls else None
    return {
        "definition": ("broad-index beta = " + ", ".join(BETA_SYMBOLS)
                       + "; a leg in any of these is market exposure, not strategy edge"),
        "symbols": sorted(beta_inst),
        "legs": len(is_beta),
        "share_of_legs_pct": round(100 * len(is_beta) / n_legs, 1),
        "instruments": len(beta_inst),
        "share_of_instruments_pct": round(100 * len(beta_inst) / len(all_inst), 1),
        "beta_mean_pnl_pct": beta_mean,
        "ex_beta_mean_pnl_pct": ex_mean,
        "ex_beta_excess_vs_cash_pp": (round(ex_mean - hurdle, 3)
                                      if ex_mean is not None and is_num(hurdle) else None),
        "book_mean_pnl_pct": book_block.get("mean_pnl_pct"),
        "reading": ("%d of %d legs (%s%%) are broad index ETFs averaging %s%%. The headline is largely "
                    "a disguised market return; quote the ex-beta line (%s%%) for strategy performance."
                    % (len(is_beta), len(legs), round(100 * len(is_beta) / n_legs, 1), beta_mean, ex_mean)),
    }


def derive_summary(data: dict, book: dict) -> dict:
    """The derived summary block. Every number comes from the book, none is hand-entered."""
    b, post = book["book"], book["post_exit"]
    legs = book["positions"]
    pnls = [l["pnl_pct"] for l in legs if is_num(l.get("pnl_pct"))]
    winners = sum(1 for p in pnls if p > 0)
    losers = sum(1 for p in pnls if p < 0)
    flat = len(pnls) - winners - losers
    best = max(legs, key=lambda l: l["pnl_pct"]) if legs else None
    worst = min(legs, key=lambda l: l["pnl_pct"]) if legs else None
    return {
        "positions": b["n_legs"],                     # legs, not rows (was 12)
        "instruments": b["n_instruments"],            # distinct symbols (9)
        "priced": len(pnls),
        "excluded_rows": b["n_excluded_rows"],
        "mean_pnl_pct": b["mean_pnl_pct"],
        "weighted_mean_pnl_pct": b["weighted_mean_pnl_pct"],
        "excess_vs_cash_pp": b["excess_vs_cash_pp"],
        "winners": winners,
        "losers": losers,
        "flat": flat,
        "n_exit": b["n_exit"],
        "n_hold": b["n_hold"],
        "stop_breached": sorted({l["symbol"] for l in legs if l["action"] == "EXIT"}),
        "best": {"symbol": best["symbol"], "pnl_pct": best["pnl_pct"]} if best else None,
        "worst": {"symbol": worst["symbol"], "pnl_pct": worst["pnl_pct"]} if worst else None,
        "action_rule": "EXIT iff daily close <= stop_px (entry - 2*atr14); see action_basis",
        "post_exit": {
            "n_survivors": post["n_survivors"],
            "mean_pnl_pct": post["mean_pnl_pct"],
            "realised_on_exits_mean_pct": post["realised_on_exits_mean_pct"],
            "blended_headline_allowed": post["blended_headline_allowed"],
            "note": "exits and survivors are reported separately; a blend is flattered by carried losers",
        },
        "market_beta_exposure": market_beta_exposure(legs, b, book.get("cash_hurdle")),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--source", help=f"tracker JSON path (default {SOURCE_PATH})")
    src.add_argument("--ref", help=f"git ref of a pinned snapshot (default {PINNED_REF}); "
                                   "'live' means the working file")
    ap.add_argument("--out", help="write the updated tracker here; '-' prints JSON to stdout "
                                  "(default: rewrite the source file)")
    ap.add_argument("--close", action="store_true",
                    help="record assumed fills on EXIT legs at the canonical stop")
    ap.add_argument("--expect-pinned", action="store_true",
                    help=f"fail unless the derived book matches the SS4.2 values of {PINNED_REF}")
    ap.add_argument("--legacy-view", action="store_true",
                    help="print the DEAD 12-row view and exit (never written)")
    ap.add_argument("--json", action="store_true", help="print the updated tracker JSON")
    args = ap.parse_args(argv)

    try:
        if args.ref and args.ref != "live":
            data = load_source(ref=args.ref)
            label = f"ref {args.ref}"
        else:
            data = load_source(path=args.source)
            label = args.source or SOURCE_PATH
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read source: {exc}", file=sys.stderr)
        return 2

    if args.legacy_view:
        print(json.dumps(legacy_row_view(data), indent=2))
        return 0

    book = derive_book(data)
    violations = annotate_rows(data, book, close=args.close)
    summary = derive_summary(data, book)

    # Publish the derived blocks on the tracker so no reader has to count raw rows.
    data["book"] = book["book"]
    data["post_exit"] = book["post_exit"]
    data["cash_hurdle"] = book["cash_hurdle"]
    data["by_instrument"] = book["by_instrument"]
    data["excluded"] = book["excluded"]
    data["summary"] = summary
    data["checked_utc"] = NOW.isoformat(timespec="seconds")
    data["check_summary"] = {
        "legs": book["book"]["n_legs"],
        "instruments": book["book"]["n_instruments"],
        "rows": book["book"]["n_rows"],
        "excluded": book["book"]["n_excluded_rows"],
        "schema_violations": len(violations),
        "rule": "action = EXIT iff daily close <= stop_px; non-position rows are excluded",
    }
    data["schema_violations"] = violations

    fails = invariant_failures(book, label)
    if args.expect_pinned:
        fails += pinned_failures(book)

    if args.out == "-":
        # Pure JSON on stdout so the tracker can be piped; the human summary goes to stderr.
        print(json.dumps(data, indent=1))
        print(f"source: {label} (as_of {data.get('as_of_utc')})", file=sys.stderr)
        print(summarize(book), file=sys.stderr)
    else:
        out_path = args.out or (args.source or SOURCE_PATH)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=1)
            fh.write("\n")
        print(f"wrote {out_path}", file=sys.stderr)
        print(f"source: {label} (as_of {data.get('as_of_utc')})")
        print(summarize(book))

    for v in violations:
        print(f"VIOLATION: {v}")
    for f in fails:
        print(f"FAIL {f}", file=sys.stderr)
    return 1 if (violations or fails) else 0


if __name__ == "__main__":
    sys.exit(main())
