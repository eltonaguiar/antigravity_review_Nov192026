#!/usr/bin/env python3
"""Non-clobber guard for the corrected live-picks book (docs/data/LIVE_PICKS_SCHEMA.md).

What it protects
  The live tracker `docs/data/live_picks_tracker.json` is written by another seat that
  refreshes marks but not structure. The correction ships as the DERIVED, read-only view
  `docs/data/live_picks_effective.json`. This guard makes both halves of that contract
  fail loudly:

   1. READ-ONLY   - the live file's SHA-256 is taken before and after the derivation
                    pipeline runs (in-process and via tools/build_live_picks_effective.py).
                    One byte of movement is a failure: the derived pipeline must never
                    mutate the live file.
   2. REGENERABLE - the artifact must be reproducible from its source, must carry
                    `source_as_of`, and a stale `source_as_of` is reported with its age
                    and the exact command that refreshes it (never silently accepted).
   3. INVARIANTS  - rows - excluded rows = 11 legs; SPY is 1 instrument with 3 legs and
                    27.273% weight; 9 instruments; 6 of 11 legs EXIT on a daily close.
                    Structural invariants hold for any refresh; mark-dependent values are
                    asserted against the pinned snapshot a892cac.

Two artifact scopes
  The shipped artifact is the pinned snapshot (`source_as_of` 2026-12-07T18:56:34Z). A
  legitimately refreshed artifact carries newer marks. The guard detects which one it is
  by matching the artifact's marks against the pinned legs and the live legs:
    pinned scope -> must equal a892cac, as_of must equal its mark timestamp;
    live scope   -> must equal the current live file's derivation, as_of must equal the
                    live as_of (any lag = STALE);
    neither      -> FAIL: the artifact was re-measured against nothing.

Usage
  python tools/check_picks_guard.py                       # guard (CI entry point)
  python tools/check_picks_guard.py --selftest            # mutate scratch copies; prove it fails
  python tools/check_picks_guard.py --strict-staleness    # any lag behind live marks fails
  python tools/check_picks_guard.py --root <repo-copy>    # run against a scratch tree

Exit codes
  0  every check passed (warnings allowed)
  1  at least one check failed
  2  an input could not be read (missing file / missing pinned snapshot)
  3  the selftest did not behave as designed (a control that should fail passed)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOURCE_REL = "docs/data/live_picks_tracker.json"
ARTIFACT_REL = "docs/data/live_picks_effective.json"
BUILDER_REL = "tools/build_live_picks_effective.py"
VERIFIER_REL = "tools/verify_live_picks_effective.py"
PINNED_REF = "a892cac"
PINNED_AS_OF = "2026-12-07T18:56:34+00:00"
DEFAULT_MAX_STALENESS_HOURS = 12.0

# Structure: true for any marks-only refresh (spec SS4.1). A live file that fails these
# has been re-shaped by a writer that does not own the book's structure.
STRUCT = {
    "n_rows": 12,
    "n_excluded": 1,
    "n_legs": 11,
    "n_instruments": 9,
    "spy_symbol": "SPY",
    "spy_legs": 3,
}

# Mark-dependent: true only of the pinned snapshot a892cac (spec SS4.2).
MARK = {
    "mean_pnl_pct": -2.972,
    "n_exit": 6,
    "n_hold": 5,
    "excess_vs_cash_pp": -7.207,
    "spy_weight_pct": 27.273,
    "post_exit_n": 5,
    "post_exit_mean_pnl_pct": -0.913,
    "realised_on_exits_mean_pct": -4.689,
    "post_exit_excess_vs_cash_pp": -5.148,
}

REFRESH_CMD = "python tools/build_live_picks_effective.py --source live"

REPO_ROOT = ROOT  # rebound by main()/run_guard(); used only for module loading


# ------------------------------------------------------------------ utilities
def git_bin() -> str:
    native = r"C:\Program Files\Git\cmd\git.exe"
    return native if os.path.exists(native) else "git"


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def close_to(a, b, tol=0.002) -> bool:
    return is_num(a) and is_num(b) and abs(a - b) <= tol


def field_equal(got, want) -> bool:
    return close_to(got, want) if is_num(want) else got == want


def parse_iso(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)


def load_book_module(root: str):
    """The single derivation (tools/live_picks_book.py), falling back to the verifier.

    A sibling track extracts the derivation into live_picks_book.py; both expose
    derive_book(source) with the same v2 shape, so the guard works with either.
    """
    tools_dir = os.path.join(root, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    try:
        import live_picks_book as book  # noqa: E402
    except ImportError:
        import verify_live_picks_effective as book  # noqa: E402
    if hasattr(book, "ROOT"):
        book.ROOT = root
    if hasattr(book, "SOURCE_PATH"):
        book.SOURCE_PATH = os.path.join(root, "docs", "data", "live_picks_tracker.json")
    return book


def load_artifact_helpers(root: str):
    """artifact_numbers / artifact_legs accept the v1 artifact via the alias table."""
    tools_dir = os.path.join(root, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import verify_live_picks_effective as impl  # noqa: E402
    impl.ROOT = root
    impl.SOURCE_PATH = os.path.join(root, "docs", "data", "live_picks_tracker.json")
    return impl


def load_builder(root: str):
    tools_dir = os.path.join(root, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import build_live_picks_effective as build  # noqa: E402
    build.ROOT = root
    return build


def derive(root: str, source: dict) -> dict:
    book = load_book_module(root).derive_book(source)
    book["source"] = SOURCE_REL
    return book


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []
        self.failures: list[str] = []

    def line(self, cid: str, ok: bool, msg: str, level: str = "FAIL") -> None:
        status = "PASS" if ok else level
        self.rows.append((cid, status, msg))
        if not ok and level == "FAIL":
            self.failures.append(f"{cid}: {msg}")

    def dump(self) -> None:
        for cid, status, msg in self.rows:
            print(f"{status:4} {cid:5} {msg}")


# ------------------------------------------------------------------ invariant checks
def check_structure(book: dict, expect: dict, label: str, rep: Report) -> None:
    b = book["book"]
    legs = book["positions"]
    instruments = book["by_instrument"]

    n_rows, n_excluded = b["n_rows"], b["n_excluded_rows"]
    rep.line("I1", n_rows - n_excluded == b["n_legs"] == expect["n_legs"],
             f"{label}: {n_rows} raw rows - {n_excluded} excluded = {n_rows - n_excluded} "
             f"positions (want {expect['n_legs']})")
    rep.line("I2", len(legs) == b["n_legs"] == expect["n_legs"],
             f"{label}: positions[] carries {len(legs)} legs (want {expect['n_legs']})")

    symbols = {leg["symbol"] for leg in legs}
    rep.line("I3", b["n_instruments"] == len(instruments) == len(symbols)
             == expect["n_instruments"],
             f"{label}: {b['n_instruments']} instruments / {len(instruments)} rows / "
             f"{len(symbols)} symbols (want {expect['n_instruments']})")

    spy_entries = [i for i in instruments if str(i.get("symbol", "")).startswith("SPY")]
    spy_legs = [leg for leg in legs if leg["symbol"] == "SPY"]
    rep.line("I4", len(spy_entries) == 1
             and spy_entries[0].get("legs") == expect["spy_legs"]
             and len(spy_legs) == expect["spy_legs"],
             f"{label}: SPY collapses to {len(spy_entries)} instrument(s) carrying "
             f"{spy_entries[0].get('legs') if spy_entries else 0} legs; positions[] hold "
             f"{len(spy_legs)} SPY legs (want 1 instrument / {expect['spy_legs']} legs)")

    if len(spy_entries) == 1:
        want_w = 100.0 * expect["spy_legs"] / b["n_legs"]
        got_w = spy_entries[0].get("weight_pct")
        rep.line("I5", close_to(got_w, want_w, 0.05),
                 f"{label}: SPY weight {got_w}% (want {want_w:.3f}% = 3 of 11 legs)")
    else:
        rep.line("I5", False, f"{label}: cannot compute SPY weight - {len(spy_entries)} "
                              "SPY instrument lines")

    rep.line("I6", sum(i["legs"] for i in instruments) == b["n_legs"],
             f"{label}: instrument legs sum to {sum(i['legs'] for i in instruments)} "
             f"(want {b['n_legs']})")
    rep.line("I7", abs(sum(i.get("weight_pct", 0) for i in instruments) - 100) <= 0.5,
             f"{label}: weights sum to "
             f"{sum(i.get('weight_pct', 0) for i in instruments):.1f}% (want 100)")

    excluded_syms = {str(e.get("symbol")) for e in book["excluded"]}
    rep.line("I8", len(book["excluded"]) == expect["n_excluded"]
             and not (excluded_syms & symbols),
             f"{label}: {len(book['excluded'])} excluded row(s) and none leaked into legs "
             f"({sorted(excluded_syms)})")

    bad_action = [leg.get("symbol") for leg in legs
                  if leg.get("action") not in ("EXIT", "HOLD")]
    rep.line("I9", not bad_action,
             f"{label}: every leg carries action EXIT|HOLD ({len(bad_action)} bad)")

    wrong = []
    for leg in legs:
        mark, stop, action = leg.get("mark_px"), leg.get("stop_px"), leg.get("action")
        where = f"{leg.get('symbol')}/{leg.get('strategy')}"
        if not (is_num(mark) and is_num(stop)):
            wrong.append(f"{where}: missing mark/stop")
            continue
        if (action == "EXIT") != (mark <= stop):
            wrong.append(f"{where}: action {action} but close {mark} vs stop {stop}")
        if not str(leg.get("action_basis") or "").startswith("close "):
            wrong.append(f"{where}: action_basis {leg.get('action_basis')!r}")
    rep.line("I10", not wrong,
             f"{label}: action == EXIT iff daily close <= stop, on a named close"
             + ("; " + "; ".join(wrong[:3]) if wrong else ""))

    bracket = []
    for leg in legs:
        atr = leg.get("atr14")
        if is_num(atr):
            if abs(leg["stop_px"] - (leg["entry_px"] - 2 * atr)) > 0.011:
                bracket.append(f"{leg['symbol']} stop")
            if abs(leg["target_px"] - (leg["entry_px"] + 3 * atr)) > 0.011:
                bracket.append(f"{leg['symbol']} target")
    rep.line("I11", not bracket,
             f"{label}: every bracket is entry-2*atr / entry+3*atr"
             + (f" (off: {bracket[:3]})" if bracket else ""))

    ids = [leg.get("leg_id") for leg in legs]
    rep.line("I12", bool(ids) and all(ids) and len(ids) == len(set(ids)),
             f"{label}: {len(set(ids))} unique leg_ids for {len(ids)} legs")

    rep.line("I13", close_to(b.get("weighted_mean_pnl_pct"), b.get("mean_pnl_pct"), 0.002),
             f"{label}: weighted mean {b.get('weighted_mean_pnl_pct')} == mean "
             f"{b.get('mean_pnl_pct')} under equal notional")


def check_marks(book: dict, label: str, rep: Report) -> None:
    b, post = book["book"], book["post_exit"]
    spy = next((i for i in book["by_instrument"] if i.get("symbol") == "SPY"), {})
    pairs = [
        ("M1", b["mean_pnl_pct"], MARK["mean_pnl_pct"], "mean P&L over legs"),
        ("M2", b["n_exit"], MARK["n_exit"], "EXIT legs"),
        ("M3", b["n_hold"], MARK["n_hold"], "HOLD legs"),
        ("M4", b["excess_vs_cash_pp"], MARK["excess_vs_cash_pp"], "excess vs 4.235% cash"),
        ("M5", spy.get("weight_pct"), MARK["spy_weight_pct"], "SPY weight"),
        ("M6", post["n_survivors"], MARK["post_exit_n"], "post-exit survivors"),
        ("M7", post["mean_pnl_pct"], MARK["post_exit_mean_pnl_pct"], "post-exit mean"),
        ("M8", post["realised_on_exits_mean_pct"], MARK["realised_on_exits_mean_pct"],
         "realised on exits"),
        ("M9", post["excess_vs_cash_pp"], MARK["post_exit_excess_vs_cash_pp"],
         "post-exit excess vs cash"),
    ]
    for cid, got, want, what in pairs:
        rep.line(cid, close_to(got, want), f"{label}: {what} {got} (want {want})")
    exits = [leg for leg in book["positions"] if leg.get("action") == "EXIT"]
    rep.line("M2b", len(exits) == 6 and b["n_legs"] == 11
             and all(str(leg.get("action_basis") or "").startswith("close ") for leg in exits),
             f"{label}: {len(exits)} of {b['n_legs']} legs EXIT on a named daily close "
             "(want 6 of 11)")


# ------------------------------------------------------------------ artifact checks
def detect_scope(art_legs: list, pinned_book: dict, live_book: dict):
    """Which book is the artifact a view of? Match marks, not headlines."""
    if len(art_legs) != len(pinned_book["positions"]):
        return None, "leg count differs from both sources"
    for name, book in (("pinned", pinned_book), ("live", live_book)):
        same = all(
            field_equal(a.get("mark_px"), w.get("mark_px"))
            and field_equal(a.get("pnl_pct"), w.get("pnl_pct"))
            and a.get("symbol") == w.get("symbol")
            and a.get("strategy") == w.get("strategy")
            for a, w in zip(art_legs, book["positions"])
        )
        if same:
            return name, ""
    return None, "artifact marks match neither the pinned snapshot nor the live file"


def check_artifact(root: str, artifact: dict, pinned_book: dict, live_book: dict,
                   live_source: dict, rep: Report, max_staleness_h: float,
                   strict_staleness: bool) -> None:
    impl = load_artifact_helpers(root)
    nums = impl.artifact_numbers(artifact)
    legs = impl.artifact_legs(artifact)

    art_as_of_raw = artifact.get("source_as_of") or artifact.get("as_of_utc")
    art_as_of = parse_iso(art_as_of_raw)
    rep.line("A1", art_as_of is not None,
             f"artifact carries source_as_of {art_as_of_raw!r}")

    n_legs, n_inst = nums.get("n_legs"), nums.get("n_instruments")
    spy_entries = [i for i in artifact.get("by_instrument", [])
                   if str(i.get("symbol", "")).startswith("SPY")]
    rep.line("A2", n_legs == 11 and len(legs) == 11,
             f"artifact carries {n_legs} positions / {len(legs)} legs (want 11)")
    rep.line("A3", n_inst == 9 and len(artifact.get("by_instrument", [])) == 9,
             f"artifact carries {n_inst} instruments / "
             f"{len(artifact.get('by_instrument', []))} by_instrument rows (want 9)")
    rep.line("A4", len(spy_entries) == 1 and spy_entries[0].get("legs") == 3
             if spy_entries else False,
             f"artifact collapses SPY to {len(spy_entries)} instrument(s) with "
             f"{spy_entries[0].get('legs') if spy_entries else 0} legs (want 1 / 3)")

    scope, why = detect_scope(legs, pinned_book, live_book)
    rep.line("A5", scope is not None,
             f"artifact is a view of {scope or 'nothing'}"
             + (f" ({why})" if why else ""))

    if scope == "pinned":
        expected = MARK
        rep.line("A6", art_as_of is not None
                 and art_as_of.isoformat() == parse_iso(PINNED_AS_OF).isoformat(),
                 f"pinned-scope artifact source_as_of {art_as_of_raw} equals the mark "
                 f"timestamp {PINNED_AS_OF}")
    elif scope == "live":
        expected = _live_numbers(live_book)
        live_as_of = parse_iso(live_source.get("as_of_utc"))
        rep.line("A6", art_as_of is not None and live_as_of is not None
                 and art_as_of == live_as_of,
                 f"live-scope artifact source_as_of {art_as_of_raw} equals the live "
                 f"as_of {live_source.get('as_of_utc')}")
    else:
        expected = MARK
        rep.line("A6", False, "cannot decide the artifact's source; rebuild it with "
                              f"{REFRESH_CMD}")

    # Weight is rounded to 1 dp in the shipped v1 artifact, so it gets a wider tolerance
    # than the 3-dp money/percentage fields.
    checks = [
        ("A7", nums.get("mean_pnl_pct"), expected["mean_pnl_pct"], "mean", 0.002),
        ("A8", nums.get("n_exit"), expected["n_exit"], "EXIT count", 0.002),
        ("A9", nums.get("excess_vs_cash_pp"), expected["excess_vs_cash_pp"],
         "excess vs cash", 0.002),
        ("A10", nums.get("concentration_weight_pct"), expected["spy_weight_pct"],
         "SPY weight", 0.05),
        ("A11", nums.get("post_exit_n"), expected["post_exit_n"], "survivors", 0.002),
        ("A12", nums.get("post_exit_mean_pnl_pct"), expected["post_exit_mean_pnl_pct"],
         "post-exit mean", 0.002),
        ("A13", nums.get("realised_on_exits_mean_pct"),
         expected["realised_on_exits_mean_pct"], "realised on exits", 0.002),
    ]
    for cid, got, want, what, tol in checks:
        rep.line(cid, close_to(got, want, tol), f"artifact {what} {got} (want {want})")

    want_legs = (pinned_book if scope == "pinned" else live_book)["positions"]
    mismatches = []
    for i, (got, want) in enumerate(zip(legs, want_legs)):
        for field in ("symbol", "strategy", "entry_px", "mark_px", "stop_px", "target_px",
                      "pnl_pct", "action"):
            if not field_equal(got.get(field), want.get(field)):
                mismatches.append(f"leg{i} {want.get('symbol')}: {field} "
                                  f"{got.get(field)!r} != {want.get(field)!r}")
    rep.line("A14", len(legs) == len(want_legs) and not mismatches,
             f"artifact reproduces the {scope or 'source'} legs field-for-field"
             + (f" (first: {mismatches[0]})" if mismatches else ""))

    # Staleness vs the live file's marks timestamp.
    live_as_of = parse_iso(live_source.get("as_of_utc"))
    if art_as_of is None or live_as_of is None:
        rep.line("A15", False, "cannot compute staleness: missing as_of on artifact or live file")
    else:
        lag_h = (live_as_of - art_as_of).total_seconds() / 3600.0
        if lag_h < -0.001:
            rep.line("A15", True,
                     f"artifact source_as_of is {-lag_h:.2f}h ahead of the live as_of "
                     f"({live_as_of.isoformat()}) - check the live file clock", level="WARN")
        elif lag_h > max_staleness_h or (strict_staleness and lag_h > 0.001):
            rep.line("A15", False,
                     f"artifact STALE: source_as_of {art_as_of.isoformat()} is {lag_h:.2f}h "
                     f"behind the live as_of {live_as_of.isoformat()} (window "
                     f"{max_staleness_h}h). Refresh: {REFRESH_CMD}")
        elif lag_h > 0.001:
            rep.line("A15", True,
                     f"artifact is {lag_h:.2f}h behind live marks "
                     f"({art_as_of.isoformat()} < {live_as_of.isoformat()}), inside the "
                     f"{max_staleness_h}h window. Refresh: {REFRESH_CMD}", level="WARN")
        else:
            rep.line("A15", True, "artifact is current with the live file's as_of")

    generated = parse_iso(artifact.get("generated"))
    rep.line("A16", generated is None or art_as_of is None or generated >= art_as_of,
             f"artifact generated {artifact.get('generated')} is not before its "
             f"source_as_of {art_as_of_raw}")

    claimed = artifact.get("source_file_sha256")
    if claimed:
        expected_sha = (sha256_file(os.path.join(root, SOURCE_REL))
                        if scope == "live" else _pinned_sha(root))
        rep.line("A17", expected_sha is None or claimed == expected_sha,
                 f"artifact records the source file it was built from "
                 f"({str(claimed)[:12]} vs {str(expected_sha)[:12]})")
    else:
        rep.line("A17", True, "artifact predates source_file_sha256 provenance (v1) - "
                              "rebuild to v2 to get it", level="WARN")


def _live_numbers(book: dict) -> dict:
    b, post = book["book"], book["post_exit"]
    spy = next((i for i in book["by_instrument"] if i.get("symbol") == "SPY"), {})
    return {
        "mean_pnl_pct": b["mean_pnl_pct"],
        "n_exit": b["n_exit"],
        "excess_vs_cash_pp": b["excess_vs_cash_pp"],
        "spy_weight_pct": spy.get("weight_pct"),
        "post_exit_n": post["n_survivors"],
        "post_exit_mean_pnl_pct": post["mean_pnl_pct"],
        "realised_on_exits_mean_pct": post["realised_on_exits_mean_pct"],
    }


def _pinned_sha(root: str) -> str | None:
    rel = SOURCE_REL.replace(os.sep, "/")
    proc = subprocess.run([git_bin(), "show", f"{PINNED_REF}:{rel}"], cwd=root,
                          capture_output=True)
    return hashlib.sha256(proc.stdout).hexdigest() if proc.returncode == 0 else None


# ------------------------------------------------------------------ read-only guard
def check_read_only(root: str, rep: Report, mutate=None) -> None:
    """The derived pipeline must not change one byte of the live file."""
    live = os.path.join(root, SOURCE_REL)
    before = sha256_file(live)
    with open(live, "rb") as fh:
        source = json.load(fh)

    build_mod = load_builder(root)
    first = derive(root, source)
    second = derive(root, source)
    rep.line("G1", build_mod.comparable(first) == build_mod.comparable(second),
             "two in-process derivations of the same source agree")

    outdir = tempfile.mkdtemp(prefix="picks-guard-out-",
                              dir=os.environ.get("TMPDIR") or tempfile.gettempdir())
    out_path = os.path.join(outdir, "effective.json")
    builder = os.path.join(root, BUILDER_REL)
    try:
        proc = subprocess.run(
            [sys.executable, builder, "--root", root, "--source", "live",
             "--out", out_path, "--quiet"],
            cwd=root, capture_output=True, text=True,
        )
        if mutate is not None:
            mutate()
        after = sha256_file(live)
        rep.line("G2", proc.returncode == 0,
                 f"builder --source live exit {proc.returncode}"
                 + (f": {proc.stderr.strip()[:300]}" if proc.returncode else ""))
        rep.line("G3", before == after,
                 f"live bytes unchanged across the pipeline (sha256 {before[:12]} -> "
                 f"{after[:12]})"
                 + ("" if before == after else " - THE DERIVED PIPELINE MUTATED THE LIVE FILE"))
        if proc.returncode == 0 and os.path.exists(out_path):
            with open(out_path, encoding="utf-8") as fh:
                emitted = json.load(fh)
            rep.line("G4", emitted.get("source_file_sha256") == before,
                     "the built view records the exact live file it was derived from")
            rep.line("G5", emitted.get("schema") == "live-picks-effective/v2",
                     f"builder emits live-picks-effective/v2 (got {emitted.get('schema')!r})")
    finally:
        shutil.rmtree(outdir, ignore_errors=True)


def check_live_structure(source: dict, pinned_source: dict, rep: Report, root: str) -> None:
    """A marks-only refresh must never move structure. Name the drift when it does."""
    build_mod = load_builder(root)
    got = build_mod.structural_signature(source)
    want = build_mod.structural_signature(pinned_source)
    if got == want:
        rep.line("S0", True,
                 f"live structure fingerprint {build_mod.structure_sha256(got)[:12]} matches "
                 "the pinned snapshot")
        return
    added = sorted(set(got["legs"]) - set(want["legs"]))
    removed = sorted(set(want["legs"]) - set(got["legs"]))
    rep.line("S0", False,
             "live structure moved under a marks-only writer: rows "
             f"{want['n_rows']}->{got['n_rows']}, legs {want['n_legs']}->{got['n_legs']}, "
             f"excluded {want['excluded']}->{got['excluded']}"
             + (f", added {added[:3]}" if added else "")
             + (f", removed {removed[:3]}" if removed else "")
             + ". If intended, update STRUCT in tools/check_picks_guard.py in the same "
               "reviewed commit.")


# ------------------------------------------------------------------ run
def run_guard(root: str, pinned_bytes: bytes, artifact_path: str | None = None,
              max_staleness_h: float = DEFAULT_MAX_STALENESS_HOURS,
              strict_staleness: bool = False, mutate=None) -> Report:
    global REPO_ROOT
    REPO_ROOT = root
    rep = Report()
    live_path = os.path.join(root, SOURCE_REL)
    art_path = artifact_path or os.path.join(root, ARTIFACT_REL)
    with open(live_path, "rb") as fh:
        live_source = json.load(fh)
    pinned_source = json.loads(pinned_bytes)
    with open(art_path, encoding="utf-8") as fh:
        artifact = json.load(fh)

    pinned_book = derive(root, pinned_source)
    live_book = derive(root, live_source)

    print(f"live file  : {live_path}")
    print(f"live as_of : {live_source.get('as_of_utc')}")
    print(f"artifact   : {art_path} (source_as_of {artifact.get('source_as_of')})")
    print(f"pinned     : {PINNED_REF} (as_of {pinned_source.get('as_of_utc')})")
    print()

    check_read_only(root, rep, mutate=mutate)
    check_live_structure(live_source, pinned_source, rep, root)
    check_structure(live_book, STRUCT, "live", rep)
    check_structure(pinned_book, STRUCT, "pinned", rep)
    check_marks(pinned_book, "pinned", rep)
    check_artifact(root, artifact, pinned_book, live_book, live_source, rep,
                   max_staleness_h, strict_staleness)
    return rep


# ------------------------------------------------------------------ negative controls
def mutate_live_twelve(source: dict) -> dict:
    """Give the USD basket row an entry price: 12 priced rows, no exclusion."""
    out = json.loads(json.dumps(source))
    for row in out["picks"]:
        if row.get("entry_px") is None:
            row.update({"entry_px": 1.0, "stop": 0.9, "target": 1.2, "atr14": 0.05,
                        "pnl_pct": 0.0})
    return out


def mutate_live_spy_split(source: dict) -> dict:
    """Turn SPY's three legs into three 'instruments' - the PK-2 regression."""
    out = json.loads(json.dumps(source))
    seen = 0
    for row in out["picks"]:
        if row.get("symbol") == "SPY":
            seen += 1
            if seen > 1:
                row["symbol"] = f"SPY_{seen}"
    return out


