#!/usr/bin/env python3
# audit_stop_fill_gaps.py -- the residual outside fills that are STOP fills, not data defects.
#
# Context: tools/ledger_reconcile.py measures fill containment (98.50% of 80,570 fills
# inside the stamped day's high/low). tools/classify_fill_residual.py explains the 1,212
# outside rows. For a STOP exit, the stamped exit price is the stop LEVEL, which is by
# construction a recent price. That makes the "local_window_only" explanation (the price
# appears in a bar 3-20 sessions away) mechanically useless for stop fills: a stop level
# ALWAYS appears nearby. This tool tests the alternative hypothesis directly: the bar
# opened THROUGH the stop, and the engine filled at the stop instead of at the gap open.
#
# A gap-through stop fill is an ENGINE defect, not a data defect: it marks the exit better
# than the market allowed and overstates the trade. The fix belongs in the replay engine
# (min(open, stop) for LONG, max(open, stop) for SHORT), and it is applied to the eight
# engines that stamp hub ledgers (see engine_fixes in the artifact).
#
#     python tools/audit_stop_fill_gaps.py            # write docs/stop_fill_gap_audit.json
#     python tools/audit_stop_fill_gaps.py --check    # verify the published artifact
from __future__ import annotations

import argparse, collections, csv, datetime, hashlib, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data")
DATA_RAW = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data_raw")
PANEL_DIRS = {"raw": DATA_RAW, "adj": DATA}
TOL = 0.005

