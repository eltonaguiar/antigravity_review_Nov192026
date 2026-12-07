#!/usr/bin/env python3
"""Acceptance tests for the by_instrument aggregation and the EXIT/HOLD action.

These are the checks the kanban card was accepted on, made executable:

  * running the tracker on the pinned snapshot reproduces 11 positions / 9 instruments /
    mean -2.972% / 6 EXIT legs, with no hand-edited raw data;
  * SPY's three legs collapse to one instrument row at 27.273% of the book with 3 leg_ids;
  * the USD-basket row is excluded from position counts and from every mean;
  * the old 12-row view is reproduced deliberately (-2.824 at 4e0f59d) and is DEAD: the
    tracker's summary no longer carries a row-count headline or a ``real_positions`` alias;
  * the action is close-based and per leg; the morning audit's missed IWM is EXIT at the
    pinned 18:56 close, and flips back to HOLD on the 19:28 re-mark;
  * T-CONTROL-SPY is HOLD under the book rule even though its hub ``sl_px`` (734.94) is above
    the mark, proving the action does not read the secondary bracket (defect D-b);
  * the post-exit split is reported separately (-4.689% exits vs -0.913% survivors), never
    as one blended headline.

Run: python tests/test_live_picks_book.py
Exit 0 = all checks pass.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import live_picks_book as book_mod  # noqa: E402

PINNED = "a892cac"          # spec SS0 pinned snapshot, as_of 2026-12-07T18:56:34Z
PRE_REMARK = "4e0f59d"      # 18:23 snapshot that the -2.824 headline came from

checks = 0


def ok(cond: bool, msg: str) -> None:
    global checks
    checks += 1
    if not cond:
        raise AssertionError(msg)


def close(a, b, tol=0.001) -> bool:
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tol


def check_picks(ref: str, *extra: str) -> dict:
    """Run the tracker against a git ref into a temp file and return the written JSON."""
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tools", "check_picks.py"),
             "--ref", ref, "--out", path, *extra],
            cwd=ROOT, capture_output=True, text=True)
        ok(proc.returncode == 0,
           f"check_picks --ref {ref} exited {proc.returncode}: {proc.stderr.strip()}")
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def main() -> int:
    source = book_mod.load_source(ref=PINNED)
    book = book_mod.derive_book(source)
    b, post = book["book"], book["post_exit"]
    legs = book["positions"]
    inst = book["by_instrument"]

    # ---- 1. the headline counts are legs and instruments, not rows
    ok(b["n_rows"] == 12, f"n_rows {b['n_rows']} != 12")
    ok(b["n_legs"] == 11, f"n_legs {b['n_legs']} != 11")
    ok(b["n_instruments"] == 9, f"n_instruments {b['n_instruments']} != 9")
    ok(len(legs) == 11 and len(inst) == 9, "positions/by_instrument lengths disagree with book")
    ok(close(b["mean_pnl_pct"], -2.972), f"mean {b['mean_pnl_pct']} != -2.972")
    ok(close(b["weighted_mean_pnl_pct"], -2.972), "equal-notional weighted mean != unweighted mean")
    ok(close(b["excess_vs_cash_pp"], -7.207), f"excess {b['excess_vs_cash_pp']} != -7.207")

    # ---- 2. the USD basket is a memo, never a position and never in a mean
    excluded = book["excluded"]
    ok(len(excluded) == 1, f"excluded {len(excluded)} rows != 1")
    ok("USD basket" in excluded[0]["symbol"], "the excluded row is not the USD basket")
    ok(not any(l["symbol"].startswith("USD basket") for l in legs), "basket leaked into legs")
    leg_pnl = sum(l["pnl_pct"] for l in legs)
    ok(close(leg_pnl / 11, b["mean_pnl_pct"]),
       "book mean is not the mean of the 11 legs")
    # The basket's +0.004 must not move the mean: deleting it changes nothing.
    src_no_basket = dict(source)
    src_no_basket["picks"] = [r for r in source["picks"]
                              if isinstance(r.get("entry_px"), (int, float))]
    ok(close(book_mod.derive_book(src_no_basket)["book"]["mean_pnl_pct"], b["mean_pnl_pct"]),
       "removing the non-position row changed the book mean - it was in a mean")

    # ---- 3. SPY: 3 legs -> 1 instrument at 27.273%, PARTIAL_EXIT, auditable leg_ids
    spy = next(i for i in inst if i["symbol"] == "SPY")
    ok(spy["legs"] == 3, f"SPY legs {spy['legs']} != 3")
    ok(close(spy["weight_pct"], 27.273), f"SPY weight {spy['weight_pct']} != 27.273")
    ok(len(spy["leg_ids"]) == 3 and len(set(spy["leg_ids"])) == 3, "SPY leg_ids not distinct")
    spy_legs = [l for l in legs if l["symbol"] == "SPY"]
    ok(sorted(l["leg_id"] for l in spy_legs) == sorted(spy["leg_ids"]),
       "SPY leg_ids do not map back to the three SPY legs")
    ok(spy["action"] == "PARTIAL_EXIT" and spy["exits"] == 1 and spy["holds"] == 2,
       f"SPY rollup {spy['action']} {spy['exits']}/{spy['holds']} != PARTIAL_EXIT 1/2")
    ok(close(sum(i["weight_pct"] for i in inst), 100.0, 0.5), "instrument weights do not sum to 100")
    ok(sum(i["legs"] for i in inst) == 11, "instrument leg counts do not sum to 11")

    # ---- 4. the legacy 12-row path reproduces -2.824 and is explicitly dead
    pre = book_mod.load_source(ref=PRE_REMARK)
    legacy_pre = book_mod.legacy_row_view(pre)
    ok(legacy_pre["dead"] is True, "legacy_row_view is not marked dead")
    ok(close(legacy_pre["legacy_sum_over_priced"], -2.824),
       f"legacy formula {legacy_pre['legacy_sum_over_priced']} != reported -2.824 at {PRE_REMARK}")
    legacy_pin = book_mod.legacy_row_view(source)
    ok(close(legacy_pin["mean_over_rows"], -2.724),
       f"honest 12-row mean {legacy_pin['mean_over_rows']} != -2.724")
    ok(close(legacy_pin["mean_over_rows"], -2.724) and
       not close(legacy_pin["mean_over_rows"], b["mean_pnl_pct"]),
       "the 12-row view is not distinguishable from the 11-leg book mean")
    # The bug is a denominator error: 12 values / 11 priced rows, not 12.
    ok(close(legacy_pre["sum_pnl_all_rows"] / 11, -2.824),
       "the reported -2.824 is not sum(all rows)/priced rows")

    # ---- 5. action: exactly EXIT/HOLD per leg, close-based, 6 EXIT
    ok(all(l["action"] in ("EXIT", "HOLD") for l in legs), "a leg has an action outside EXIT/HOLD")
    ok(all(l["action_basis"] == "close 2026-12-07" for l in legs),
       "action_basis does not name the daily close")
    for l in legs:
        want = "EXIT" if l["mark_px"] <= l["stop_px"] else "HOLD"
        ok(l["action"] == want, f"{l['symbol']}/{l['strategy']} action {l['action']} != {want}")
        ok((l["breach_kind"] == "close below stop") == (l["action"] == "EXIT"),
           f"{l['symbol']} breach_kind inconsistent with action")
    ok(b["n_exit"] == 6 and b["n_hold"] == 5,
       f"EXIT/HOLD {b['n_exit']}/{b['n_hold']} != 6/5")
    iwm = next(l for l in legs if l["symbol"] == "IWM")
    ok(iwm["action"] == "EXIT", "IWM is not EXIT on the pinned close (the morning audit missed it)")
    ok(iwm["stop_px"] == 271.95 and iwm["mark_px"] == 271.7, "IWM stop/mark moved off the pinned close")
    # ... and the same rule flips it back on a re-mark, which is why action_basis is recorded.
    # (Use a controlled copy: the 19:28 re-mark exists only in the working tree, not in 070d84a.)
    remarled = json.loads(json.dumps(source))
    for r in remarled["picks"]:
        if r.get("symbol") == "IWM":
            r["mark_px"] = 272.12
            r["pnl_pct"] = -3.38
    flipped = book_mod.derive_book(remarled)
    iwm_flipped = next(l for l in flipped["positions"] if l["symbol"] == "IWM")
    ok(iwm_flipped["action"] == "HOLD" and iwm_flipped["mark_px"] == 272.12,
       "IWM did not flip to HOLD when its close moved back above the stop")
    ok(flipped["book"]["n_exit"] == 5, f"re-marked EXIT count {flipped['book']['n_exit']} != 5")

    # ---- 6. D-b: the secondary hub bracket must not govern the action
    tcontrol = next(l for l in legs if l["strategy"] == "T-CONTROL-SPY")
    ok(tcontrol["stop_px"] == 714.52, f"T-CONTROL canonical stop {tcontrol['stop_px']} != 714.52")
    ok(tcontrol["source_bracket_px"] == 734.94, "T-CONTROL sl_px 734.94 not retained for audit")
    ok(tcontrol["mark_px"] > tcontrol["stop_px"], "T-CONTROL mark is not above the canonical stop")
    ok(tcontrol["action"] == "HOLD",
       "T-CONTROL action was decided by sl_px instead of the book's stop_px")

    # ---- 7. post-exit split exposed, not blended
    ok(post["n_survivors"] == b["n_hold"] == 5, "survivors != HOLD legs")
    ok(close(post["mean_pnl_pct"], -0.913), f"survivors mean {post['mean_pnl_pct']} != -0.913")
    ok(close(post["realised_on_exits_mean_pct"], -4.689),
       f"exits mean {post['realised_on_exits_mean_pct']} != -4.689")
    ok(close(post["excess_vs_cash_pp"], -5.148), f"survivors excess {post['excess_vs_cash_pp']} != -5.148")
    ok(post["blended_headline_allowed"] is False, "a blended headline is allowed")

    # ---- 8. structural invariants, including bracket identity
    ok(book_mod.invariant_failures(book) == [], f"invariants: {book_mod.invariant_failures(book)}")
    ok(book_mod.pinned_failures(book) == [], f"pinned: {book_mod.pinned_failures(book)}")

    # ---- 9. the tracker writes the corrected book, not raw rows
    written = check_picks(PINNED, "--expect-pinned")
    s = written["summary"]
    ok(len(written["picks"]) == 12, "the source still has 12 rows")
    ok(s["positions"] == 11, f"tracker summary.positions {s['positions']} != 11")
    ok(s["positions"] != len(written["picks"]), "summary.positions is still the row count")
    ok("real_positions" not in s, "the old real_positions alias survived - the 12-position path is not dead")
    ok(s["instruments"] == 9, f"tracker summary.instruments {s['instruments']} != 9")
    ok(close(s["mean_pnl_pct"], -2.972), f"tracker mean {s['mean_pnl_pct']} != -2.972")
    ok(s["n_exit"] == 6 and s["n_hold"] == 5, "tracker action counts != 6/5")
    ok(len(written["by_instrument"]) == 9, "tracker by_instrument is not 9 rows")
    ok(written["book"]["n_legs"] == 11 and written["book"]["n_instruments"] == 9,
       "tracker book block disagrees")
    ok(len(written["excluded"]) == 1 and not written["excluded"][0].get("action"),
       "the USD basket was given an action")
    ok(all(p.get("action") in ("EXIT", "HOLD") for p in written["picks"]
           if isinstance(p.get("entry_px"), (int, float))), "a written leg has no action")
    ok(all("action" not in p for p in written["picks"]
           if not isinstance(p.get("entry_px"), (int, float))), "a non-position row was given an action")
    ok(written["schema_violations"] == [], "tracker reported schema violations on the pinned snapshot")

    # ---- 10. optional close mode obeys the book stop, not sl_px
    closed = check_picks(PINNED, "--close")
    ex = [p for p in closed["picks"] if isinstance(p.get("entry_px"), (int, float))
          and p.get("action") == "EXIT"]
    ok(len(ex) == 6 and all(p.get("status") == "CLOSED_STOP_ASSUMED" for p in ex),
       "close mode did not close exactly the 6 EXIT legs")
    ok(all(p.get("exit_px") == p.get("stop_px") for p in ex), "assumed fill is not the canonical stop")
    tc = next(p for p in closed["picks"] if p.get("strategy") == "T-CONTROL-SPY")
    ok(tc.get("action") == "HOLD" and "exit_px" not in tc,
       "close mode closed T-CONTROL-SPY at sl_px - D-d/D-b regressed")

    print(f"PASS - {checks} checks: 11 legs / 9 instruments / -2.972% / 6 EXIT "
          f"on {PINNED}; legacy -2.824 reproduced and dead")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL after {checks} checks: {exc}")
        sys.exit(1)
