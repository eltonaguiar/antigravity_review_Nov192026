#!/usr/bin/env python3
"""Verify the fill-containment basis fix BOTH ways (tools/ledger_reconcile.py, 2026-12-07).

The published containment numbers moved because the TEST changed, not because the data did.
This harness pins that claim to checks that can fail:

  A. A raw-basis engine (bond/ETF rows) is UNMEASURABLE on the adjusted panel and measurable
     on the raw one -> panel selection is doing real work, in the right direction.
  B. An adjusted-basis engine (IEF/LQD/SHY rows) fits the adjusted panel and NOT the raw one
     -> the fix does not simply "prefer raw", it picks per cell.
  C. The PRE-FIX ratio formula (entry_px / EXIT-bar close) reproduces the old exclusion count
     on the current ledger -> the population grew because of the formula fix.
  D. A crypto cell that the old formula excluded (ratio carries the trade's return) fits the
     new both-leg test -> the excluded class was contaminated, not mismatched.
  E. The published artifact's numbers are internally consistent (n, inside_pct, by_panel).

    python tools/verify_fill_containment_basis.py [--json docs/ledger_reconciliation.json]
Exit 0 = all checks pass.
"""
from __future__ import annotations

import argparse, bisect, collections, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ledger_reconcile as L

OLD_EXCLUDED = 42161          # price_basis_mismatch in the pre-fix artifact (36,424 measured)
OLD_MEASURED = 36424
# The ledger and the local panel both move daily, so an exclusion COUNT recomputed on today's
# population can never equal a count measured on an older vintage: check C used to assert
# equality anyway, and so reported a formula regression every time the ledger grew. Record the
# basis the published claim was made on ("42,161 of 78,585 fills", fill_containment.
# withdrawn_claims[1]) and compare like-for-like.
OLD_BASIS = {"stamped_fills": 78585, "excluded": 42161}
RATIO_FLOOR = 0.50            # the pre-fix formula excluded a MAJORITY of fills
RATIO_BAND = 0.10             # ... and must sit within 10 pp of the recorded share, BOTH ways:
                              # a floor alone would pass a formula that over-flagged everything
FIT = 0.02
TOL = 0.005


def c_basis_check(stamped, excluded, recorded=None):
    """Judge the pre-fix exclusion claim against the ledger this run actually measured.

    Returns (status, basis) with status in PASS / FAIL / UNMEASURABLE. UNMEASURABLE is a
    distinct outcome: zero stamped fills means no panel or no priced ledger, which is not
    evidence about the formula at all.
    """
    rec = recorded or OLD_BASIS
    if not stamped:
        return "UNMEASURABLE", "no fill could be stamped on an adjusted bar (panel or ledger absent)"
    if stamped == rec["stamped_fills"]:
        ok = excluded == rec["excluded"]
        return ("PASS" if ok else "FAIL",
                "exact form: ledger vintage matches the recorded basis (%d fills) - recomputed=%d recorded=%d"
                % (stamped, excluded, rec["excluded"]))
    hist = rec["excluded"] / rec["stamped_fills"]
    share = excluded / stamped
    ok = RATIO_FLOOR <= share <= hist + RATIO_BAND
    return ("PASS" if ok else "FAIL",
            "ratio form: ledger vintage differs (%d stamped fills vs %d recorded) - "
            "recomputed share=%.4f recorded share=%.4f (must be in [%.2f, %.4f])"
            % (stamped, rec["stamped_fills"], share, hist, RATIO_FLOOR, hist + RATIO_BAND))


def load_trades():
    canon = os.path.join(L.DOCS, "all_trades_canonical.json")
    path = canon if os.path.exists(canon) else os.path.join(L.DOCS, "all_trades.json")
    data = json.load(open(path, encoding="utf-8"))
    trades = data["trades"] if isinstance(data, dict) else data
    return [t for t in trades if t.get("entry_ts") and t.get("exit_ts")]


def bars(panel, sym, cache):
    key = (panel, sym)
    if key not in cache:
        b = L.ohlc(sym, panel=panel)
        cache[key] = (b, [z[0] for z in b]) if b else (None, None)
    return cache[key]


def stamp_pos(b, dates, ed, xd):
    if not b or not dates or ed < dates[0] or xd > dates[-1]:
        return None
    ie, ix = bisect.bisect_left(dates, ed), bisect.bisect_left(dates, xd)
    if ie >= len(b) or ix >= len(b) or dates[ie] != ed or dates[ix] != xd:
        return None
    return ie, ix


