#!/usr/bin/env python3
"""Verify the corrected live-picks book against the spec in docs/data/LIVE_PICKS_SCHEMA.md.

This is the reference implementation of the spec's derivations (SS3) and assertions (SS4).
It is READ-ONLY: it opens data files for reading and shells `git show`; it never writes to
docs/data/live_picks_tracker.json or docs/data/live_picks_effective.json.

Usage
  python tools/verify_live_picks_effective.py                  # internal + pinned ref
  python tools/verify_live_picks_effective.py --live           # + drift report vs the live file
  python tools/verify_live_picks_effective.py --live --strict  # drift is a failure
  python tools/verify_live_picks_effective.py --emit           # print the derived v2 book as JSON
  python tools/verify_live_picks_effective.py --artifact X.json # verify a candidate artifact

Exit codes
  0  all structural invariants hold and the artifact reproduces from the pinned ref
  1  a check failed (each is printed as FAIL <id>: expected ... got ...)
  2  could not read an input (missing file / git ref)
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_PATH = os.path.join(ROOT, "docs", "data", "live_picks_tracker.json")
ARTIFACT_PATH = os.path.join(ROOT, "docs", "data", "live_picks_effective.json")

SCHEMA = "live-picks-effective/v2"
PINNED_REF = "a892cac"
PINNED_AS_OF = "2026-12-07T18:56:34+00:00"
CASH_HURDLE_PCT = 4.235

# v1 artifact field -> v2 canonical field (spec SS10)
LEG_ALIASES = {
    "entry": "entry_px",
    "mark": "mark_px",
    "stop": "stop_px",
    "target": "target_px",
    "margin_to_stop": "margin_to_stop_px",
}

# §4.2 mark-dependent expectations, true of the pinned snapshot only
EXPECTED = {
    "M1": ("n_legs", 11),
    "M1b": ("n_instruments", 9),
    "M2": ("mean_pnl_pct", -2.972),
    "M3": ("n_exit", 6),
    "M3b": ("n_hold", 5),
    "M4": ("excess_vs_cash_pp", -7.207),
    "M6": ("post_exit_mean_pnl_pct", -0.913),
    "M6b": ("realised_on_exits_mean_pct", -4.689),
    "M7": ("post_exit_excess_vs_cash_pp", -5.148),
}

failures: list[str] = []


# ---------------------------------------------------------------- helpers
def r3(x: float) -> float:
    """3 dp, half away from zero, tolerant of float dust."""
    return math.copysign(round(abs(x) + 1e-12, 3), x)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def git_bin() -> str:
    # on this host /mingw64/bin/git is blocked; prefer the native install
    for cand in (r"C:\Program Files\Git\cmd\git.exe", "git"):
        if os.path.sep in cand or cand == "git":
            if cand == "git":
                return "git"
            if os.path.exists(cand):
                return cand
    return "git"


def load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def git_show(ref: str, rel_path: str) -> dict:
    out = subprocess.run(
        [git_bin(), "show", f"{ref}:{rel_path}"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise SystemExit(f"could not read {ref}:{rel_path}\n{out.stderr.strip()}")
    return json.loads(out.stdout)


def leg_id(symbol: str, strategy: str, entry_px: float) -> str:
    raw = f"{symbol}|{strategy}|{entry_px}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]


def canonical_leg(row: dict) -> dict:
    """Normalise one source row to a spec v2 leg. Returns {} for non-position rows."""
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
        "margin_to_stop_px": (mark - stop) if (is_num(mark) and is_num(stop)) else None,
        "breach_kind": ("close below stop" if action == "EXIT" else None),
        "action": action,
        "action_basis": f"close {row.get('mark_date')}" if row.get("mark_date") else None,
        "source_bracket_px": src_bracket,
        "status": row.get("status"),
    }


def derive_book(source: dict, generated: str | None = None) -> dict:
    """Reference implementation of spec SS3. Returns the canonical v2 view."""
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
        "source": os.path.relpath(SOURCE_PATH, ROOT).replace(os.sep, "/"),
        "source_as_of": source.get("as_of_utc"),
        "source_schema": source.get("schema"),
        "cash_hurdle": {
            "pct": CASH_HURDLE_PCT,
            "instrument": "13-week T-bill",
            "as_of": "2026-12-07",
            "source": "docs/live_picks_audit_parent.json",
        },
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


def artifact_numbers(art: dict) -> dict:
    """Read the numbers out of the artifact in either v1 or v2 shape (spec SS10)."""
    book = art.get("book") or art.get("corrected") or {}
    post = art.get("post_exit") or art.get("post_exit_book") or {}
    hurdle = art.get("cash_hurdle")
    if isinstance(hurdle, dict):
        hurdle = hurdle.get("pct")
    if hurdle is None:
        hurdle = art.get("cash_hurdle_pct")
    conc = book.get("concentration") or {}
    n_legs = book.get("n_legs", book.get("real_positions"))
    return {
        "n_legs": n_legs,
        "n_instruments": book.get("n_instruments", book.get("instrument_lines")),
        "n_rows": book.get("n_rows"),
        "mean_pnl_pct": book.get("mean_pnl_pct"),
        "excess_vs_cash_pp": book.get("excess_vs_cash_pp"),
        "n_exit": book.get("n_exit"),
        "n_hold": book.get("n_hold"),
        "cash_hurdle_pct": hurdle,
        "concentration_symbol": conc.get("symbol"),
        "concentration_legs": conc.get("legs"),
        "concentration_weight_pct": conc.get("weight_pct"),
        "post_exit_n": post.get("n_survivors", post.get("remaining")),
        "post_exit_mean_pnl_pct": post.get("mean_pnl_pct"),
        "post_exit_excess_vs_cash_pp": post.get("excess_vs_cash_pp"),
        "realised_on_exits_mean_pct": post.get("realised_on_exits_mean_pct"),
    }


def artifact_legs(art: dict) -> list:
    out = []
    for raw in art.get("positions", []):
        leg = dict(raw)
        for old, new in LEG_ALIASES.items():
            if old in leg and new not in leg:
                leg[new] = leg[old]
        out.append(leg)
    return out


def check(cond: bool, cid: str, msg: str) -> None:
    if not cond:
        failures.append(f"FAIL {cid}: {msg}")
        print(f"FAIL {cid}: {msg}")


def close_to(a, b, tol=0.001) -> bool:
    return is_num(a) and is_num(b) and abs(a - b) <= tol


# ---------------------------------------------------------------- checks
def structural_checks(book: dict, label: str) -> None:
    """Spec SS4.1 - true for any refresh, so run against the live file too."""
    b = book["book"]
    legs = book["positions"]
    check(b["n_legs"] == len(legs), "S1", f"{label}: n_legs {b['n_legs']} != {len(legs)} legs")
    check(all(is_num(l["entry_px"]) for l in legs), "S1b", f"{label}: a leg has no entry_px")

    for ex in book["excluded"]:
        check(ex.get("symbol") not in {l["symbol"] for l in legs},
              "S2", f"{label}: excluded row {ex.get('symbol')!r} leaked into the legs")

    inst = book["by_instrument"]
    check(b["n_instruments"] == len(inst) == len({l["symbol"] for l in legs}),
          "S3", f"{label}: n_instruments {b['n_instruments']} / {len(inst)} rows / "
                f"{len({l['symbol'] for l in legs})} distinct symbols disagree")
    check(sum(i["legs"] for i in inst) == b["n_legs"],
          "S3b", f"{label}: instrument legs sum {sum(i['legs'] for i in inst)} != n_legs {b['n_legs']}")

    spy = next((i for i in inst if i["symbol"] == "SPY"), None)
    if spy:
        check(spy["legs"] == 3, "S4", f"{label}: SPY legs {spy['legs']} != 3")
        check(close_to(spy["weight_pct"], 100 * 3 / b["n_legs"]),
              "S4b", f"{label}: SPY weight {spy['weight_pct']} != {100 * 3 / b['n_legs']:.3f}")

    check(abs(sum(i["weight_pct"] for i in inst) - 100) <= 0.5,
          "S5", f"{label}: weights sum to {sum(i['weight_pct'] for i in inst):.3f}, not 100")

    for l in legs:
        if is_num(l.get("atr14")):
            exp_stop = l["entry_px"] - 2 * l["atr14"]
            exp_tgt = l["entry_px"] + 3 * l["atr14"]
            check(abs(l["stop_px"] - exp_stop) <= 0.011, "S6",
                  f"{label}: {l['symbol']}/{l['strategy']} stop {l['stop_px']} != "
                  f"entry-2*atr {exp_stop:.2f}")
            check(abs(l["target_px"] - exp_tgt) <= 0.011, "S7",
                  f"{label}: {l['symbol']}/{l['strategy']} target {l['target_px']} != "
                  f"entry+3*atr {exp_tgt:.2f}")

    check(book["post_exit"]["n_survivors"] == b["n_hold"], "S8",
          f"{label}: survivors {book['post_exit']['n_survivors']} != n_hold {b['n_hold']}")
    check(b["n_exit"] + b["n_hold"] == b["n_legs"], "S8b",
          f"{label}: exit+hold {b['n_exit'] + b['n_hold']} != n_legs {b['n_legs']}")

    by_sym: dict[str, set] = {}
    for l in legs:
        by_sym.setdefault(l["symbol"], set()).add(l["mark_px"])
    for sym, marks in by_sym.items():
        check(len(marks) == 1, "S9", f"{label}: {sym} legs carry {len(marks)} different marks {marks}")

    ids = [l["leg_id"] for l in legs]
    check(len(ids) == len(set(ids)), "S10", f"{label}: duplicate leg_id")
    keys = [(l["symbol"], l["strategy"], l["entry_px"]) for l in legs]
    check(len(keys) == len(set(keys)), "S10b", f"{label}: duplicate (symbol, strategy, entry) leg")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="also diff the artifact against the current live file")
    ap.add_argument("--strict", action="store_true", help="treat mark drift against the live file as a failure")
    ap.add_argument("--ref", default=PINNED_REF, help=f"git ref of the pinned snapshot (default {PINNED_REF})")
    ap.add_argument("--emit", action="store_true", help="print the derived v2 book and exit")
    ap.add_argument("--artifact", default=ARTIFACT_PATH, help="artifact to verify (default docs/data/live_picks_effective.json)")
    args = ap.parse_args()

    try:
        source = git_show(args.ref, "docs/data/live_picks_tracker.json")
    except SystemExit as exc:
        print(exc)
        return 2
    try:
        artifact = load_json(args.artifact)
    except OSError as exc:
        print(f"cannot read artifact: {exc}")
        return 2

    derived = derive_book(source)
    if args.emit:
        print(json.dumps(derived, indent=2))
        return 0

    print(f"pinned ref        : {args.ref} (as_of {source.get('as_of_utc')})")
    print(f"artifact          : {artifact.get('schema') or 'v1 (no schema field)'}")
    print(f"derived from ref  : {derived['book']['n_legs']} legs / "
          f"{derived['book']['n_instruments']} instruments / mean {derived['book']['mean_pnl_pct']}%")

    # R: the artifact must be the pinned snapshot re-shaped, not re-measured
    art_legs = artifact_legs(artifact)
    check(len(art_legs) == len(derived["positions"]), "R1",
          f"artifact carries {len(art_legs)} legs, pinned ref has {len(derived['positions'])}")
    for got, want in zip(art_legs, derived["positions"]):
        for f in ("symbol", "side", "strategy", "source", "entry_px", "mark_px",
                  "stop_px", "target_px", "pnl_pct"):
            check(got.get(f) == want.get(f), "R2",
                  f"leg {want['symbol']}/{want['strategy']}: {f} artifact {got.get(f)!r} != "
                  f"ref {want.get(f)!r}")

    # R3: the by_instrument collapse must be the derived one (SPY = 3 legs, PARTIAL_EXIT)
    art_inst = {i.get("symbol"): i for i in artifact.get("by_instrument", [])}
    check(set(art_inst) == {i["symbol"] for i in derived["by_instrument"]}, "R3",
          f"artifact instruments {sorted(art_inst)} != derived "
          f"{sorted(i['symbol'] for i in derived['by_instrument'])}")
    for want in derived["by_instrument"]:
        got = art_inst.get(want["symbol"])
        if not got:
            continue
        check(got.get("legs") == want["legs"], "R3b",
              f"{want['symbol']}: instrument legs {got.get('legs')} != {want['legs']}")
        check(close_to(got.get("weight_pct"), want["weight_pct"], 0.05), "R3c",
              f"{want['symbol']}: weight {got.get('weight_pct')} != {want['weight_pct']}")
        check(close_to(got.get("mean_pnl_pct"), want["mean_pnl_pct"]), "R3d",
              f"{want['symbol']}: mean pnl {got.get('mean_pnl_pct')} != {want['mean_pnl_pct']}")
        check(got.get("action") == want["action"], "R3e",
              f"{want['symbol']}: action {got.get('action')!r} != {want['action']!r}")

    # S: structural invariants, on both the derived book and the artifact's own numbers
    structural_checks(derived, "ref")

    nums = artifact_numbers(artifact)
    check(close_to(nums["cash_hurdle_pct"], CASH_HURDLE_PCT, 0.0001), "S11",
          f"cash hurdle {nums['cash_hurdle_pct']} != {CASH_HURDLE_PCT}")
    check(close_to(nums["mean_pnl_pct"] - nums["cash_hurdle_pct"], nums["excess_vs_cash_pp"], 0.002),
          "S12", f"excess {nums['excess_vs_cash_pp']} != mean {nums['mean_pnl_pct']} - hurdle "
                 f"{nums['cash_hurdle_pct']}")
    check(nums["concentration_symbol"] == "SPY", "S13",
          f"concentration symbol {nums['concentration_symbol']!r} != 'SPY'")

    # M: mark-dependent values of the pinned snapshot
    derived_nums = {
        "n_legs": derived["book"]["n_legs"],
        "n_instruments": derived["book"]["n_instruments"],
        "mean_pnl_pct": derived["book"]["mean_pnl_pct"],
        "n_exit": derived["book"]["n_exit"],
        "n_hold": derived["book"]["n_hold"],
        "excess_vs_cash_pp": derived["book"]["excess_vs_cash_pp"],
        "post_exit_mean_pnl_pct": derived["post_exit"]["mean_pnl_pct"],
        "realised_on_exits_mean_pct": derived["post_exit"]["realised_on_exits_mean_pct"],
        "post_exit_excess_vs_cash_pp": derived["post_exit"]["excess_vs_cash_pp"],
    }
    for cid, (field, want) in EXPECTED.items():
        check(close_to(derived_nums.get(field), want), cid,
              f"pinned ref {field} {derived_nums.get(field)!r} != expected {want!r}")
        if field in nums:
            check(close_to(nums.get(field), want), cid + "-artifact",
                  f"artifact {field} {nums.get(field)!r} != expected {want!r}")
    check(close_to(nums["concentration_weight_pct"], 27.3, 0.05), "M5-artifact",
          f"artifact SPY weight {nums['concentration_weight_pct']} != 27.3")

    # optional: drift against the live file
    if args.live:
        try:
            live = load_json(SOURCE_PATH)
        except OSError as exc:
            print(f"\nlive file unreadable, skipping drift: {exc}")
        else:
            live_book = derive_book(live)
            print(f"\nlive file         : as_of {live.get('as_of_utc')} -> "
                  f"{live_book['book']['n_legs']} legs / {live_book['book']['n_instruments']} "
                  f"instruments / mean {live_book['book']['mean_pnl_pct']}% / "
                  f"{live_book['book']['n_exit']} EXIT")

            # structure must never move under a marks-only refresh (spec SS4.1)
            check(set(e.get("symbol") for e in live_book["excluded"])
                  == set(e.get("symbol") for e in derived["excluded"]), "S2-live",
                  "the excluded (non-position) set changed - structure moved under marks")
            check(live_book["book"]["n_instruments"] == derived["book"]["n_instruments"], "S3-live",
                  f"instrument count moved {derived['book']['n_instruments']} -> "
                  f"{live_book['book']['n_instruments']}")
            check([l["symbol"] for l in live_book["positions"]].count("SPY") ==
                  [l["symbol"] for l in derived["positions"]].count("SPY"), "S4-live",
                  "the number of SPY legs changed")

            drift = []
            for f in ("n_legs", "n_instruments", "mean_pnl_pct", "n_exit", "n_hold",
                      "excess_vs_cash_pp"):
                a, b = derived["book"][f], live_book["book"][f]
                same = close_to(a, b) if (is_num(a) and is_num(b)) else a == b
                if not same:
                    drift.append((f, a, b))
            for f, a, b in drift:
                msg = f"book.{f}: pinned {a} -> live {b}"
                print(("FAIL" if args.strict else "drift") + " live: " + msg)
                if args.strict:
                    failures.append("FAIL live: " + msg)
            if not drift:
                print("no drift against the live file")

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("OK - artifact reproduces from the pinned ref and every invariant holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