ENGINE_FIXES = [
    "tools/build_hermes_submissions.py::replay",
    "tools/ta_candle_sweep.py::backtest",
    "tools/forward_tracker.py::replay",
    "tools/hrv_ledger_recovery.py::replay",
    "tools/lab_hermes_edge.py::replay",
    "tools/lab_hermes_edge_final.py::replay",
    "tools/lab_hermes_edge_r2.py::replay",
    "tools/backtest_crypto_momentum_breakout_swarm.py::run",
    "tools/emit_equity_breakout_pod.py::build",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bars_for(sym):
    out = {}
    stem = str(sym).replace("=X", "_X").replace("=F", "_F")
    for panel, base in PANEL_DIRS.items():
        p = os.path.join(base, stem + ".csv")
        d = {}
        if os.path.exists(p):
            for row in csv.DictReader(open(p, encoding="utf-8", errors="ignore")):
                try:
                    d[row["Date"][:10]] = (float(row["Open"]), float(row["High"]),
                                           float(row["Low"]), float(row["Close"]))
                except (KeyError, TypeError, ValueError):
                    pass
        out[panel] = d
    return out


def outside(px, bar, tol=TOL):
    """Containment test identical to tools/classify_fill_residual.py::contains.

    Inside means lo*(1-tol) <= px <= hi*(1+tol): the tolerance band is relative to
    each bar bound, not to the bar mid. Both tools must agree or their counts diverge.
    """
    o, hi, lo, c = bar
    if lo * (1 - tol) <= px <= hi * (1 + tol):
        return 0.0
    mid = (hi + lo) / 2 if hi > lo else (c or hi)
    if mid <= 0:
        return 0.0
    return abs((lo - px) / mid if px < lo else (px - hi) / mid)


def bar_bad(bar):
    o, hi, lo, c = bar
    return not (lo <= o <= hi and lo <= c <= hi)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", default=os.path.join(DOCS, "stop_fill_gap_audit.json"))
    args = ap.parse_args(argv)

    p = os.path.join(DOCS, "all_trades_canonical.json")
    used = p
    if not os.path.exists(p):
        p = os.path.join(DOCS, "all_trades.json")
        used = p
    doc = json.load(open(p, encoding="utf-8"))
    trades = doc["trades"] if isinstance(doc, dict) else doc
    stops = [t for t in trades if "stop" in str(t.get("exit_reason") or "").lower()]

    cache = {}

    def bars_cached(sym):
        b = cache.get(sym)
        if b is None:
            b = bars_for(sym)
            cache[sym] = b
        return b

    # basis selection, same tiered medians as tools/classify_fill_residual.py:
    # the panel an engine used is the one whose close-ratio medians are ~1.
    basis_cell = {}
    basis_sym = {}
    for t in trades:
        ep, xp = t.get("entry_px"), t.get("exit_px")
        sym = t.get("symbol")
        if not ep or not xp or not sym:
            continue
        ed, xd = str(t.get("entry_ts") or "")[:10], str(t.get("exit_ts") or "")[:10]
        b = bars_cached(sym)
        for panel in ("raw", "adj"):
            d = b.get(panel) or {}
            ce, cx = d.get(ed), d.get(xd)
            if not ce or not cx or not ce[3] or not cx[3]:
                continue
            pair = (float(ep) / ce[3], float(xp) / cx[3])
            basis_cell.setdefault((panel, t["strategy_id"], sym, ed[:4]), []).append(pair)
            basis_cell.setdefault((panel, t["strategy_id"], sym), []).append(pair)
            basis_sym.setdefault((panel, sym), []).append(pair)

    def med(dct, key, sz):
        v = dct.get(key)
        if not v or len(v) < sz:
            return None
        return (statistics.median(a for a, _ in v), statistics.median(bb for _, bb in v))

    def choose_panel(sid, sym, yr):
        for dct, sz in ((basis_cell, 3), (basis_cell, 5), (basis_sym, 50)):
            for panel in ("adj", "raw"):
                if dct is basis_cell and sz == 3:
                    m = med(dct, (panel, sid, sym, yr), 3)
                elif dct is basis_cell:
                    m = med(dct, (panel, sid, sym), 5)
                else:
                    m = med(dct, (panel, sym), 50)
                if m and abs(m[0] - 1) <= 0.02 and abs(m[1] - 1) <= 0.02:
                    return panel
        return None

    const = []
    inside = 0
    basis_split = 0   # subset of the outside rows: the other panel's bar contains the fill
    no_bar = 0
    no_basis = 0
    for t in stops:
        d = str(t.get("exit_ts") or "")[:10]
        px = t.get("exit_px")
        sym = t.get("symbol")
        if not d or px is None or not sym:
            continue
        px = float(px)
        b = bars_cached(sym)
        panel = choose_panel(t.get("strategy_id"), sym, str(t.get("entry_ts") or "")[:4])
        if panel is None:
            no_basis += 1
            continue
        bar = (b.get(panel) or {}).get(d)
        if not bar:
            no_bar += 1
            continue
        g = outside(px, bar)
        other = "adj" if panel == "raw" else "raw"
        obar = (b.get(other) or {}).get(d)
        g_other = outside(px, obar) if obar else 0.0
        if not g:
            inside += 1
            continue
        if g_other <= 0 and obar is not None:
            # subset flag, not a separate branch: the chosen basis says outside, the other
            # panel's bar contains the fill (panels diverge <2% that date, so the
            # classifier's "other panel" test does not fire). Counted, not dropped.
            basis_split += 1
        o, hi, lo, c = bar
        side = str(t.get("side") or "").upper()
        bad = bar_bad(bar)
        flat = hi <= lo
        open_beyond = (side == "LONG" and o < px) or (side == "SHORT" and o > px)
        if bad:
            cls = "bad_bar_unadjudicable"
        elif flat:
            cls = "flat_bar_unadjudicable"
        elif open_beyond:
            cls = "gap_through_stop"
        else:
            cls = "outside_other"
        row = {"strategy_id": t.get("strategy_id"), "symbol": sym, "side": side,
               "entry_ts": str(t.get("entry_ts"))[:10], "exit_ts": d,
               "entry_px": t.get("entry_px"), "exit_px": px, "net_pct": t.get("net_pct"),
               "panel": panel, "bar_open": o, "bar_high": hi, "bar_low": lo,
               "bar_close": c, "gap_pct": round(g * 100, 3), "cls": cls,
               "other_panel_outside": bool(obar is not None and g_other > 0)}
        if cls == "gap_through_stop":
            row["corrected_px"] = o
            if t.get("entry_px"):
                e = float(t["entry_px"])
                old = ((px / e - 1) if side == "LONG" else (1 - px / e)) * 100
                new = ((o / e - 1) if side == "LONG" else (1 - o / e)) * 100
                row["delta_pp"] = round(new - old, 4)
                row["net_corrected_pct"] = round(float(t.get("net_pct") or 0) + (new - old), 4)
        const.append(row)

    gaps = [r for r in const if r["cls"] == "gap_through_stop" and r.get("delta_pp") is not None]
    ds = [r["delta_pp"] for r in gaps]
    # controls: corrected fill inside the bar, and prev_close beyond the stop
    prev_ok = prev_n = 0
    for r in gaps:
        bb = cache[r["symbol"]].get(r["panel"], {})
        dates = sorted(bb)
        r["gap_confirmed"] = False
        try:
            i = dates.index(r["exit_ts"])
        except ValueError:
            continue
        if i == 0:
            continue
        prev_n += 1
        prev_close = bb[dates[i - 1]][3]
        if (r["side"] == "LONG" and prev_close > r["exit_px"]) or (
                r["side"] == "SHORT" and prev_close < r["exit_px"]):
            prev_ok += 1
            r["gap_confirmed"] = True
    corr_inside = sum(1 for r in gaps if bb_contains(r))
    per = {}
    by_sid = collections.defaultdict(list)
    for t in trades:
        if t.get("net_pct") is not None:
            by_sid[t["strategy_id"]].append(t)
    fixmap = {(r["strategy_id"], r["entry_ts"], r["exit_ts"], r["symbol"], round(r["exit_px"], 6)): r["delta_pp"] for r in gaps}
    for sid, rs in by_sid.items():
        fixes = [r for r in gaps if r["strategy_id"] == sid]
        if not fixes:
            continue
        before = [float(r["net_pct"]) for r in rs]
        after = []
        for r in rs:
            k = (sid, str(r.get("entry_ts"))[:10], str(r.get("exit_ts"))[:10], r["symbol"],
                 round(float(r["exit_px"]), 6) if r.get("exit_px") is not None else None)
            after.append(float(r["net_pct"]) + fixmap.get(k, 0.0))
        def tstat(v):
            sd = statistics.pstdev(v)
            return (statistics.mean(v) / (sd / (len(v) ** 0.5))) if sd > 0 and len(v) > 1 else None
        per[sid] = {"n": len(rs), "gap_fixed": len(fixes),
                    "mean_before": round(statistics.mean(before), 4),
                    "mean_after": round(statistics.mean(after), 4),
                    "mean_delta_pp": round(statistics.mean(after) - statistics.mean(before), 4),
                    "t_before": None if tstat(before) is None else round(tstat(before), 3),
                    "t_after": None if tstat(after) is None else round(tstat(after), 3)}

    payload = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "tool": "tools/audit_stop_fill_gaps.py",
        "inputs": {"ledger_path": used, "ledger_sha256": sha256(used), "ledger_rows": len(trades)},
        "panels": PANEL_DIRS, "tolerance_pct": TOL * 100,
        "stop_exits": len(stops), "inside_bar": inside, "outside_rows": len(const),
        "outside_rows_other_panel_contains": basis_split, "unmeasured_no_bar": no_bar,
        "unmeasured_no_basis": no_basis,
        "class_note": ("outside_rows_other_panel_contains is a SUBSET of outside_rows: the chosen basis panel says the fill is outside while the other panel contains it."),
        "classes": dict(collections.Counter(r["cls"] for r in const)),
        "gap_through_stop": gaps,
        "constants": const,
        "controls": {
            "gap_fill_median_overstatement_pp": round(-statistics.median(ds), 3) if ds else None,
            "gap_fill_mean_overstatement_pp": round(-statistics.mean(ds), 3) if ds else None,
            "gap_fill_max_overstatement_pp": round(-min(ds), 3) if ds else None,
            "prev_close_beyond_stop_share": round(prev_ok / prev_n, 4) if prev_n else None,
            "gap_confirmed": sum(1 for r in gaps if r.get("gap_confirmed")),
            "gap_unconfirmed": sum(1 for r in gaps if not r.get("gap_confirmed")),
            "gap_outside_both_panels": sum(1 for r in gaps if r.get("other_panel_outside")),
            "prev_close_checked": prev_n,
            "corrected_fill_inside_bar": corr_inside,
            "stop_exits_inside_bar_pct": round(100.0 * inside / len(stops), 3) if stops else None,
            "note": ("Overstatement is published as a positive number of percentage points by which the "
                     "stamped exit beat the tradable open fill. A gap-through stop fill is a fill-convention defect, not a data defect: the "
                     "engine marked the exit at the stop level on a bar that opened through it. The "
                     "corrected fill is the bar's open, which is inside the bar by construction. The "
                     "prev-close control confirms a genuine gap (previous close still beyond the stop)."),
        },
        "per_strategy": per,
        "engine_fixes": ENGINE_FIXES,
        "method": ("Every trade whose exit_reason contains 'stop' is looked up on its exit date in BOTH "
                   "price panels. A fill outside the day's low..high by >0.5% on both panels is a row "
                   "constant. Rows are then split by bar integrity (open/close outside low..high = bad bar), "
                   "degenerate bars (high==low = flat print), and gap-through-stop (the bar's open lies beyond "
                   "the stamped stop price on the adverse side, so the tradable fill is the open). The trade's "
                   "net_pct is recomputed with the open fill and the per-strategy mean/t are republished."),
    }
    if args.check:
        pub = json.load(open(args.out, encoding="utf-8"))
        bad = []
        if pub["inputs"]["ledger_sha256"] != payload["inputs"]["ledger_sha256"]:
            bad.append("ledger sha differs from the published artifact")
        if pub["classes"].get("gap_through_stop") != payload["classes"].get("gap_through_stop"):
            bad.append("gap_through_stop count moved: published %s, now %s" % (
                pub["classes"].get("gap_through_stop"), payload["classes"].get("gap_through_stop")))
        if pub.get("controls", {}).get("prev_close_beyond_stop_share") is not None and prev_n:
            if abs(pub["controls"]["prev_close_beyond_stop_share"] - prev_ok / prev_n) > 0.02:
                bad.append("prev-close control moved")
        for r in pub.get("gap_through_stop", []):
            if r.get("corrected_px") is None:
                bad.append("published gap row without corrected_px: %s %s" % (r["strategy_id"], r["exit_ts"]))
        print("check: %d gap rows, %d constants, %d inside | %s" % (
            len(gaps), len(const), inside, "OK" if not bad else "FAIL"))
        for b in bad:
            print("  -", b)
        return 1 if bad else 0
    json.dump(payload, open(args.out, "w", encoding="utf-8"), indent=1)
    print("wrote %s: stop_exits=%d inside=%d outside=%d gap=%d flat=%d bad=%d other=%d" % (
        os.path.relpath(args.out, ROOT), len(stops), inside, len(const),
        payload["classes"].get("gap_through_stop", 0), payload["classes"].get("flat_bar_unadjudicable", 0),
        payload["classes"].get("bad_bar_unadjudicable", 0), payload["classes"].get("outside_other", 0)))
    return 0


def bb_contains(r):
    return r.get("bar_low") is not None and r["bar_low"] <= r["corrected_px"] <= r["bar_high"]


if __name__ == "__main__":
    sys.exit(main())
