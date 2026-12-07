#!/usr/bin/env python3
# Classify the residual fill-containment failures, with a control for every class.
#
# tools/ledger_reconcile.py publishes the assumption-free containment test: 79,358 of
# 80,570 fills (98.50%) lie inside the stamped day's high/low on the price basis their
# engine used. It leaves 1,212 fills outside, 231 of them on bars whose own close is
# outside its own high/low. "Outside" is not a finding until each fill has a reason,
# because the reasons have different consequences. This tool supplies the reasons AND
# the control that shows whether each reason discriminates.
#
# The first attempt at this classified 556 of the 1,212 as "fits a neighbouring day, so
# the date is off by a bar". A control killed that class: 94.1% of those legs ALSO fit a
# bar 3-20 sessions away, i.e. any price slightly outside one day's range sits inside a
# neighbouring week's range. A match that happens almost everywhere is not evidence of a
# date shift. The same control is applied to the panel test: the adjusted and unadjusted
# panels differ by a median 1.7% on the sampled dates, so "fits the other panel" is only
# material where the two panels actually diverge.
#
# Final taxonomy (mutually exclusive, in this order):
#   cache_self_inconsistent  the offending bar's own close is outside its own high/low
#   gap_through_stop         a STOP exit stamped at the stop level on a bar that opened
#                            through it: the tradable fill is the bar's open. Measured by
#                            tools/audit_stop_fill_gaps.py (63 rows, median 1.82 pp of
#                            overstatement per affected trade). A stop level is a recent
#                            price, so the local-window test would otherwise "explain" it.
#   vendor_flat_bar          a STOP exit on a bar whose high == low: a degenerate print
#                            that cannot adjudicate the fill either way (<uncertain>).
#   other_panel_material_fit same-day fit on the other panel where the two panels differ
#                            by >= 2% on that date (a real basis split, not a knife edge)
#   date_shift_localised     offending leg fits only bars within +/-2 sessions and nowhere
#                            in +/-3..20 (a genuine off-by-a-bar signature)
#   local_window_only        fits some bar 3-20 sessions away: the price is plausible for
#                            the instrument around that date, just not on the stamped day
#   near_miss_0.5_2pct       fits nothing within +/-20 sessions; outside the bar by <=2%
#   near_miss_2_5pct         same, 2-5%
#   unexplained              fits nothing within +/-20 sessions on either panel and is >5%
#                            outside the bar. The only class that could be a fabricated
#                            price; every row is published individually with its bars.
#
# Output: docs/fill_residual_classification.json (inputs sha256-stamped, control numbers
# included, every outside fill listed).
#
#     python tools/classify_fill_residual.py             # report + write the JSON
#     python tools/classify_fill_residual.py --no-write  # print only
from __future__ import annotations

import argparse, bisect, collections, csv, datetime, hashlib, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data")
DATA_RAW = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data_raw")
PANEL_DIRS = {"adj": DATA, "raw": DATA_RAW}
PANELS = ("adj", "raw")

SYMBOL_ALIASES = {
    "BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD", "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD", "LTCUSDT": "LTC-USD", "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD",
    "ETH": "ETH-USD", "BTC": "BTC-USD", "SOL": "SOL-USD",
}

TOL = 0.005       # containment tolerance, same as ledger_reconcile.py
FIT = 0.02        # basis-fit tolerance
PANEL_MIN_DIFF = 0.02   # panels must differ this much for a "other panel" fit to be material
NEAR1 = 0.02
NEAR2 = 0.05
NEAR_SHIFT = 2
WINDOW = 20


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def path_for(sym, panel):
    if not sym:
        return None
    base = PANEL_DIRS.get(panel, DATA)
    stem = str(sym).replace("=X", "_X").replace("=F", "_F")
    p = os.path.join(base, stem + ".csv")
    if os.path.exists(p):
        return p
    alias = SYMBOL_ALIASES.get(str(sym))
    if alias:
        p = os.path.join(base, alias + ".csv")
        return p if os.path.exists(p) else None
    return None