def revert_artifact(artifact: dict) -> dict:
    """Hand-revert the shipped view to the defect shape: 12 positions, 3 SPY lines."""
    out = json.loads(json.dumps(artifact))
    bucket = {"symbol": "USD basket (EUR GBP AUD NZD JPY CHF CAD SEK NOK)",
              "side": "LONG-USD-vs-G10", "strategy": "FOREX-F3", "source": "forward_book",
              "entry": 1.0, "mark": 0.628137, "stop": 0.9, "target": 1.2, "pnl_pct": 0.004,
              "margin_to_stop": -0.37, "action": "HOLD", "breach_kind": None}
    out.setdefault("positions", []).append(bucket)
    seen = 0
    for pos in out["positions"]:
        if pos.get("symbol") == "SPY":
            seen += 1
            if seen > 1:
                pos["symbol"] = f"SPY_{seen}"
    by = out.setdefault("by_instrument", [])
    spy = next((i for i in by if i.get("symbol") == "SPY"), None)
    if spy:
        spy.update({"legs": 1, "weight_pct": 8.3, "action": "EXIT"})
        by.append({"symbol": "SPY_2", "legs": 1, "weight_pct": 8.3, "mean_entry": 728.08,
                   "mark": 720.02, "mean_pnl_pct": -1.107, "exits": 0, "holds": 1,
                   "action": "HOLD"})
        by.append({"symbol": "SPY_3", "legs": 1, "weight_pct": 8.3, "mean_entry": 739.63,
                   "mark": 720.02, "mean_pnl_pct": -2.651, "exits": 0, "holds": 1,
                   "action": "HOLD"})
    if isinstance(out.get("corrected"), dict):
        out["corrected"].update({"real_positions": 12, "excluded_rows": 0,
                                 "instrument_lines": 11, "mean_pnl_pct": -2.824,
                                 "n_exit": 5, "n_hold": 6})
    if isinstance(out.get("book"), dict):
        out["book"].update({"n_rows": 12, "n_excluded_rows": 0, "n_legs": 12,
                            "n_instruments": 11, "mean_pnl_pct": -2.824,
                            "n_exit": 5, "n_hold": 6})
    return out


