#!/usr/bin/env python3
"""The live picks BOOK: one implementation of the derivations in docs/data/LIVE_PICKS_SCHEMA.md.

This module is the aggregation stage the tracker was missing. It reads a
``live-picks-tracker`` JSON file (a path, or a git ref for a reproducible snapshot) and
produces the canonical ``live-picks-effective/v2`` view defined by the locked schema:

    rows (12)  ->  legs (11, numeric entry_px)  ->  instruments (9, one row per symbol)
                ->  book statistics + post-exit split + per-leg action

The important vocabulary (spec SS1) is enforced here, not in the renderer:

* a **row** is one element of ``picks[]`` and is not a position;
* a **leg** is a row with a numeric ``entry_px``;
* an **instrument** is a distinct ``symbol``; SPY's three legs collapse to one instrument;
* the ``USD basket`` row has no entry price, so it is an ``excluded`` memo, never a position.

``action`` is per leg and takes exactly two values, ``EXIT`` / ``HOLD``. It is decided on the
daily **close** (``mark_px <= stop_px``), never an intraday print, and records the close it was
decided on in ``action_basis``. The instrument rollup is deliberately three-valued
(``EXIT`` / ``HOLD`` / ``PARTIAL_EXIT``) so SPY can be one instrument with one exited leg.

This module is imported by both writers and verifiers so there is exactly one derivation:

    tools/check_picks.py                  writes the tracker's book block / action fields
    tools/verify_live_picks_effective.py  verifies the artifact against the pinned ref
    tests/test_live_picks_book.py         acceptance tests

Usage
  python tools/live_picks_book.py                            # derive from the live file
  python tools/live_picks_book.py --ref a892cac --expect-pinned
  python tools/live_picks_book.py --ref a892cac --write docs/data/live_picks_effective.json
  python tools/live_picks_book.py --ref 4e0f59d --legacy      # reproduce the old -2.824 bug

Exit codes
  0  derivation succeeded (and --expect-pinned matched, if requested)
  1  an invariant or the pinned expectation failed
  2  an input could not be read
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_REL = "docs/data/live_picks_tracker.json"
SOURCE_PATH = os.path.join(ROOT, SOURCE_REL)

SCHEMA = "live-picks-effective/v2"
PINNED_REF = "a892cac"
PINNED_AS_OF = "2026-12-07T18:56:34+00:00"
CASH_HURDLE = {
    "pct": 4.235,
    "instrument": "13-week T-bill",
    "as_of": "2026-12-07",
    "source": "docs/live_picks_audit_parent.json",
}
CASH_HURDLE_PCT = CASH_HURDLE["pct"]
LEG_ACTIONS = ("EXIT", "HOLD")

# Spec SS4.2: mark-dependent values, true only of the pinned snapshot a892cac.
EXPECTED_PINNED = {
    "n_legs": 11,
    "n_instruments": 9,
    "mean_pnl_pct": -2.972,
    "n_exit": 6,
    "n_hold": 5,
    "excess_vs_cash_pp": -7.207,
    "spy_legs": 3,
    "spy_weight_pct": 27.273,
    "post_exit_mean_pnl_pct": -0.913,
    "realised_on_exits_mean_pct": -4.689,
    "post_exit_excess_vs_cash_pp": -5.148,
}


# ----------------------------------------------------------------- helpers
def r3(x: float) -> float:
    """3 dp, half away from zero, tolerant of float dust (spec SS3)."""
    return math.copysign(round(abs(x) + 1e-12, 3), x)


def r2(x: float) -> float:
    """2 dp, half away from zero: price fields are quoted to the cent (spec SS3)."""
    return math.copysign(round(abs(x) + 1e-12, 2), x)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def close_to(a, b, tol: float = 0.001) -> bool:
    return is_num(a) and is_num(b) and abs(a - b) <= tol


def git_bin() -> str:
    """Native git. On this host /mingw64/bin/git is blocked (see memory/README)."""
    native = r"C:\Program Files\Git\cmd\git.exe"
    return native if os.path.exists(native) else "git"


def load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def git_show(ref: str, rel_path: str = SOURCE_REL) -> dict:
    out = subprocess.run(
        [git_bin(), "show", f"{ref}:{rel_path}"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise OSError(f"could not read {ref}:{rel_path}\n{out.stderr.strip()}")
    return json.loads(out.stdout)


def load_source(path: str | None = None, ref: str | None = None) -> dict:
    """Load the source tracker from a git ref (preferred for reproducibility) or a path."""
    if ref:
        return git_show(ref)
    return load_json(path or SOURCE_PATH)


def leg_id(symbol: str, strategy: str, entry_px: float) -> str:
    """Stable leg identity: symbol alone is ambiguous (3 SPY legs). Spec SS2.1."""
    raw = f"{symbol}|{strategy}|{entry_px}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]


# ----------------------------------------------------------------- derivation
def canonical_leg(row: dict) -> dict:
    """Normalise one source row to a spec v2 leg. Returns {} for a non-position row."""
    entry = row.get("entry_px")
    if not is_num(entry):
        return {}
    atr = row.get("atr14")
    stop = row.get("stop") if is_num(row.get("stop")) else (
        entry - 2 * atr if is_num(atr) else None)
    target = row.get("target") if is_num(row.get("target")) else (
        entry + 3 * atr if is_num(atr) else None)
    mark = row.get("mark_px")
    pnl = row.get("pnl_pct")
    if not is_num(pnl) and is_num(mark):
        pnl = (mark - entry) / entry * 100
    action = None
    if is_num(mark) and is_num(stop):
        action = "EXIT" if mark <= stop else "HOLD"
    src_bracket = row.get("sl_px")
    if not is_num(src_bracket):
        src_bracket = row.get("stop_px")
    return {
        "leg_id": leg_id(row.get("symbol", ""), row.get("strategy", ""), entry),
        "symbol": row.get("symbol"),
        "side": row.get("side"),
        "strategy": row.get("strategy"),
        "source": row.get("source"),
        "entry_px": entry,
        "mark_px": mark,
        "mark_date": row.get("mark_date"),
        "stop_px": stop,
        "target_px": target,
        "atr14": atr,
        "pnl_pct": pnl,
        "margin_to_stop_px": r2(mark - stop) if (is_num(mark) and is_num(stop)) else None,
        "breach_kind": ("close below stop" if action == "EXIT" else None),
        "action": action,
        "action_basis": f"close {row.get('mark_date')}" if row.get("mark_date") else None,
        "source_bracket_px": src_bracket,
        "status": row.get("status"),
    }


def derive_book(source: dict, generated: str | None = None) -> dict:
    """Reference implementation of spec SS3. Returns the canonical v2 view.

    Rows -> legs -> instruments. The book mean is over legs; the non-position row is
    excluded from every count and every mean.
    """
    rows = source.get("picks", []) or []
    legs = [leg for leg in (canonical_leg(r) for r in rows) if leg]
    excluded = []
    for r in rows:
        if not is_num(r.get("entry_px")):
            excluded.append({
                "symbol": r.get("symbol"),
                "reason": "entry_px is null - a currency-base row, not an instrument position",
                "mark_px": r.get("mark_px"),
                "pnl_field": r.get("pnl_pct"),
            })
    n_legs = len(legs)
    exits = [l for l in legs if l["action"] == "EXIT"]
    holds = [l for l in legs if l["action"] == "HOLD"]
    mean = sum(l["pnl_pct"] for l in legs) / n_legs if n_legs else 0.0

    by_inst: dict[str, list] = {}
    for l in legs:
        by_inst.setdefault(l["symbol"], []).append(l)
    instruments = []
    for sym, group in by_inst.items():
        n_exit = sum(1 for l in group if l["action"] == "EXIT")
        instruments.append({
            "symbol": sym,
            "legs": len(group),
            "leg_ids": [l["leg_id"] for l in group],
            "weight_pct": r3(100 * len(group) / n_legs) if n_legs else 0.0,
            "mean_entry": sum(l["entry_px"] for l in group) / len(group),
            "mark_px": group[0]["mark_px"],
            "mean_pnl_pct": r3(sum(l["pnl_pct"] for l in group) / len(group)),
            "exits": n_exit,
            "holds": len(group) - n_exit,
            "action": ("EXIT" if n_exit == len(group)
                       else "HOLD" if n_exit == 0 else "PARTIAL_EXIT"),
        })
    instruments.sort(key=lambda i: (-i["weight_pct"], i["symbol"]))

    top = instruments[0] if instruments else {"symbol": None, "legs": 0, "weight_pct": 0}
    return {
        "schema": SCHEMA,
        "generated": generated or datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source": SOURCE_REL,
        "source_as_of": source.get("as_of_utc"),
        "source_schema": source.get("schema"),
        "cash_hurdle": dict(CASH_HURDLE),
        "book": {
            "n_rows": len(rows),
            "n_excluded_rows": len(excluded),
            "n_legs": n_legs,
            "n_instruments": len(instruments),
            "mean_pnl_pct": r3(mean),
            "weighted_mean_pnl_pct": r3(
                sum(i["weight_pct"] * i["mean_pnl_pct"] for i in instruments) / 100
            ) if n_legs else 0.0,
            "excess_vs_cash_pp": r3(mean - CASH_HURDLE_PCT),
            "n_exit": len(exits),
            "n_hold": len(holds),
            "concentration": {
                "symbol": top["symbol"],
                "legs": top["legs"],
                "weight_pct": top["weight_pct"],
            },
        },
        "post_exit": {
            "n_survivors": len(holds),
            "mean_pnl_pct": r3(sum(l["pnl_pct"] for l in holds) / len(holds)) if holds else 0.0,
            "excess_vs_cash_pp": r3(
                sum(l["pnl_pct"] for l in holds) / len(holds) - CASH_HURDLE_PCT
            ) if holds else 0.0,
            "realised_on_exits_mean_pct": r3(
                sum(l["pnl_pct"] for l in exits) / len(exits)
            ) if exits else 0.0,
            "blended_headline_allowed": False,
        },
        "positions": legs,
        "by_instrument": instruments,
        "excluded": excluded,
    }


def legacy_row_view(source: dict) -> dict:
    """DEAD CODE PATH, retained only to reproduce and test the old bug. Do not publish.

    The old headline was computed by summing ``pnl_pct`` over *all 12 rows* (including the
    USD-basket memo with no entry price) and dividing by the count of *priced* rows (11).
    At the pre-re-mark snapshot 4e0f59d that is -31.059 / 11 = -2.8235 -> -2.824, i.e. the
    reported headline. At the pinned snapshot a892cac the correct leg mean happens to be
    -2.972 and the historical formula also prints -2.972, which is why the two bugs - the
    stale summary and the 12-row denominator - were hard to separate. The honest 12-row
    mean is ``mean_over_rows`` (-2.724 at the pinned snapshot); the honest 11-leg mean is
    -2.972. Nothing in ``derive_book`` calls this function.
    """
    rows = source.get("picks", []) or []
    pnl = [r.get("pnl_pct") for r in rows if is_num(r.get("pnl_pct"))]
    priced = [r for r in rows if is_num(r.get("entry_px"))]
    total = sum(pnl)
    return {
        "dead": True,
        "n_rows": len(rows),
        "n_priced_rows": len(priced),
        "sum_pnl_all_rows": r3(total),
        "mean_over_rows": r3(total / len(rows)) if rows else 0.0,
        "legacy_sum_over_priced": r3(total / len(priced)) if priced else 0.0,
        "reproduced_reported_headline": r3(total / len(priced)) if priced else 0.0,
        "note": "old 12-row sum / 11 priced rows; includes the non-position USD-basket +0.004",
    }


# ----------------------------------------------------------------- invariants
def invariant_failures(book: dict, label: str = "book") -> list[str]:
    """Spec SS4.1 structural assertions. Returns human-readable failures (empty == ok)."""
    fails: list[str] = []
    b = book["book"]
    legs = book["positions"]
    inst = book["by_instrument"]

    def need(cond: bool, cid: str, msg: str) -> None:
        if not cond:
            fails.append(f"{cid}: {label}: {msg}")

    need(b["n_legs"] == len(legs), "S1", f"n_legs {b['n_legs']} != {len(legs)} legs")
    need(all(is_num(l["entry_px"]) for l in legs), "S1b", "a leg has no entry_px")
    for ex in book["excluded"]:
        need(ex.get("symbol") not in {l["symbol"] for l in legs}, "S2",
             f"excluded row {ex.get('symbol')!r} leaked into the legs")
    need(b["n_instruments"] == len(inst) == len({l["symbol"] for l in legs}), "S3",
         f"n_instruments {b['n_instruments']} / {len(inst)} rows / "
         f"{len({l['symbol'] for l in legs})} symbols disagree")
    need(sum(i["legs"] for i in inst) == b["n_legs"], "S3b",
         f"instrument legs sum {sum(i['legs'] for i in inst)} != n_legs {b['n_legs']}")

    spy = next((i for i in inst if i["symbol"] == "SPY"), None)
    if spy:
        need(spy["legs"] == 3, "S4", f"SPY legs {spy['legs']} != 3")
        need(close_to(spy["weight_pct"], 100 * 3 / b["n_legs"]), "S4b",
             f"SPY weight {spy['weight_pct']} != {100 * 3 / b['n_legs']:.3f}")

    need(abs(sum(i["weight_pct"] for i in inst) - 100) <= 0.5, "S5",
         f"weights sum to {sum(i['weight_pct'] for i in inst):.3f}, not 100")

    for l in legs:
        if is_num(l.get("atr14")):
            exp_stop = l["entry_px"] - 2 * l["atr14"]
            exp_tgt = l["entry_px"] + 3 * l["atr14"]
            need(abs(l["stop_px"] - exp_stop) <= 0.011, "S6",
                 f"{l['symbol']}/{l['strategy']} stop {l['stop_px']} != entry-2*atr {exp_stop:.2f}")
            need(abs(l["target_px"] - exp_tgt) <= 0.011, "S7",
                 f"{l['symbol']}/{l['strategy']} target {l['target_px']} != "
                 f"entry+3*atr {exp_tgt:.2f}")

    need(book["post_exit"]["n_survivors"] == b["n_hold"], "S8",
         f"survivors {book['post_exit']['n_survivors']} != n_hold {b['n_hold']}")
    need(b["n_exit"] + b["n_hold"] == b["n_legs"], "S8b",
         f"exit+hold {b['n_exit'] + b['n_hold']} != n_legs {b['n_legs']}")

    by_sym: dict[str, set] = {}
    for l in legs:
        by_sym.setdefault(l["symbol"], set()).add(l["mark_px"])
    for sym, marks in by_sym.items():
        need(len(marks) == 1, "S9", f"{sym} legs carry {len(marks)} different marks {marks}")

    ids = [l["leg_id"] for l in legs]
    need(len(ids) == len(set(ids)), "S10", "duplicate leg_id")
    keys = [(l["symbol"], l["strategy"], l["entry_px"]) for l in legs]
    need(len(keys) == len(set(keys)), "S10b", "duplicate (symbol, strategy, entry) leg")

    for l in legs:
        need(l.get("action") in LEG_ACTIONS, "S11",
             f"{l['symbol']}/{l['strategy']} action {l.get('action')!r} not in {LEG_ACTIONS}")
        need(is_num(l.get("stop_px")), "S12",
             f"{l['symbol']}/{l['strategy']} has no stop_px")
    return fails


def pinned_failures(book: dict) -> list[str]:
    """Spec SS4.2 mark-dependent expectations for a892cac."""
    b = book["book"]
    post = book["post_exit"]
    spy = next((i for i in book["by_instrument"] if i["symbol"] == "SPY"), {})
    got = {
        "n_legs": b["n_legs"],
        "n_instruments": b["n_instruments"],
        "mean_pnl_pct": b["mean_pnl_pct"],
        "n_exit": b["n_exit"],
        "n_hold": b["n_hold"],
        "excess_vs_cash_pp": b["excess_vs_cash_pp"],
        "spy_legs": spy.get("legs"),
        "spy_weight_pct": spy.get("weight_pct"),
        "post_exit_mean_pnl_pct": post["mean_pnl_pct"],
        "realised_on_exits_mean_pct": post["realised_on_exits_mean_pct"],
        "post_exit_excess_vs_cash_pp": post["excess_vs_cash_pp"],
    }
    fails = []
    for field, want in EXPECTED_PINNED.items():
        if not close_to(got.get(field), want):
            fails.append(f"M {field}: got {got.get(field)!r}, expected {want!r}")
    return fails


# ----------------------------------------------------------------- CLI
def summarize(book: dict) -> str:
    b, post = book["book"], book["post_exit"]
    return (
        f"{b['n_legs']} legs / {b['n_instruments']} instruments / "
        f"mean {b['mean_pnl_pct']}% / {b['n_exit']} EXIT / {b['n_hold']} HOLD "
        f"({b['n_rows']} rows, {b['n_excluded_rows']} excluded)\n"
        f"  concentration: {b['concentration']['symbol']} "
        f"{b['concentration']['legs']} legs = {b['concentration']['weight_pct']}% of book\n"
        f"  excess vs cash: {b['excess_vs_cash_pp']} pp (hurdle {book['cash_hurdle']['pct']}%)\n"
        f"  post-exit split: survivors {post['n_survivors']} at {post['mean_pnl_pct']}% "
        f"vs exits realised {post['realised_on_exits_mean_pct']}% "
        f"(blended headline allowed: {post['blended_headline_allowed']})"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--source", help=f"tracker JSON path (default {SOURCE_REL})")
    src.add_argument("--ref", help=f"git ref of a pinned snapshot (default pinned {PINNED_REF}); "
                                   "use 'live' for the working file")
    ap.add_argument("--write", metavar="PATH", help="write the derived v2 book to PATH")
    ap.add_argument("--expect-pinned", action="store_true",
                    help=f"assert the SS4.2 values of the pinned snapshot {PINNED_REF}")
    ap.add_argument("--legacy", action="store_true",
                    help="print the DEAD 12-row view (reproduces the old -2.824) and exit")
    ap.add_argument("--json", action="store_true", help="print the full derived book")
    args = ap.parse_args(argv)

    try:
        if args.ref and args.ref != "live":
            source = load_source(ref=args.ref)
            label = f"ref {args.ref}"
        else:
            source = load_source(path=args.source)
            label = args.source or SOURCE_REL
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read source: {exc}", file=sys.stderr)
        return 2

    if args.legacy:
        print(json.dumps(legacy_row_view(source), indent=2))
        return 0

    book = derive_book(source)
    fails = invariant_failures(book, label)
    if args.expect_pinned:
        fails += pinned_failures(book)
    if args.write:
        out_path = args.write
        parent = os.path.dirname(os.path.abspath(out_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(book, fh, indent=1)
            fh.write("\n")
        print(f"wrote {out_path}", file=sys.stderr)

    if args.json:
        print(json.dumps(book, indent=2))
    else:
        print(f"source: {label} (as_of {source.get('as_of_utc')})")
        print(summarize(book))
    if fails:
        for f in fails:
            print(f"FAIL {f}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