def ohlc(sym, panel):
    p = path_for(sym, panel)
    if not p:
        return None
    out = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for row in csv.DictReader(fh):
            try:
                o = float(row["Open"]); c = float(row["Close"])
                hi = float(row["High"]) if row.get("High") else o
                lo = float(row["Low"]) if row.get("Low") else o
            except (KeyError, TypeError, ValueError):
                continue
            out.append((row["Date"][:10], o, hi, lo, c))
    return sorted(out) or None


def gap_pct(price, bar):
    # distance outside [low, high] as a fraction of the bar's mid
    lo, hi = bar[3], bar[2]
    mid = (lo + hi) / 2 if hi > lo else (bar[4] or hi)
    if lo <= price <= hi:
        return 0.0
    return (lo - price) / mid if price < lo else (price - hi) / mid


def bar_bad(bar):
    return bar[4] < bar[3] * (1 - 1e-9) or bar[4] > bar[2] * (1 + 1e-9)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--samples", type=int, default=12)
    args = ap.parse_args(argv)

    trades_path = os.path.join(DOCS, "all_trades.json")
    canon_path = os.path.join(DOCS, "all_trades_canonical.json")
    raw_trades = json.load(open(trades_path, encoding="utf-8"))
    canon = json.load(open(canon_path, encoding="utf-8")) if os.path.exists(canon_path) else None
    trades = canon["trades"] if canon else raw_trades
    ledger_used = canon_path if canon else trades_path
    inputs = {"ledger_path": ledger_used, "ledger_sha256": sha256(ledger_used),
              "ledger_rows": len(trades), "raw_export_sha256": sha256(trades_path)}

    valid = [t for t in trades if t.get("entry_ts") and t.get("exit_ts")]
    _bars = {p: {} for p in PANELS}

    def bars_p(sym, panel):
        c = _bars[panel]
        if sym not in c:
            c[sym] = ohlc(sym, panel)
        return c[sym]

    def dates_p(sym, panel):
        b = bars_p(sym, panel)
        return [z[0] for z in b] if b else None

    def stamp_pos(b, dates, ed, xd):
        if not b or not dates:
            return None
        if ed < dates[0] or xd > dates[-1]:
            return None
        ie = bisect.bisect_left(dates, ed)
        ix = bisect.bisect_left(dates, xd)
        if ie >= len(b) or ix >= len(b) or ix < ie:
            return None
        if dates[ie] != ed or dates[ix] != xd:
            return None
        return ie, ix

    # pass 1: basis ratios per (panel, strategy, symbol[, year])
    _basis = collections.defaultdict(list)
    _bkey2 = collections.defaultdict(list)
    _bkey1 = collections.defaultdict(list)
    cands = []
    for t in valid:
        ep, xp = t.get("entry_px"), t.get("exit_px")
        if not ep or not xp or not t.get("symbol"):
            continue
        sym = t["symbol"]
        ed, xd = t["entry_ts"][:10], t["exit_ts"][:10]
        stamped = []
        for panel in PANELS:
            b = bars_p(sym, panel)
            if not b:
                continue
            pos = stamp_pos(b, dates_p(sym, panel), ed, xd)
            if pos is None:
                continue
            stamped.append((panel, b, pos))
            ie, ix = pos
            ce, cx = b[ie], b[ix]
            if ce[4] and cx[4]:
                pair = (float(ep) / ce[4], float(xp) / cx[4])
                _basis[(panel, t["strategy_id"], sym, ed[:4])].append(pair)
                _bkey2[(panel, t["strategy_id"], sym)].append(pair)
                _bkey1[(panel, sym)].append(pair)
        if stamped:
            cands.append((t, stamped))

    def med_pair(dct, key, minsz):
        v = dct.get(key)
        if not v or len(v) < minsz:
            return None
        return (statistics.median(a for a, b in v), statistics.median(b for a, b in v))

    def basis_pair(panel, sid, sym, yr):
        for dct, key, sz in ((_basis, (panel, sid, sym, yr), 3),
                             (_bkey2, (panel, sid, sym), 5),
                             (_bkey1, (panel, sym), 50)):
            mp = med_pair(dct, key, sz)
            if mp is not None:
                return mp
        return None

    def fits(mp):
        return mp is not None and abs(mp[0] - 1) <= FIT and abs(mp[1] - 1) <= FIT

    def contains(b, idx, price):
        if not (0 <= idx < len(b)):
            return False
        z = b[idx]
        return z[3] * (1 - TOL) <= price <= z[2] * (1 + TOL)

    def window_shift(b, idx, price, lo, hi):
        for sh in range(lo, hi + 1):
            if sh and contains(b, idx + sh, price):
                return sh
        return None

    # pass 2: classify every outside fill. The UNIT is a leg (one fill price); a row's
    # class is its worst leg, because a trade with one clean leg and one impossible leg is
    # not "mostly fine". Both counts are published - the leg count is the honest one.
    SEVERITY = ["cache_self_inconsistent", "gap_through_stop", "vendor_flat_bar", "unexplained", "other_panel_material_fit",
                "near_miss_2_5pct", "near_miss_0.5_2pct", "local_window_only",
                "date_shift_localised"]
    stats = collections.Counter()
    by_strategy = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    outside_rows = []
    controls = collections.Counter()
    panel_ratios = []
    print_hits = collections.Counter()

    def record(cls, t, detail):
        stats[cls] += 1
        for c in detail.get("leg_classes") or [cls]:
            stats["leg:" + c] += 1
        by_strategy[t["strategy_id"]][cls] += 1
        row = {"strategy_id": t["strategy_id"], "symbol": t["symbol"],
               "entry_ts": t["entry_ts"][:10], "exit_ts": t["exit_ts"][:10],
               "entry_px": t.get("entry_px"), "exit_px": t.get("exit_px"),
               "net_pct": t.get("net_pct"), "cls": cls}
        row.update(detail)
        outside_rows.append(row)
        if len(examples[cls]) < args.samples:
            examples[cls].append(row)

    def near(px, other):
        return bool(other) and abs(px / other - 1) <= TOL

    def stop_leg_class(t, tag, px, bar):
        """Stop-exit fill convention, evaluated before the window tests.

        A stop level is by construction a recent price, so 'the price appears in a bar
        3-20 sessions away' is what a stop fill looks like even when the bar gapped
        through the stop. Returns 'gap' (fill is the stop level, but the bar opened
        beyond it -> tradable fill is the open), 'flat' (high == low, cannot adjudicate),
        or None (not a stop leg).
        """
        if tag != "exit" or "stop" not in str(t.get("exit_reason") or "").lower():
            return None
        o, hi, lo = bar[1], bar[2], bar[3]
        if hi <= lo:
            return "flat"
        side = str(t.get("side") or "").upper()
        if side == "LONG" and px > hi and o < px:
            return "gap"
        if side == "SHORT" and px < lo and o > px:
            return "gap"
        return None

    def leg_windows(sym, dt, px):
        """(near, mid) across BOTH panels for one leg.

        A fill no bar on the chosen panel explains may still be reproduced on the other
        price basis; searching only the chosen panel overstated 'unexplained'.
        """
        near2 = mid = False
        for pn in PANELS:
            bb = bars_p(sym, pn)
            if not bb:
                continue
            dd = dates_p(sym, pn)
            i = bisect.bisect_left(dd, dt)
            if i >= len(dd) or dd[i] != dt:
                continue
            if window_shift(bb, i, px, -NEAR_SHIFT, NEAR_SHIFT) is not None:
                near2 = True
            if (window_shift(bb, i, px, -WINDOW, -NEAR_SHIFT - 1) is not None or
                    window_shift(bb, i, px, NEAR_SHIFT + 1, WINDOW) is not None):
                mid = True
        return near2, mid

    for t, stamped in cands:
        ep, xp = float(t["entry_px"]), float(t["exit_px"])
        chosen = None
        for panel in PANELS:
            if not fits(basis_pair(panel, t["strategy_id"], t["symbol"], t["entry_ts"][:4])):
                continue
            for sp, b, pos in stamped:
                if sp == panel:
                    chosen = (panel, b, pos)
                    break
            if chosen:
                break
        if chosen is None:
            stats["excluded_no_basis"] += 1
            continue
        panel, b, (ie, ix) = chosen
        ce, cx = b[ie], b[ix]
        in_e = ce[3] * (1 - TOL) <= ep <= ce[2] * (1 + TOL)
        in_x = cx[3] * (1 - TOL) <= xp <= cx[2] * (1 + TOL)
        stats["measured"] += 1
        if in_e and in_x:
            stats["inside"] += 1
            continue

        legs = [(ce[0], ep, ce)] if not in_e else []
        if not in_x:
            legs.append((cx[0], xp, cx))
        stats["legs_outside"] += len(legs)

        # is the other panel materially different on these dates?
        other = "raw" if panel == "adj" else "adj"
        ob = bars_p(t["symbol"], other)
        other_in = {}
        material = False
        if ob:
            od = dates_p(t["symbol"], other)
            pos_o = stamp_pos(ob, od, t["entry_ts"][:10], t["exit_ts"][:10])
            if pos_o:
                oe, ox = ob[pos_o[0]], ob[pos_o[1]]
                other_in["entry"] = oe[3] * (1 - TOL) <= ep <= oe[2] * (1 + TOL)
                other_in["exit"] = ox[3] * (1 - TOL) <= xp <= ox[2] * (1 + TOL)
                ratios = []
                for bar in (ce, cx):
                    j = bisect.bisect_left(od, bar[0])
                    if j < len(od) and j < len(ob) and od[j] == bar[0] and ob[j][4]:
                        ratios.append(abs(ob[j][4] / bar[4] - 1))
                if ratios:
                    panel_ratios.extend(ratios)
                    material = max(ratios) >= PANEL_MIN_DIFF

        leg_classes = []
        for dt, px, bar in legs:
            tag = "entry" if bar is ce and not in_e else "exit"
            if bar_bad(bar):
                cls = "cache_self_inconsistent"
            elif other_in.get(tag) and material:
                cls = "other_panel_material_fit"
            elif stop_leg_class(t, tag, px, bar) == "flat":
                cls = "vendor_flat_bar"
            elif stop_leg_class(t, tag, px, bar) == "gap":
                cls = "gap_through_stop"
            else:
                near2, mid = leg_windows(t["symbol"], dt, px)
                g = abs(gap_pct(px, bar))
                if near2 and not mid:
                    cls = "date_shift_localised"
                elif near2 or mid:
                    cls = "local_window_only"
                elif g <= NEAR1:
                    cls = "near_miss_0.5_2pct"
                elif g <= NEAR2:
                    cls = "near_miss_2_5pct"
                else:
                    cls = "unexplained"
            leg_classes.append(cls)

            # controls, per outside leg, on the chosen panel only; a bar whose own close
            # is outside its own high/low cannot say anything about a print's plausibility
            if bar_bad(bar):
                continue
            idx = b.index(bar)
            prev = b[idx - 1] if idx - 1 >= 0 else None
            nxt = b[idx + 1] if idx + 1 < len(b) else None
            matched = []
            if prev and near(px, prev[4]):
                matched.append("prev_close")
            if nxt and near(px, nxt[1]):
                matched.append("next_open")
            if nxt and near(px, nxt[4]):
                matched.append("next_close")
            if prev and near(px, prev[1]):
                matched.append("prev_open")
            if near(px, bar[1]):
                matched.append("same_bar_open")
            if near(px, bar[4]):
                matched.append("same_bar_close")
            controls["legs"] += 1
            if not matched:
                controls["no_exact_print"] += 1
            for m in matched:
                print_hits[m] += 1
            near2c = window_shift(b, idx, px, -NEAR_SHIFT, NEAR_SHIFT) is not None
            midc = (window_shift(b, idx, px, -WINDOW, -NEAR_SHIFT - 1) is not None or
                    window_shift(b, idx, px, NEAR_SHIFT + 1, WINDOW) is not None)
            if near2c:
                controls["adjacent_fit"] += 1
                if midc:
                    controls["adjacent_also_3_20"] += 1
            if midc and not near2c:
                controls["window_only_fit"] += 1

        worst_cls = min(leg_classes, key=lambda c: SEVERITY.index(c))
        worst_gap = max(abs(gap_pct(px, bar)) for _, px, bar in legs)
        record(worst_cls, t, {"panel": panel, "gap_pct": round(100 * worst_gap, 3),
                              "leg_classes": leg_classes,
                              "bars": [[round(bar[3], 4), round(bar[2], 4)] for _, _, bar in legs]})

    cls_keys = ("cache_self_inconsistent", "gap_through_stop", "vendor_flat_bar",
                "other_panel_material_fit",
                "date_shift_localised", "local_window_only",
                "near_miss_0.5_2pct", "near_miss_2_5pct", "unexplained")
    leg_counts = {k: stats["leg:" + k] for k in cls_keys}
    total_outside = sum(stats[k] for k in cls_keys)

    # --- plausibility: how big is the miss, next to the symbol's own daily range? -----
    def _median_daily_range(sym, panel, date, span=60):
        bb = bars_p(sym, panel)
        if not bb:
            return None
        dts = [z[0] for z in bb]
        i = bisect.bisect_left(dts, date)
        rs = [(z[2] - z[3]) / ((z[2] + z[3]) / 2) * 100
              for z in bb[max(0, i - span):min(len(bb), i + span)] if z[2] > z[3] > 0]
        return statistics.median(rs) if rs else None

    plausibility = {}
    for cls in {r["cls"] for r in outside_rows}:
        sel = [r for r in outside_rows if r["cls"] == cls]
        gaps = [r["gap_pct"] for r in sel if r.get("gap_pct") is not None]
        rngs = [x for x in (_median_daily_range(r["symbol"], r.get("panel") or "adj", r["entry_ts"])
                            for r in sel) if x]
        if not gaps:
            plausibility[cls] = {"n": len(sel), "gap_pct": None}
            continue
        plausibility[cls] = {
            "n": len(sel),
            "gap_median_pct": round(statistics.median(gaps), 2),
            "gap_max_pct": round(max(gaps), 2),
            "gap_within_2pct": sum(1 for g in gaps if g <= 2.0),
            "symbol_daily_range_median_pct": round(statistics.median(rngs), 2) if rngs else None,
        }

    cls_keys = ("cache_self_inconsistent", "gap_through_stop", "vendor_flat_bar",
                "other_panel_material_fit",
                "date_shift_localised", "local_window_only",
                "near_miss_0.5_2pct", "near_miss_2_5pct", "unexplained")
    total_outside = sum(stats[k] for k in cls_keys)

    control_block = {
        "note": ("adjacent_fit counts offending legs that fit a bar within +/-2 sessions; "
                 "adjacent_also_3_20 counts those that ALSO fit a bar 3-20 sessions away. A "
                 "high ratio means the adjacent match is not discriminating and cannot be "
                 "read as a date shift."),
        "legs": controls["legs"],
        "adjacent_fit": controls["adjacent_fit"],
        "adjacent_also_3_20": controls["adjacent_also_3_20"],
        "adjacent_also_3_20_pct": round(100.0 * controls["adjacent_also_3_20"] /
                                        max(1, controls["adjacent_fit"]), 1),
        "window_only_fit": controls["window_only_fit"],
        "no_exact_print": controls["no_exact_print"],
        "no_exact_print_pct": round(100.0 * controls["no_exact_print"] /
                                    max(1, controls["legs"]), 1),
        "exact_print_hits": dict(print_hits),
        "panel_same_day_diff_median_pct": (round(100 * statistics.median(panel_ratios), 2)
                                           if panel_ratios else None),
        "panel_same_day_diff_n": len(panel_ratios),
        "first_attempt_withdrawn": ("556 fills were first classified adjacent_bar_fit "
                                    "(date off by a bar). Withdrawn: 94.1% of those legs "
                                    "also fit a bar 3-20 sessions away, so the class "
                                    "measured range overlap, not a date error."),
    }

    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "tool": "tools/classify_fill_residual.py",
        "inputs": inputs,
        "panels": {"adj": DATA, "raw": DATA_RAW, "adj_available": os.path.isdir(DATA),
                   "raw_available": os.path.isdir(DATA_RAW)},
        "tolerance_pct": TOL * 100,
        "measured": stats["measured"],
        "inside": stats["inside"],
        "inside_pct": round(100.0 * stats["inside"] / max(1, stats["measured"]), 2),
        "outside_total": total_outside,
        "legs_outside": stats["legs_outside"],
        "classes": {k: stats[k] for k in cls_keys},
        "classes_leg": leg_counts,
        "class_pct_of_outside": {k: round(100.0 * stats[k] / max(1, total_outside), 2)
                                 for k in cls_keys},
        "class_pct_of_legs": {k: round(100.0 * leg_counts[k] / max(1, stats["legs_outside"]), 2)
                              for k in cls_keys},
        "excluded_no_basis": stats["excluded_no_basis"],
        "controls": control_block,
        "plausibility": plausibility,
        "by_strategy": {sid: dict(c) for sid, c in sorted(
            by_strategy.items(), key=lambda kv: -sum(kv[1].values()))[:40]},
        "examples": {k: v for k, v in examples.items()},
        "unexplained_rows": examples.get("unexplained", []),
        "outside_rows": outside_rows,
        "method": ("a fill is judged on the panel that reproduces its engine's own prices "
                   "(per-cell basis medians, 2% fit); outside means the stamped fill price "
                   "is outside that day's low..high by more than 0.5%. Each outside fill is "
                   "then tested in order: cache bar self-consistency, the other panel on the "
                   "same day (only where the panels differ >=2% that date), the stop-fill "
                   "convention (a STOP exit stamped at the stop level on a bar that opened "
                   "through it = gap_through_stop; a stop exit on a high==low print = "
                   "vendor_flat_bar), bars within "
                   "+/-2 and +/-20 sessions, exact adjacent prints, then the near-miss bands. "
                   "The controls section publishes the discrimination rate of each test."),
    }

    print("ledger rows        : {:,}".format(inputs["ledger_rows"]))
    print("fills measured     : {:,}".format(stats["measured"]))
    print("inside (0.5pct tol): {:,}  ({:.2f}%)".format(
        stats["inside"], 100.0 * stats["inside"] / max(1, stats["measured"])))
    print("outside (total)    : {:,}".format(total_outside))
    for k in cls_keys:
        print("  {:<26}: {:>6,}  ({:.2f}% of outside)".format(
            k, stats[k], 100.0 * stats[k] / max(1, total_outside)))
    print("excluded (no basis): {:,}".format(stats["excluded_no_basis"]))
    print("\nplausibility (miss size vs the symbol's own daily range):")
    for k, v in sorted(plausibility.items(), key=lambda kv: -(kv[1].get("n") or 0)):
        if v.get("gap_median_pct") is None:
            continue
        print("  {:<26} n={:>5,}  gap med {:>5.2f}%  max {:>6.2f}%  within2% {:>5,}  day-range {:>4.2f}%".format(
            k, v.get("n") or 0, v.get("gap_median_pct") or 0, v.get("gap_max_pct") or 0,
            v.get("gap_within_2pct") or 0, v.get("symbol_daily_range_median_pct") or 0))
    print("\ncontrols: legs={:,}  adjacent_fit={:,}  also 3-20={:,} ({:.1f}%)  "
          "no_exact_print={:.1f}%  panel_diff_median={}%".format(
              control_block["legs"], control_block["adjacent_fit"],
              control_block["adjacent_also_3_20"], control_block["adjacent_also_3_20_pct"],
              control_block["no_exact_print_pct"],
              control_block["panel_same_day_diff_median_pct"]))
    print("\ntop strategies by outside fills:")
    for sid, c in sorted(by_strategy.items(), key=lambda kv: -sum(kv[1].values()))[:10]:
        print("  {:<32} {:>5,}  {}".format(
            sid, sum(c.values()), ", ".join("{}={}".format(k, v) for k, v in c.most_common())))

    if not args.no_write:
        out = os.path.join(DOCS, "fill_residual_classification.json")
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, indent=1, sort_keys=False)
            fh.write("\n")
        print("\nwrote", out, os.path.getsize(out), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