def stale_artifact(artifact: dict, as_of: str = "2026-12-06T00:00:00+00:00") -> dict:
    out = json.loads(json.dumps(artifact))
    out["source_as_of"] = as_of
    return out


def _write_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
        fh.write("\n")


def _copy_root(base: str, live_bytes: bytes, art_bytes: bytes,
               pinned_bytes: bytes) -> tuple[str, str]:
    root = os.path.join(base, "repo")
    os.makedirs(os.path.join(root, "docs", "data"), exist_ok=True)
    os.makedirs(os.path.join(root, "tools"), exist_ok=True)
    with open(os.path.join(root, SOURCE_REL), "wb") as fh:
        fh.write(live_bytes)
    with open(os.path.join(root, ARTIFACT_REL), "wb") as fh:
        fh.write(art_bytes)
    with open(os.path.join(root, "docs", "data", "pinned_tracker.json"), "wb") as fh:
        fh.write(pinned_bytes)
    # Copy every tool module: the derivation may live in live_picks_book.py and the
    # verifier imports it, so a partial copy makes the scratch builder fail to import.
    for name in os.listdir(os.path.join(ROOT, "tools")):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(ROOT, "tools", name),
                         os.path.join(root, "tools", name))
    return root, os.path.join(root, ARTIFACT_REL)