def cell_samples(trades, panel, cache, old_style=False):
    """(sid,sym,year)/(sid,sym)/sym -> ratio samples. old_style reproduces the PRE-FIX
    formula (entry_px / EXIT close) and its single-plane fallback chain."""
    by4, by2, by1 = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    exact = 0
    for t in trades:
        ep, xp, sym = t.get("entry_px"), t.get("exit_px"), t.get("symbol")
        if not ep or not xp or not sym:
            continue
        b, dates = bars(panel, sym, cache)
        pos = stamp_pos(b, dates, t["entry_ts"][:10], t["exit_ts"][:10])
        if not pos:
            continue
        exact += 1
        ie, ix = pos
        ce, cx = b[ie], b[ix]
        if not ce[4] or not cx[4]:
            continue
        if old_style:
            r = float(ep) / cx[4]
            by4[(t["strategy_id"], sym, t["entry_ts"][:4])].append(r)
            by2[(t["strategy_id"], sym)].append(r)
            by1[sym].append(r)
        else:
            pair = (float(ep) / ce[4], float(xp) / cx[4])
            by4[(t["strategy_id"], sym, t["entry_ts"][:4])].append(pair)
            by2[(t["strategy_id"], sym)].append(pair)
            by1[sym].append(pair)
    return by4, by2, by1, exact


def med(dct, key, n):
    v = dct.get(key)
    if not v or len(v) < n:
        return None
    return statistics.median(v)


def old_ratio(by4, by2, by1, sid, sym, yr):
    return med(by4, (sid, sym, yr), 3) or med(by2, (sid, sym), 5) or med(by1, sym, 50)


def new_pair(by4, by2, by1, sid, sym, yr):
    for dct, key, n in ((by4, (sid, sym, yr), 3), (by2, (sid, sym), 5), (by1, sym, 50)):
        v = dct.get(key)
        if v and len(v) >= n:
            return (statistics.median(a for a, b in v), statistics.median(b for a, b in v))
    return None


def fits(mp):
    return mp is not None and abs(mp[0] - 1) <= FIT and abs(mp[1] - 1) <= FIT


def inside(bar, px):
    return bar[3] * (1 - TOL) <= px <= bar[2] * (1 + TOL)


