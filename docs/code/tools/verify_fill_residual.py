#!/usr/bin/env python3
# Verify docs/fill_residual_classification.json against the ledger and the price panels.
#
# The artifact answers "what are the 1,212 fill rows outside their stamped day's range?".
# Its unit is the LEG (one fill price) because entry and exit are separate fills; a row's
# class is its worst leg. Every membership is re-derived here from the raw panels, so the
# artifact cannot pass on its own counters:
#
#  1 identity        measured == inside + outside rows; rows and legs both sum
#  2 coverage        every outside row is a real ledger trade
#  3 unexplained     every unexplained leg is >5% outside its bar and fits NO bar within
#                    +/-20 sessions on EITHER panel
#  4 localised       every date_shift_localised leg fits nothing 3-20 sessions away
#  5 local_window    every local_window_only leg DOES fit within +/-20 sessions
#  6 control         the adjacent-fit control reproduces (<=0.5 pp) and is >=90%
#  7 plausibility    published gap medians reproduce from the rows
#  8 both ways       the withdrawn rule ("fits +/-2 => date shift") would label a sampled
#                    local_window leg as a date shift, and the current rule does not
#
#     python tools/verify_fill_residual.py            # exit 0 pass / 1 fail
from __future__ import annotations

import bisect, importlib.util, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

_spec = importlib.util.spec_from_file_location("cfr", os.path.join(HERE, "classify_fill_residual.py"))
cfr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cfr)

TOL = 0.005
WINDOW = 20
NEAR = 2
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + ("  -- " + detail if detail else ""))


_bars = {}


def bars(sym, panel):
    k = (sym, panel)
    if k not in _bars:
        _bars[k] = cfr.ohlc(sym, panel)
    return _bars[k]


def contains(b, idx, price):
    if not (0 <= idx < len(b)):
        return False
    z = b[idx]
    return z[3] * (1 - TOL) <= price <= z[2] * (1 + TOL)


def window_fit(b, idx, price, lo, hi):
    return any(contains(b, idx + sh, price) for sh in range(lo, hi + 1) if sh)


def leg_windows(sym, dt, px):
    near2 = mid = False
    for pn in ("adj", "raw"):
        bb = bars(sym, pn)
        if not bb:
            continue
        dd = [z[0] for z in bb]
        i = bisect.bisect_left(dd, dt)
        if i >= len(dd) or dd[i] != dt:
            continue
        near2 = near2 or window_fit(bb, i, px, -NEAR, NEAR)
        mid = mid or (window_fit(bb, i, px, -WINDOW, -(NEAR + 1)) or
                      window_fit(bb, i, px, NEAR + 1, WINDOW))
    return near2, mid


def outside_legs(r):
    """[(date, price, gap)] for the legs of this row that fall outside their stamped bar."""
    panel = r.get("panel") or "adj"
    b = bars(r["symbol"], panel)
    d = [z[0] for z in b]
    out = []
    for dt, pk in (("entry_ts", "entry_px"), ("exit_ts", "exit_px")):
        px = float(r[pk])
        i = bisect.bisect_left(d, r[dt])
        if i >= len(d) or d[i] != r[dt]:
            continue
        if not contains(b, i, px):
            out.append((r[dt], px, abs(cfr.gap_pct(px, b[i]))))
    return out