def read_pinned(root: str, pinned_file: str | None = None) -> bytes:
    if pinned_file:
        with open(pinned_file, "rb") as fh:
            return fh.read()
    rel = SOURCE_REL.replace(os.sep, "/")
    proc = subprocess.run([git_bin(), "show", f"{PINNED_REF}:{rel}"], cwd=root,
                          capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(2)
    return proc.stdout


def selftest(root: str, pinned_bytes: bytes) -> int:
    """Prove the guard has teeth: mutate scratch copies and require a FAIL."""
    live_path = os.path.join(root, SOURCE_REL)
    with open(live_path, "rb") as fh:
        live_bytes = fh.read()
    with open(os.path.join(root, ARTIFACT_REL), "rb") as fh:
        art_bytes = fh.read()
    live = json.loads(live_bytes)
    art = json.loads(art_bytes)

    # A legitimately refreshed artifact: built from the current live marks.
    build_mod = load_builder(root)
    live_view = build_mod.build(root, live, live_bytes,
                               {"ref": "working-tree"})

    def run_case(name: str, expect_pass: bool, live_obj=None, art_obj=None,
                 mutate_live=False) -> bool:
        base = tempfile.mkdtemp(prefix="picks-guard-case-",
                                dir=os.environ.get("TMPDIR") or tempfile.gettempdir())
        try:
            lb = (json.dumps(live_obj, indent=1).encode() if live_obj is not None
                  else live_bytes)
            ab = (json.dumps(art_obj, indent=1).encode() if art_obj is not None
                  else art_bytes)
            case_root, art_path = _copy_root(base, lb, ab, pinned_bytes)
            case_live = os.path.join(case_root, SOURCE_REL)

            def mutator() -> None:
                with open(case_live, "ab") as fh:
                    fh.write(b"\n")

            rep = run_guard(case_root, pinned_bytes, art_path,
                            mutate=mutator if mutate_live else None)
            passed = not rep.failures
            ok = passed == expect_pass
            print(f"SELFTEST {name}: {'ok' if ok else 'BROKEN'} "
                  f"(expected {'pass' if expect_pass else 'fail'}, got "
                  f"{'pass' if passed else 'fail'})"
                  + ("" if ok else " :: " + "; ".join(rep.failures[:2])))
            return ok
        finally:
            shutil.rmtree(base, ignore_errors=True)

    results = [
        run_case("baseline-pinned-artifact-passes", True),
        run_case("fresh-live-artifact-passes", True, art_obj=live_view),
        run_case("live-12-positions-fails", False, live_obj=mutate_live_twelve(live)),
        run_case("live-3-spy-instruments-fails", False,
                 live_obj=mutate_live_spy_split(live)),
        run_case("artifact-hand-reverted-fails", False, art_obj=revert_artifact(art)),
        run_case("artifact-stale-as-of-fails", False,
                 art_obj=stale_artifact(live_view)),
        run_case("pipeline-that-mutates-live-fails", False, mutate_live=True),
        run_case("restored-input-passes-again", True),
    ]
    print()
    if all(results):
        print("SELFTEST OK - every negative control failed where it had to and the clean "
              "input passed")
        return 0
    print("SELFTEST BROKEN - a control did not behave as designed")
    return 3


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--artifact", default=None)
    ap.add_argument("--pinned-file", default=None,
                    help="read the pinned snapshot from a file instead of git show")
    ap.add_argument("--max-staleness-hours", type=float,
                    default=DEFAULT_MAX_STALENESS_HOURS)
    ap.add_argument("--strict-staleness", action="store_true",
                    help="any lag behind the live file's as_of fails")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    try:
        pinned_bytes = read_pinned(root, args.pinned_file)
    except OSError as exc:
        print(f"cannot read pinned snapshot: {exc}", file=sys.stderr)
        return 2

    if args.selftest:
        return selftest(root, pinned_bytes)

    try:
        rep = run_guard(root, pinned_bytes, args.artifact,
                        args.max_staleness_hours, args.strict_staleness)
    except OSError as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 2
    rep.dump()
    print()
    if rep.failures:
        print(f"FAILED {len(rep.failures)} check(s):")
        for item in rep.failures:
            print(f"  - {item}")
        return 1
    print("OK - live file untouched, artifact current/regenerable, invariants hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