def checkpoint(name, ok, detail):
    print("  [%s] %s%s" % ("PASS" if ok else "FAIL", name, (" -- " + detail) if detail else ""))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(L.DOCS, "ledger_reconciliation.json"))
    args = ap.parse_args(argv)
    trades = load_trades()
    cache = {}
    print("verifying fill-containment basis fix on %d dated trades" % len(trades))
    ok = True

    # ---- C. pre-fix formula must reproduce the withdrawn exclusion BASIS on THIS ledger ----
    # Guard first: with no adjusted panel every fill goes unstamped and the old count reads 0,
    # which used to be reported as a formula FAIL. Unmeasured is not refuted.
    adj_files = [f for f in os.listdir(L.DATA) if f.endswith(".csv")] if os.path.isdir(L.DATA) else []
    if not adj_files:
        print("  [UNMEASURABLE] adjusted price panel empty or absent at %s" % L.DATA)
        print("  set LEDGER_PANEL_DIR to the panel directory, or run from a checkout under your home")
        return 3
    a4, a2, a1, exact_adj = cell_samples(trades, "adj", cache, old_style=True)
    old_mismatch = 0
    stamped_adj = 0
    for t in trades:
        if not t.get("entry_px") or not t.get("exit_px") or not t.get("symbol"):
            continue
        b, dates = bars("adj", t["symbol"], cache)
        pos = stamp_pos(b, dates, t["entry_ts"][:10], t["exit_ts"][:10])
        if not pos:
            continue
        stamped_adj += 1
        r = old_ratio(a4, a2, a1, t["strategy_id"], t["symbol"], t["entry_ts"][:4])
        if r is None or abs(r - 1) > 0.005:
            old_mismatch += 1
    status, basis = c_basis_check(stamped_adj, old_mismatch)
    if status == "UNMEASURABLE":
        print("  [UNMEASURABLE] %s" % basis)
        return 3
    ok &= checkpoint("pre-fix ratio formula reproduces the withdrawn exclusion basis", status == "PASS", basis)

    # ---- A. a raw-basis cell: adj bars put the fill outside, raw bars contain it ----
    n4, n2, n1, _ = cell_samples(trades, "raw", cache, old_style=False)
    j4, j2, j1, _ = cell_samples(trades, "adj", cache, old_style=False)
    raw_cell = adj_cell = None
    for t in trades:
        if not t.get("entry_px") or not t.get("exit_px"):
            continue
        sid, sym, yr = t["strategy_id"], t["symbol"], t["entry_ts"][:4]
        if fits(new_pair(n4, n2, n1, sid, sym, yr)) and not fits(new_pair(j4, j2, j1, sid, sym, yr)):
            b, dates = bars("raw", sym, cache)
            pos = stamp_pos(b, dates, t["entry_ts"][:10], t["exit_ts"][:10])
            if not pos:
                continue
            ba, da = bars("adj", sym, cache)
            pa = stamp_pos(ba, da, t["entry_ts"][:10], t["exit_ts"][:10])
            if not pa:
                continue
            if inside(ba[pa[0]], float(t["entry_px"])) and inside(ba[pa[1]], float(t["exit_px"])):
                continue  # adjusted also contains it; not a discriminating case
            if inside(b[pos[0]], float(t["entry_px"])) and inside(b[pos[1]], float(t["exit_px"])):
                raw_cell = (t, ba[pa[0]], ba[pa[1]], b[pos[0]], b[pos[1]])
                break
    ok &= checkpoint("raw-basis fill: adjusted panel says OUTSIDE, raw panel says INSIDE",
                     raw_cell is not None,
                     ("%s/%s %s->%s entry %.2f exit %.2f" % (raw_cell[0]["strategy_id"], raw_cell[0]["symbol"],
                      raw_cell[0]["entry_ts"][:10], raw_cell[0]["exit_ts"][:10],
                      float(raw_cell[0]["entry_px"]), float(raw_cell[0]["exit_px"]))) if raw_cell else "no case found")

    # ---- B. an adjusted-basis cell must NOT be judged on the raw panel ----
    adj_only = None
    for sid_sym in sorted({(t["strategy_id"], t["symbol"]) for t in trades if t.get("symbol")})[:4000]:
        sid, sym = sid_sym
        if fits(new_pair(j2, j2, j1, sid, sym, "0000")) and not fits(new_pair(n2, n2, n1, sid, sym, "0000")):
            adj_only = (sid, sym, new_pair(j2, j2, j1, sid, sym, "0000"), new_pair(n2, n2, n1, sid, sym, "0000"))
            break
    ok &= checkpoint("adjusted-basis cell exists (adj fits, raw would mis-judge)",
                     adj_only is not None,
                     ("%s/%s adj=%s raw=%s" % (adj_only[0], adj_only[1],
                                               tuple(round(x, 4) for x in adj_only[2]),
                                               tuple(round(x, 4) for x in adj_only[3]))) if adj_only else "none")

    # ---- D. a crypto cell the old formula excluded now fits the both-leg test ----
    crypto = None
    for sid in ("HERMES-CRYPTO-VOLTREND20", "HERMES-CRYPTO-MTF20-50", "HERMES-CRYPTO-MTF20-100"):
        sym = "BTC-USD"
        old = old_ratio(a4, a2, a1, sid, sym, "2020")
        new = new_pair(j4, j2, j1, sid, sym, "2020")
        if old is not None and new is not None and abs(old - 1) > 0.005 and fits(new):
            crypto = (sid, old, new)
            break
    ok &= checkpoint("crypto cell excluded by the old return-contaminated ratio now fits",
                     crypto is not None,
                     ("%s old_ratio=%.4f new=(%.4f, %.4f)" % (crypto[0], crypto[1], crypto[2][0], crypto[2][1]))
                     if crypto else "no case found")

    # ---- E. artifact internal consistency ----
    if os.path.exists(args.json):
        fc = json.load(open(args.json, encoding="utf-8"))["price_reconciliation"]["fill_containment"]
        bp = fc.get("by_panel") or {}
        pan_sum = sum((v.get("n") or 0) for v in bp.values())
        calc = round(100.0 * fc["both_inside"] / fc["n"], 2) if fc["n"] else None
        ok &= checkpoint("artifact: by_panel n sums to total n", pan_sum == fc["n"],
                         "sum=%d total=%d" % (pan_sum, fc["n"]))
        ok &= checkpoint("artifact: inside_pct recomputes", calc == fc["inside_pct"],
                         "calc=%s stored=%s" % (calc, fc["inside_pct"]))
        ok &= checkpoint("artifact: population at least the old one, exclusions fell",
                         fc["n"] > OLD_MEASURED and fc["excluded"]["price_basis_mismatch"] < OLD_EXCLUDED,
                         "n=%d (old %d) mismatch=%d (old %d)"
                         % (fc["n"], OLD_MEASURED, fc["excluded"]["price_basis_mismatch"], OLD_EXCLUDED))
    else:
        print("  [SKIP] artifact not found at %s" % args.json)

    print("\n%s" % ("ALL CHECKS PASS" if ok else "CHECKS FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