def main():
    rep = json.load(open(os.path.join(DOCS, "fill_residual_classification.json"), encoding="utf-8"))
    rows = rep["outside_rows"]
    cls, clsl = rep["classes"], rep["classes_leg"]

    check("1 identity: rows and legs both sum",
          rep["measured"] == rep["inside"] + rep["outside_total"]
          and sum(cls.values()) == rep["outside_total"]
          and sum(clsl.values()) == rep["legs_outside"],
          "measured={:,} inside={:,} rows={:,} legs={:,}".format(
              rep["measured"], rep["inside"], rep["outside_total"], rep["legs_outside"]))

    trades = json.load(open(os.path.join(DOCS, "all_trades.json"), encoding="utf-8"))
    key = {(t["strategy_id"], t["symbol"], t["entry_ts"][:10], t["exit_ts"][:10])
           for t in trades if t.get("entry_ts") and t.get("exit_ts")}
    missing = [r for r in rows
               if (r["strategy_id"], r["symbol"], r["entry_ts"], r["exit_ts"]) not in key]
    check("2 coverage: every outside row is a ledger trade", not missing,
          "{} unmatched".format(len(missing)))

    bad_unexp, bad_loc, bad_win = [], [], []
    n_unexp = n_loc = n_win = 0
    for r in rows:
        legs = outside_legs(r)
        classes = r.get("leg_classes") or [r["cls"]] * max(1, len(legs))
        for (dt, px, gap), k in zip(legs, classes):
            near2, mid = leg_windows(r["symbol"], dt, px)
            if k == "unexplained":
                n_unexp += 1
                if gap <= 0.05 or near2 or mid:
                    bad_unexp.append((r["strategy_id"], r["symbol"], dt, round(gap, 4)))
            elif k == "date_shift_localised":
                n_loc += 1
                if mid or not near2:
                    bad_loc.append((r["strategy_id"], r["symbol"], dt))
            elif k == "local_window_only":
                n_win += 1
                if not (near2 or mid):
                    bad_win.append((r["strategy_id"], r["symbol"], dt))
    check("3 unexplained legs: >5% outside and no bar within +/-20 sessions on either panel",
          not bad_unexp, "{:,} legs checked, {} violating".format(n_unexp, len(bad_unexp)))
    check("4 localised legs: fit +/-2 and nothing 3-20 sessions away",
          not bad_loc, "{:,} legs checked, {} violating".format(n_loc, len(bad_loc)))
    check("5 local_window legs: do fit within +/-20 sessions",
          not bad_win, "{:,} legs checked, {} violating".format(n_win, len(bad_win)))

    # 6 control, recomputed from the chosen panel over outside legs
    legs_n = adj = also = 0
    for r in rows:
        if r["cls"] == "cache_self_inconsistent":
            continue
        panel = r.get("panel") or "adj"
        b = bars(r["symbol"], panel)
        d = [z[0] for z in b]
        for dt, px, _ in outside_legs(r):
            i = bisect.bisect_left(d, dt)
            near2 = window_fit(b, i, px, -NEAR, NEAR)
            mid = (window_fit(b, i, px, -WINDOW, -(NEAR + 1)) or
                   window_fit(b, i, px, NEAR + 1, WINDOW))
            legs_n += 1
            if near2:
                adj += 1
                if mid:
                    also += 1
    pub = rep["controls"]["adjacent_also_3_20_pct"]
    rec = 100.0 * also / max(1, adj)
    check("6 control: adjacent-fit also-3-20 reproduces and is >= 90%",
          abs(rec - pub) <= 0.5 and rec >= 90.0,
          "published {:.1f}%  recomputed {:.1f}%  (legs {:,})".format(pub, rec, legs_n))

    bad_pl = []
    for k, v in rep["plausibility"].items():
        if not v.get("gap_median_pct"):
            continue
        gaps = [r["gap_pct"] for r in rows if r["cls"] == k and r.get("gap_pct") is not None]
        if not gaps or abs(statistics.median(gaps) - v["gap_median_pct"]) > 0.01:
            bad_pl.append(k)
    check("7 plausibility: published gap medians reproduce from the rows", not bad_pl,
          "{} mismatches".format(len(bad_pl)))

    # 8 both ways: the withdrawn rule would have called a local_window leg a date shift
    sample = None
    for r in rows:
        for (dt, px, _), k in zip(outside_legs(r), r.get("leg_classes") or []):
            if k == "local_window_only":
                near2, mid = leg_windows(r["symbol"], dt, px)
                if near2:
                    sample = (r["strategy_id"], dt, k)
                    break
        if sample:
            break
    check("8 both ways: a near2 local_window leg exists and is NOT labelled date shift",
          sample is not None, str(sample))

    fails = [n for n, ok in results if not ok]
    print("\n{}/{} PASS".format(len(results) - len(fails), len(results)))
    if fails:
        print("FAILED:", ", ".join(fails))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
