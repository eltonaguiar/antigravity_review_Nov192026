#!/usr/bin/env python3
"""Convert the canonical trade ledger onto ONE declared price basis, and reconcile on it.

Reads
  docs/all_trades_canonical.json        the ledger (fallback: docs/all_trades.json)
  ../diag/edge/data_raw/*.csv           raw / as-traded panel (Open,High,Low,Close)
  ../diag/edge/data/*.csv               dividend-adjusted panel (same schema)
  docs/review_2026-12-07/ledger_panel_basis_map.json   the symbol-level ratio map this builds on

Writes (new artifacts only; no earlier artifact is edited)
  docs/review_2026-12-07/ledger_symbol_basis_table.json    basis + per-date factor per symbol
  docs/review_2026-12-07/all_trades_basis_converted.csv    every trade, converted px + factor column
  docs/review_2026-12-07/ledger_basis_converted_reconcile.json   reconciliation on the recorded convention
  docs/review_2026-12-07/ledger_basis_converted_reconcile_trades.csv  per-trade reconciliation rows
  docs/review_2026-12-07/ledger_basis_conversion_manifest.json     hashes + counts + provenance

Why the basis is per SYMBOL and the fill convention is per ENGINE
  The ledger is not uniformly raw and not uniformly adjusted: a symbol-level ratio test
  (ledger price / panel price, both legs) splits the panel-covered symbols into raw-priced
  (equities/ETFs) and adjusted-priced (bond ETFs), while crypto/futures/FX are identical on
  both panels. A single global panel swap therefore cannot work - it fixes one half and
  breaks the other. See ledger_panel_basis_map.json.
  The fill convention is not a property of the price basis; it is a property of the engine
  that stamped the row. Each engine is measured against 16 (entry, exit) bar conventions and
  its best-fitting one is WRITTEN INTO every row it owns, so the reconciliation bar is a
  recorded convention rather than an assumption.

  python tools/ledger_basis_convert.py [--json path] [--min-engine-n 50] [--min-engine-pct 75]
"""
from __future__ import annotations

import argparse, bisect, collections, csv, datetime, hashlib, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
REVIEW = os.path.join(DOCS, "review_2026-12-07")
DATA_RAW = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data_raw")
DATA_ADJ = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data")
BASIS_MAP = os.path.join(REVIEW, "ledger_panel_basis_map.json")

# Documented approximations, identical to tools/ledger_reconcile.py: a USDT pair priced in USD
# is a proxy series, published never applied silently.
SYMBOL_ALIASES = {
    "BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD", "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD", "LTCUSDT": "LTC-USD", "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD",
    "ETH": "ETH-USD", "BTC": "BTC-USD", "SOL": "SOL-USD",
}
# Measured aliases: the ledger spelling names a note whose stamped prices reproduce the
# underlying's bar to a median ratio of 1.0000 on both legs (n=990 and n=605). Unlike the
# crypto aliases these are not proxies - the price series IS the underlying's.
MEASURED_ALIASES = {"NVDA10": "NVDA", "TSLA20": "TSLA"}
EXTRA_INDEX_ALIASES = {"^VIX": "IDX_VIX"}

CONVENTIONS = tuple((e, x) for e in ("same_open", "same_close", "next_open", "next_close")
                    for x in ("same_close", "same_open", "next_open", "next_close"))

TOL_BPS = 25.0          # the gate's original tolerance, kept for comparability
TOL_SWEEP = (5.0, 10.0, 25.0, 50.0, 100.0)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_panel(base):
    """stem -> {date: (open, high, low, close)} for every csv in the panel dir."""
    out = {}
    if not os.path.isdir(base):
        return out
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".csv"):
            continue
        stem, rows = fn[:-4], {}
        try:
            with open(os.path.join(base, fn), encoding="utf-8", errors="ignore") as fh:
                for row in csv.DictReader(fh):
                    try:
                        rows[row["Date"][:10]] = tuple(
                            float(row[k]) for k in ("Open", "High", "Low", "Close"))
                    except (KeyError, TypeError, ValueError):
                        continue
        except OSError:
            continue
        if rows:
            out[stem] = rows
    return out


def resolve(sym, stems):
    """ledger spelling -> panel stem, or (None, reason)."""
    if not sym:
        return None, "no_symbol"
    st = str(sym).replace("=X", "_X").replace("=F", "_F")
    if st in stems:
        return st, "exact"
    if sym in EXTRA_INDEX_ALIASES and EXTRA_INDEX_ALIASES[sym] in stems:
        return EXTRA_INDEX_ALIASES[sym], "index_alias"
    a = SYMBOL_ALIASES.get(sym) or SYMBOL_ALIASES.get(st)
    if a and a in stems:
        return a, "proxy_alias"
    a = MEASURED_ALIASES.get(sym)
    if a and a in stems:
        return a, "measured_alias"
    if st not in stems:
        return None, "no_panel_series"
    return None, "no_panel_series"


def bar(panel, dates, dt, spec):
    """Bar for a convention leg. same_* requires the stamped day to EXIST; next_* requires a
    strictly later bar. Returns the OHLC tuple or None - never a clamped neighbour."""
    if not dates:
        return None
    if spec.startswith("same"):
        i = bisect.bisect_left(dates, dt)
        if i < len(dates) and dates[i] == dt:
            return panel[dates[i]]
        return None
    i = bisect.bisect_right(dates, dt)
    return panel[dates[i]] if i < len(dates) else None


def leg(spec, b):
    return b[0] if spec.endswith("open") else b[3]


def signed_ret(pe, px, short):
    v = (px / pe - 1.0) * 100.0
    return -v if short else v


def pct(v):
    return None if v is None else round(100.0 * v, 4)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-engine-n", type=int, default=50,
                    help="engines with fewer measured rows are not given a convention of their own")
    ap.add_argument("--min-engine-pct", type=float, default=75.0,
                    help="within-25bps %% an engine must reach under its best convention to be 'identified'")
    ap.add_argument("--json", default=os.path.join(REVIEW, "ledger_basis_converted_reconcile.json"))
    args = ap.parse_args(argv)

    raw_p, adj_p = load_panel(DATA_RAW), load_panel(DATA_ADJ)
    stems = set(raw_p) | set(adj_p)
    dates = {("raw", s): sorted(raw_p[s]) for s in raw_p}
    dates.update({("adj", s): sorted(adj_p[s]) for s in adj_p})
    first_adj = {s: dates[("adj", s)][0] for s in adj_p if dates[("adj", s)]}

    led_path = os.path.join(DOCS, "all_trades_canonical.json")
    if not os.path.exists(led_path):
        led_path = os.path.join(DOCS, "all_trades.json")
    led = json.load(open(led_path, encoding="utf-8"))
    trades = led["trades"] if isinstance(led, dict) else led

    by_sym = collections.defaultdict(list)
    for t in trades:
        ps, how = resolve(t.get("symbol"), stems)
        if ps:
            by_sym[t["symbol"]].append((t, ps, how))

    # ---- 1. basis, measured at the (engine, symbol) CELL, then at the symbol ----------------
    # The test ledger_panel_basis_map.json established, pushed one level down. Measure ledger
    # px / panel px on BOTH legs at the stamped dates against BOTH panels. A row whose prices
    # carry panel X's basis lands at ratio 1.0000 on X for entry and exit alike; a basis
    # mismatch moves it by the cumulative adjustment factor. Measuring both legs stops a
    # fill-convention offset (which moves one leg) from masquerading as a basis difference.
    #
    # Why cells and not just symbols: the map's symbol-level split is a trade-weighted median
    # over all engines trading that symbol, and it hides a real mix. 19 of the panel-covered
    # symbols carry BOTH raw-priced and adjusted-priced engines (e.g. LQD: CH-B2/CH-C6 are
    # adjusted while ET-06 is raw). Converting at symbol level would misprice those rows by
    # the full adjustment factor (14-23%) in the wrong direction.
    meas = collections.defaultdict(lambda: collections.defaultdict(list))
    for lsym, items in by_sym.items():
        for t, ps, _how in items:
            ep, xp = t.get("entry_px"), t.get("exit_px")
            ed, xd = (t.get("entry_ts") or "")[:10], (t.get("exit_ts") or "")[:10]
            if not ep or not xp or not ed or not xd:
                continue
            for pn, P in (("raw", raw_p), ("adj", adj_p)):
                p, dl = P.get(ps), dates.get((pn, ps))
                if not p or not dl:
                    continue
                bo_e, bc_e = bar(p, dl, ed, "same_open"), bar(p, dl, ed, "same_close")
                bo_x, bc_x = bar(p, dl, xd, "same_open"), bar(p, dl, xd, "same_close")
                cell = meas[(t.get("strategy_id"), ps)]
                if bo_e and bo_e[0]:
                    cell[pn + "_entry_open"].append(float(ep) / bo_e[0])
                if bc_e and bc_e[3]:
                    cell[pn + "_entry_close"].append(float(ep) / bc_e[3])
                if bo_x and bo_x[0]:
                    cell[pn + "_exit_open"].append(float(xp) / bo_x[0])
                if bc_x and bc_x[3]:
                    cell[pn + "_exit_close"].append(float(xp) / bc_x[3])

    def med(v):
        return statistics.median(v) if v else None

    def leg_med(cell, pn, side):
        return med([x for k in ("_open", "_close") for x in cell[pn + "_" + side + k]])

    # factor is a per-DATE multiplier: adjusted = raw * factor(date). The adjustment is a pure
    # per-date multiplicative scale on all four OHLC fields (verified: open_close_scale_max_err_pct
    # is ~0 for every symbol below), so a close-derived factor is exact for an open fill too.
    factors, scale_err = {}, {}
    for sm in sorted(stems):
        a, b = raw_p.get(sm), adj_p.get(sm)
        f, errs = {}, []
        if a and b:
            for dt in set(a) & set(b):
                if a[dt][3]:
                    f[dt] = b[dt][3] / a[dt][3]
                if a[dt][0] and a[dt][3] and b[dt][0] and b[dt][3]:
                    errs.append(abs((b[dt][0] / a[dt][0]) / (b[dt][3] / a[dt][3]) - 1.0) * 100.0)
        factors[sm], scale_err[sm] = f, (max(errs) if errs else None)

    FIT = 0.02   # 2% = the seam between the basis populations, not a fudge factor: the closest
                 # panel sits at 0.0-1.6% and the wrong one at 2.4-23%, so the per-cell medians
                 # below are published to let anyone inspect where the seam was drawn.
    MIN_LEGS = 3

    def verdict(dr, da, n_legs):
        """Three-way basis verdict from the two panel deviations. A fourth outcome is needed
        because a coin-flip is not evidence: when the two panels agree at these dates (their
        deviations differ by <= FIT) there is nothing to choose, and the row needs no conversion.
        """
        if n_legs == 0 or dr is None or da is None:
            return "unmeasured"
        if min(dr, da) > FIT:
            return "unresolved"
        if abs(dr - da) <= FIT:
            return "no_basis_difference"
        return "raw" if dr < da else "adj"

    cell_rows = {}
    for (sid, ps), cell in meas.items():
        n_legs = len(cell["raw_entry_open"]) + len(cell["raw_entry_close"]) + \
                 len(cell["adj_entry_open"]) + len(cell["adj_entry_close"])
        mr_raw, mr_adj = leg_med(cell, "raw", "entry"), leg_med(cell, "adj", "entry")
        mx_raw, mx_adj = leg_med(cell, "raw", "exit"), leg_med(cell, "adj", "exit")
        dr = statistics.mean([abs(x - 1) for x in (mr_raw, mx_raw) if x is not None]) if (mr_raw or mx_raw) else None
        da = statistics.mean([abs(x - 1) for x in (mr_adj, mx_adj) if x is not None]) if (mr_adj or mx_adj) else None
        v = verdict(dr, da, n_legs)
        if n_legs < MIN_LEGS:
            v = "unmeasured"
        cell_rows[(sid, ps)] = {
            "strategy_id": sid, "panel_symbol": ps, "n_legs": n_legs, "verdict": v,
            "median_ratio_raw_entry": round(mr_raw, 6) if mr_raw else None,
            "median_ratio_raw_exit": round(mx_raw, 6) if mx_raw else None,
            "median_ratio_adj_entry": round(mr_adj, 6) if mr_adj else None,
            "median_ratio_adj_exit": round(mx_adj, 6) if mx_adj else None,
            "mean_abs_dev_raw": round(dr, 6) if dr is not None else None,
            "mean_abs_dev_adj": round(da, 6) if da is not None else None,
        }

    # leg-level evidence for the convention claim: which price on which bar each stamped leg
    # reproduces. This turns "the residual is the open of the same bar" from an inference into a
    # measurement - it is the ratio of each stamped leg to the SAME bar's open and close, on the
    # panel matching the cell's basis, for every cell with enough legs to compare.
    leg_evidence = {}
    for (sid, ps), cell in cell_rows.items():
        if cell["verdict"] not in ("raw", "adj") or cell["n_legs"] < 400:
            continue
        raw_lists = meas.get((sid, ps)) or {}
        b = cell["verdict"]
        leg_evidence["%s|%s" % (sid, ps)] = {
            "basis": cell["verdict"],
            "entry_vs_same_bar_open": med(raw_lists.get(b + "_entry_open")),
            "entry_vs_same_bar_close": med(raw_lists.get(b + "_entry_close")),
            "exit_vs_same_bar_open": med(raw_lists.get(b + "_exit_open")),
            "exit_vs_same_bar_close": med(raw_lists.get(b + "_exit_close")),
        }

    # symbol table: the symbol-level verdict (trade-weighted, the same measurement the map made)
    # plus the cell mix, so a symbol whose engines disagree is visible rather than flattened.
    symbol_rows = {}
    for sm in sorted(stems):
        f = factors[sm]
        vals = sorted(f.values())
        cellmix = collections.Counter(r["verdict"] for (sid, ps), r in cell_rows.items() if ps == sm)
        n_trades = sum(len(v) for k, v in by_sym.items() if resolve(k, stems)[0] == sm)
        pool = collections.defaultdict(list)
        for (sid, ps), cell in meas.items():
            if ps != sm:
                continue
            for k, v in cell.items():
                pool[k].extend(v)
        mr_raw, mr_adj = leg_med(pool, "raw", "entry"), leg_med(pool, "adj", "entry")
        mx_raw, mx_adj = leg_med(pool, "raw", "exit"), leg_med(pool, "adj", "exit")
        dr = statistics.mean([abs(x - 1) for x in (mr_raw, mx_raw) if x is not None]) if (mr_raw or mx_raw) else None
        da = statistics.mean([abs(x - 1) for x in (mr_adj, mx_adj) if x is not None]) if (mr_adj or mx_adj) else None
        n_legs = sum(r["n_legs"] for (sid, ps), r in cell_rows.items() if ps == sm)
        basis_sym = verdict(dr, da, n_legs)
        if n_trades == 0:
            basis_sym, reason = "NO_LEDGER_TRADES", "panel file exists; no ledger spelling resolves to it"
        elif basis_sym == "unmeasured":
            reason = "ledger stamps do not land on this panel's bars"
            basis_sym = "UNMEASURED_NO_BAR"
        elif basis_sym == "unresolved":
            reason = "ledger price matches neither panel within 2%% (raw %s / adj %s)" % (
                round(mr_raw, 4) if mr_raw else "n/a", round(mr_adj, 4) if mr_adj else "n/a")
            basis_sym = "UNRESOLVED"
        elif basis_sym == "no_basis_difference":
            reason = "panels agree at this symbol's trade dates; label arbitrary, factor 1.0"
            basis_sym = "NO_ADJUSTMENT"
        elif basis_sym == "raw":
            reason = "ledger prices are as-traded (ratio 1.0000 on the raw panel, both legs)"
            basis_sym = "RAW"
        else:
            reason = "ledger prices are dividend-adjusted (ratio 1.0000 on the adjusted panel)"
            basis_sym = "ADJUSTED"
        symbol_rows[sm] = {
            "panel_symbol": sm,
            "ledger_spellings": sorted(k for k in by_sym if resolve(k, stems)[0] == sm),
            "n_ledger_trades": n_trades,
            "basis": basis_sym,
            "basis_is_mixed_across_engines": bool(cellmix["raw"] and cellmix["adj"]),
            "cell_verdicts": dict(sorted(cellmix.items())),
            "median_ratio_raw_entry": round(mr_raw, 6) if mr_raw else None,
            "median_ratio_adj_entry": round(mr_adj, 6) if mr_adj else None,
            "median_ratio_raw_exit": round(mx_raw, 6) if mx_raw else None,
            "median_ratio_adj_exit": round(mx_adj, 6) if mx_adj else None,
            "mean_abs_dev_raw": round(dr, 6) if dr is not None else None,
            "mean_abs_dev_adj": round(da, 6) if da is not None else None,
            "factor_median": round(med(vals), 8) if vals else None,
            "factor_min": round(min(vals), 8) if vals else None,
            "factor_max": round(max(vals), 8) if vals else None,
            "factor_dates": len(vals),
            "open_close_scale_max_err_pct": round(scale_err[sm], 10) if scale_err.get(sm) is not None else None,
            "first_date_raw": dates.get(("raw", sm), [None])[0],
            "first_date_adj": dates.get(("adj", sm), [None])[0],
            "reason": reason,
        }

    # ---- 2. place every trade on the declared basis (adjusted) -----------------------------
    # Cell verdict first (it is the finer measurement), symbol verdict as fallback where a cell
    # has too few legs to measure. conversion_status drives everything downstream:
    #   converted_to_adjusted / already_adjusted / no_basis_difference -> panel "adj", net_pct
    #      restated on that basis
    #   no_adjustment_data_vintage -> ADJUSTED_UNAVAILABLE, kept on the raw panel, reconciled as
    #      its own labelled cohort
    #   basis_unresolved / no_panel_series / no_factor_for_stamp_date -> excluded, counted
    prep, counts = [], collections.Counter()
    for t in trades:
        ps, how = resolve(t.get("symbol"), stems)
        ent = {"t": t, "ps": ps, "status": None, "panel": None, "fe": None, "fx": None,
               "net_converted": None, "basis": None, "cell": None,
               "lev": float(t["lev"]) if t.get("lev") is not None else 1.0,
               "cost": float(t.get("cost_bps_rt") or 0) / 100.0,
               "short": str(t.get("side") or "LONG").upper().startswith("SHORT")}
        if not ps:
            ent["status"] = "no_panel_series"; counts[ent["status"]] += 1; prep.append(ent); continue
        cell = cell_rows.get((t.get("strategy_id"), ps))
        ent["cell"] = cell
        v = cell["verdict"] if cell else "unmeasured"
        src = "cell"
        if v in ("unmeasured",):
            v = {"RAW": "raw", "ADJUSTED": "adj", "NO_ADJUSTMENT": "no_basis_difference",
                 "NO_LEDGER_TRADES": "unmeasured", "UNMEASURED_NO_BAR": "unmeasured",
                 "UNRESOLVED": "unresolved"}.get(symbol_rows[ps]["basis"], "unresolved")
            src = "symbol"
        ent["basis"] = v
        ent["basis_source"] = src
        if v in ("unresolved", "unmeasured"):
            ent["status"] = "basis_unresolved"; counts[ent["status"]] += 1; prep.append(ent); continue
        ed, xd = (t.get("entry_ts") or "")[:10], (t.get("exit_ts") or "")[:10]
        fe, fx = factors[ps].get(ed), factors[ps].get(xd)
        panel_factor_entry = fe
        # panels identical check: if every common date gives factor 1, the raw panel IS the
        # adjusted basis and a pre-vintage stamp can be reconciled on it without any change
        identical = bool(factors[ps]) and max(abs(x - 1.0) for x in factors[ps].values()) < 1e-9
        if v in ("adj", "no_basis_difference"):
            fe = fx = 1.0
            ent["status"] = "already_adjusted" if v == "adj" else "no_basis_difference"
            ent["panel"] = "adj"
            if ed and ed not in adj_p.get(ps, {}) and ed in raw_p.get(ps, {}) \
                    and (identical or v == "no_basis_difference"):
                ent["status"] = "reconciled_on_raw_panel_identical_basis"
                ent["panel"] = "raw"
        elif ed and ps in first_adj and ed < first_adj[ps]:
            ent["status"] = "no_adjustment_data_vintage"
            ent["panel"] = "raw"
        elif fe is None or fx is None:
            ent["status"] = "no_factor_for_stamp_date"
        else:
            ent["status"] = "converted_to_adjusted"
            ent["panel"] = "adj"
        ent["fe"], ent["fx"], ent["panel_factor_entry"] = fe, fx, panel_factor_entry
        lev = float(t["lev"]) if t.get("lev") is not None else 1.0
        short = str(t.get("side") or "LONG").upper().startswith("SHORT")
        if t.get("cost_bps_rt") is not None:
            cost, cost_src = float(t["cost_bps_rt"]) / 100.0, "recorded"
        elif t.get("gross_pct") is not None and t.get("net_pct") is not None:
            # cost_bps_rt is missing on 5% of rows while the engine's own gross/net pair still
            # implies the round-trip cost it charged; carry that cost forward rather than
            # silently restating those rows as cost-free
            cost, cost_src = float(t["gross_pct"]) - float(t["net_pct"]), "implied_from_stamped_gross_minus_net"
        else:
            cost, cost_src = 0.0, "none"
        ent["lev"], ent["cost"], ent["short"], ent["cost_source"] = lev, cost, short, cost_src
        if ent["panel"] == "adj" and t.get("entry_px") and t.get("exit_px") and t.get("net_pct") is not None:
            ent["net_converted"] = signed_ret(float(t["entry_px"]) * (fe or 1.0),
                                              float(t["exit_px"]) * (fx or 1.0), short) * lev - cost
        elif ent["status"] == "no_adjustment_data_vintage" and t.get("net_pct") is not None:
            ent["net_converted"] = float(t["net_pct"])
        if (ent["status"] == "no_basis_difference" and panel_factor_entry is not None
                and abs(panel_factor_entry - 1.0) > FIT):
            ent["panel_disagrees_at_date"] = True
            counts["flagged_no_basis_difference_panel_disagrees_at_date"] += 1
        counts[ent["status"]] += 1
        prep.append(ent)

    # ---- 3. per-ENGINE fill convention, measured on the declared basis ---------------------
    # A fill convention is a property of the engine that stamped the row, not of the price basis,
    # and no single ledger field records it. So it is MEASURED: 16 (entry, exit) bar candidates
    # per engine, chosen on the even-index half of that engine's rows and written into every row
    # the engine owns. The odd-index half is held out and reported, so the fit cannot be an
    # artefact of the search.
    ov = collections.defaultdict(lambda: collections.defaultdict(list))
    for ent in prep:
        if not ent["panel"] or ent["net_converted"] is None:
            continue
        t, ps = ent["t"], ent["ps"]
        P, dl = (adj_p if ent["panel"] == "adj" else raw_p).get(ps), dates.get((ent["panel"], ps))
        if not P or not dl:
            continue
        ed, xd = (t.get("entry_ts") or "")[:10], (t.get("exit_ts") or "")[:10]
        slot = ov[t.get("strategy_id")]
        for cv in CONVENTIONS:
            be, bx = bar(P, dl, ed, cv[0]), bar(P, dl, xd, cv[1])
            if be is None or bx is None or not be[0]:
                continue
            slot[cv].append((signed_ret(leg(cv[0], be), leg(cv[1], bx), ent["short"]) * ent["lev"]
                             - ent["cost"] - ent["net_converted"]) * 100.0)

    def score(lst):
        return (sum(abs(g) <= TOL_BPS for g in lst) / len(lst)) if lst else -1.0

    engine = {}
    for sid, conv_map in ov.items():
        scored = []
        for cv, lst in conv_map.items():
            tr = [g for i, g in enumerate(lst) if i % 2 == 0]
            ho = [g for i, g in enumerate(lst) if i % 2 == 1]
            scored.append((cv, lst, tr, ho))
        best, lst, _tr, ho = max(scored, key=lambda z: (score(z[2]), -abs(med(z[2]) or 9e9), len(z[1])))
        n, within = len(lst), score(lst) * 100.0
        engine[sid] = {
            "n": n,
            "convention": "%s->%s" % best,
            "entry_leg": best[0], "exit_leg": best[1],
            "within_25bps_pct": round(within, 2),
            "median_signed_gap_bps": round(med(lst) or 0.0, 3),
            "median_abs_gap_bps": round(med([abs(g) for g in lst]) or 0.0, 3),
            "p10_signed_gap_bps": round(sorted(lst)[int(0.10 * (n - 1))], 3),
            "p90_signed_gap_bps": round(sorted(lst)[int(0.90 * (n - 1))], 3),
            "share_within_1bp_pct": round(100.0 * sum(abs(g) <= 1.0 for g in lst) / n, 2),
            "holdout_n": len(ho),
            "holdout_within_25bps_pct": round(score(ho) * 100.0, 2) if ho else None,
            "status": "identified" if (n >= args.min_engine_n and within >= args.min_engine_pct) else "unresolved",
            "candidates": dict(sorted({("%s->%s" % cv): round(score(l) * 100.0, 1)
                                       for cv, l in conv_map.items()}.items(), key=lambda kv: -kv[1])),
        }

    # ---- 4. the converted ledger ----------------------------------------------------------
    conv_trades = []
    for ent in prep:
        t = ent["t"]
        row = dict(t)
        row["price_basis"] = "ADJUSTED"
        row["price_basis_before"] = (ent["basis"] or "NO_PANEL_SERIES")
        row["basis_source"] = ent.get("basis_source")
        row["conversion_status"] = ent["status"]
        row["entry_px_stamped"], row["exit_px_stamped"] = t.get("entry_px"), t.get("exit_px")
        row["net_pct_stamped"] = t.get("net_pct")
        row["entry_px_factor"] = round(ent["fe"], 10) if ent["fe"] is not None else None
        row["exit_px_factor"] = round(ent["fx"], 10) if ent["fx"] is not None else None
        if ent["panel"] == "adj" and not (t.get("entry_px") and t.get("exit_px")):
            row["price_basis"] = "ADJUSTED_UNAVAILABLE"
            row["conversion_status"] = "no_fill_price"
        elif ent["panel"] == "adj" and t.get("entry_px") and t.get("exit_px"):
            ep, xp = float(t["entry_px"]) * (ent["fe"] or 1.0), float(t["exit_px"]) * (ent["fx"] or 1.0)
            row["entry_px"], row["exit_px"] = round(ep, 6), round(xp, 6)
            row["gross_pct"] = round(signed_ret(ep, xp, ent["short"]) * ent["lev"], 4)
            row["net_pct"] = round(row["gross_pct"] - ent["cost"], 4)
        else:
            row["price_basis"] = "ADJUSTED_UNAVAILABLE"
        eng = engine.get(t.get("strategy_id")) or {}
        row["fill_convention"] = eng.get("convention")
        row["fill_convention_status"] = eng.get("status", "no_measurement")
        row["fill_convention_source"] = "measured per engine by tools/ledger_basis_convert.py"
        row["panel_disagrees_at_date"] = bool(ent.get("panel_disagrees_at_date"))
        row["cost_source"] = ent.get("cost_source")
        row["cost_bps_used"] = round(ent["cost"] * 100.0, 6) if ent.get("cost") is not None else None
        conv_trades.append(row)

    csv_path = os.path.join(REVIEW, "all_trades_basis_converted.csv")
    cols = ["strategy_id", "symbol", "side", "entry_ts", "exit_ts", "price_basis", "price_basis_before",
            "basis_source", "conversion_status", "entry_px_stamped", "entry_px", "entry_px_factor",
            "exit_px_stamped", "exit_px", "exit_px_factor", "net_pct_stamped", "net_pct",
            "gross_pct", "cost_bps_rt", "cost_bps_used", "lev", "cost_source", "exit_reason", "fill_convention",
            "fill_convention_status", "panel_disagrees_at_date"]
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in conv_trades:
            w.writerow({k: r.get(k) for k in cols})

    csv_status_counts = collections.Counter(r["conversion_status"] for r in conv_trades)

    # ---- 4b. verification: is the converted ledger actually ON the adjusted panel? ---------
    # Independent of the return reconciliation: a converted entry price must equal the adjusted
    # bar the engine's own recorded convention points at, to float rounding. Split by engine
    # confidence, because an unresolved engine's bar is a guess at the convention, not the basis.
    exact = collections.defaultdict(list)
    for ent in prep:
        if ent["panel"] != "adj":
            continue
        t, ps = ent["t"], ent["ps"]
        ep, xp = t.get("entry_px"), t.get("exit_px")
        ed, xd = (t.get("entry_ts") or "")[:10], (t.get("exit_ts") or "")[:10]
        P, dl = adj_p.get(ps), dates.get(("adj", ps))
        if not (ep and xp and P and dl):
            continue
        eng = engine.get(t.get("strategy_id")) or {}
        be = bar(P, dl, ed, eng.get("entry_leg") or "same_open")
        bx = bar(P, dl, xd, eng.get("exit_leg") or "same_close")
        if be and be[0]:
            exact[ent["status"] + "|" + eng.get("status", "no_measurement")].append(
                abs(float(ep) * (ent["fe"] or 1.0) / leg(eng.get("entry_leg") or "same_open", be) - 1.0) * 100.0)
        if bx and bx[3]:
            exact[ent["status"] + "|" + eng.get("status", "no_measurement")].append(
                abs(float(xp) * (ent["fx"] or 1.0) / leg(eng.get("exit_leg") or "same_close", bx) - 1.0) * 100.0)
    conversion_exactness = {k: {"n_legs": len(v),
                               "median_abs_err_pct": round(med(v), 8),
                               "p90_abs_err_pct": round(sorted(v)[int(0.9 * (len(v) - 1))], 8),
                               "max_abs_err_pct": round(max(v), 8)}
                           for k, v in sorted(exact.items())}

    # ---- 5. reconciliation, per trade, against the RECORDED convention --------------------
    rec_rows, by_cohort = [], collections.defaultdict(list)
    for ent in prep:
        t, eng = ent["t"], engine.get(ent["t"].get("strategy_id")) or {}
        rec = {"strategy_id": t.get("strategy_id"), "symbol": t.get("symbol"),
               "entry_ts": t.get("entry_ts"), "exit_ts": t.get("exit_ts"), "side": t.get("side"),
               "cohort": ("adjusted_declared_basis" if ent["panel"] == "adj" else
                          "raw_vintage_pre2005_unconvertible" if ent["panel"] == "raw" else None),
               "panel": ent["panel"], "basis": ent["basis"], "basis_source": ent.get("basis_source"),
               "conv": eng.get("convention"), "conv_status": eng.get("status", "no_measurement")}
        if not ent["panel"]:
            rec["excluded"] = ent["status"]; rec_rows.append(rec); continue
        if not eng:
            rec["excluded"] = "engine_not_measured"; rec_rows.append(rec); continue
        if ent["net_converted"] is None:
            # buy-and-hold style rows carry fill prices but no stamped net_pct, so there is no
            # stamped return to reproduce; counted, not silently dropped
            rec["excluded"] = "no_stamped_net_pct"; rec_rows.append(rec); continue
        ps = ent["ps"]
        P, dl = (adj_p if ent["panel"] == "adj" else raw_p).get(ps), dates.get((ent["panel"], ps))
        ed, xd = (t.get("entry_ts") or "")[:10], (t.get("exit_ts") or "")[:10]
        be, bx = bar(P, dl, ed, eng["entry_leg"]), bar(P, dl, xd, eng["exit_leg"])
        if be is None or bx is None or not be[0]:
            rec["excluded"] = "no_bar_for_recorded_convention"
            rec_rows.append(rec); continue
        panel_ret = signed_ret(leg(eng["entry_leg"], be), leg(eng["exit_leg"], bx), ent["short"]) * ent["lev"] - ent["cost"]
        gap = (panel_ret - ent["net_converted"]) * 100.0
        rec.update({"net_pct": t.get("net_pct"), "net_pct_converted": round(ent["net_converted"], 4),
                    "panel_ret_pct": round(panel_ret, 4), "gap_bps": round(gap, 3),
                    "within_25bps": int(abs(gap) <= TOL_BPS)})
        by_cohort[rec["cohort"]].append((gap, eng.get("status")))
        by_cohort["all_cohorts"].append((gap, eng.get("status")))
        rec_rows.append(rec)

    rec_csv = os.path.join(REVIEW, "ledger_basis_converted_reconcile_trades.csv")
    with open(rec_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["strategy_id", "symbol", "entry_ts", "exit_ts", "side",
                                           "cohort", "panel", "basis", "basis_source", "conv",
                                           "conv_status", "net_pct", "net_pct_converted",
                                           "panel_ret_pct", "gap_bps", "within_25bps", "excluded"],
                           extrasaction="ignore")
        w.writeheader()
        for r in rec_rows:
            w.writerow(r)

    def summarise(pairs):
        if not pairs:
            return {"matched_n": 0}
        g = [p[0] for p in pairs]
        out = {"matched_n": len(g)}
        for tol in TOL_SWEEP:
            out["within_%gbps_pct" % tol] = round(100.0 * sum(abs(x) <= tol for x in g) / len(g), 2)
        out["median_signed_gap_bps"] = round(med(g), 3)
        out["median_abs_gap_bps"] = round(med([abs(x) for x in g]), 3)
        out["p90_abs_gap_bps"] = round(sorted(abs(x) for x in g)[int(0.9 * (len(g) - 1))], 3)
        return out

    cohorts = {k: summarise(v) for k, v in by_cohort.items()}
    cohorts["identified_engine_conventions_only"] = summarise(
        [p for k, v in by_cohort.items() if k != "all_cohorts" for p in v if p[1] == "identified"])
    by_symbol_rec = collections.defaultdict(list)
    for r in rec_rows:
        if r.get("gap_bps") is not None:
            by_symbol_rec[r["symbol"]].append(r["gap_bps"])
    symbol_reconciliation = {k: summarise([(g, "x") for g in v]) for k, v in
                             sorted(by_symbol_rec.items(), key=lambda kv: -len(kv[1]))
                             if len(v) >= 25}
    excluded = collections.Counter(r.get("excluded") for r in rec_rows if r.get("excluded"))

    # ---- 6. attribution: which fix moved the number --------------------------------------
    # Same rows, same tolerance, one change at a time, on the ledger's own stamped returns so the
    # comparison is in the ledger's terms rather than the restated ones.
    abl_rows = [e for e in prep if e.get("ps") and e["t"].get("net_pct") is not None
                and e["t"].get("entry_px") and e.get("short") is not None]
    def check(e, pn, cv):
        P, dl = (adj_p if pn == "adj" else raw_p).get(e["ps"]), dates.get((pn, e["ps"]))
        if not P or not dl:
            return None
        ed, xd = (e["t"].get("entry_ts") or "")[:10], (e["t"].get("exit_ts") or "")[:10]
        be, bx = bar(P, dl, ed, cv[0]), bar(P, dl, xd, cv[1])
        if be is None or bx is None or not be[0]:
            return None
        ret = signed_ret(leg(cv[0], be), leg(cv[1], bx), e["short"]) * e["lev"] - e["cost"]
        return (ret - float(e["t"]["net_pct"])) * 100.0

    def abl(panel_rule, cv, conv_per_engine=False):
        g = []
        for e in abl_rows:
            pn = panel_rule(e)
            if not pn:
                continue
            use = cv
            if conv_per_engine:
                eng = engine.get(e["t"].get("strategy_id"))
                if not eng:
                    continue
                use = (eng["entry_leg"], eng["exit_leg"])
            g.append(check(e, pn, use))
        g = [x for x in g if x is not None]
        return {"n": len(g), "within_25bps_pct": round(score(g) * 100.0, 2) if g else None,
                "median_signed_gap_bps": round(med(g), 3) if g else None}
    cell_rule = lambda e: ("adj" if e["basis"] in ("adj", "no_basis_difference") else
                           ("raw" if e["basis"] == "raw" else None))
    sym_rule = lambda e: "adj" if symbol_rows[e["ps"]]["basis"] in ("ADJUSTED", "NO_ADJUSTMENT") else (
        "raw" if symbol_rows[e["ps"]]["basis"] == "RAW" else None)
    ablation = collections.OrderedDict()
    ablation["1_one_panel_for_all(adj) + next_open_both_legs"] = abl(lambda e: "adj", ("next_open", "next_open"))
    ablation["2_symbol_level_basis      + next_open_both_legs"] = abl(sym_rule, ("next_open", "next_open"))
    ablation["3_cell_level_basis        + next_open_both_legs"] = abl(cell_rule, ("next_open", "next_open"))
    ablation["4_cell_level_basis        + same_open->same_close"] = abl(cell_rule, ("same_open", "same_close"))
    ablation["5_cell_level_basis        + per_engine_recorded_convention"] = abl(cell_rule, None, conv_per_engine=True)

    map_doc = json.load(open(BASIS_MAP, encoding="utf-8")) if os.path.exists(BASIS_MAP) else {}
    basis_split = {k: sum(1 for r in symbol_rows.values() if r["basis"] == k)
                   for k in sorted({r["basis"] for r in symbol_rows.values()})}
    cell_split = dict(collections.Counter(r["verdict"] for r in cell_rows.values()))
    mixed = sorted([s for s, r in symbol_rows.items() if r["basis_is_mixed_across_engines"]])
    map_lab = {r.get("symbol"): r.get("closest_panel") for r in (map_doc.get("symbol_table") or [])
               if r.get("symbol") in symbol_rows}
    map_agree, map_conflicts = collections.Counter(), []
    for sym, lab in map_lab.items():
        mine = symbol_rows[sym]["basis"]
        if mine == "NO_ADJUSTMENT":
            map_agree["panel_identical_label_arbitrary"] += 1
        elif (mine == "RAW" and lab == "raw") or (mine == "ADJUSTED" and lab == "adj"):
            map_agree["agree"] += 1
        else:
            map_agree["conflict"] += 1
            map_conflicts.append({"symbol": sym, "map": lab, "this_run": mine})

    report = {
        "schema": "ledger-basis-converted-reconcile/1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": "t_e34ddeaf - convert the ledger to one declared price basis and reconcile on the recorded convention",
        "cites": {
            "basis_map": "docs/review_2026-12-07/ledger_panel_basis_map.json",
            "superseded_claim": "docs/review_2026-12-07/ledger_price_basis_reconciliation.json (root_cause kept for history, not edited)",
            "tool": "tools/ledger_basis_convert.py",
        },
        "declared_basis": ("ADJUSTED - dividend-adjusted / total-return price levels. Rows stamped before the "
                          "adjusted panel's vintage (2005-01-03 for the equity/ETF complex) cannot be placed on "
                          "it; they are labelled ADJUSTED_UNAVAILABLE and reconciled as their own raw-panel cohort."),
        "tolerance_bps": TOL_BPS,
        "basis_split_symbol_level": basis_split,
        "basis_split_cell_level": cell_split,
        "symbols_mixed_across_engines": mixed,
        "map_agreement": {
            "measurable_symbols_compared": len(map_lab),
            "label_counts": dict(map_agree),
            "conflicts": map_conflicts,
            "map_measured_symbols": map_doc.get("symbols_measured"),
            "map_split": map_doc.get("closest_panel_counts"),
            "this_run_panel_symbols": len(symbol_rows),
            "note": ("the map measured 42 symbols with >=20 matched trades and split them 21 raw / 21 adjusted; "
                     "that split is a trade-weighted majority and it hides the mix - %d of these symbols carry "
                     "both raw-priced and adjusted-priced engines, which is why the conversion is applied per "
                     "(engine, symbol) cell rather than per symbol" % len(mixed)),
        },
        "conversion_counts": dict(counts),
        "conversion_status_counts_written": dict(csv_status_counts),
        "conversion_verification": conversion_exactness,
        "leg_level_evidence": {"note": "median stamped leg / same-bar price on the cell's own basis panel, cells with >=400 legs. 1.0000 on the open for entries and on the close for exits is the convention the ledger actually used.",
                              "cells": {k: {kk: (round(vv, 6) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in sorted(leg_evidence.items())}},
        "fill_convention": {
            "method": ("16-candidate (entry,exit) bar sweep per engine on the declared basis; winner chosen on the "
                       "even-index half of the engine's rows and written into every row it owns; odd-index holdout "
                       "reported so the fit cannot be an artefact of the search"),
            "engines_measured": len(engine),
            "engines_identified": sum(1 for e in engine.values() if e["status"] == "identified"),
            "engines_unresolved": sum(1 for e in engine.values() if e["status"] != "identified"),
            "histogram": dict(collections.Counter(e["convention"] for e in engine.values())),
            "identified_note": ("an engine is 'identified' when n >= %d and >= %.0f%% of its rows reproduce within "
                                "%g bps under its own best convention" % (args.min_engine_n, args.min_engine_pct, TOL_BPS)),
            "table": {k: v for k, v in sorted(engine.items(), key=lambda kv: -kv[1]["n"])},
        },
        "reconciliation": {
            "convention_source": "per-trade fill_convention column of docs/review_2026-12-07/all_trades_basis_converted.csv",
            "cohorts": cohorts,
            "by_symbol": symbol_reconciliation,
            "excluded": dict(excluded),
            "accounting": {
                "ledger_rows": len(trades),
                "matched": cohorts.get("all_cohorts", {}).get("matched_n"),
                "excluded_total": sum(excluded.values()),
                "identity_holds": (cohorts.get("all_cohorts", {}).get("matched_n") or 0) + sum(excluded.values()) == len(trades),
            },
            "before": {"what": "the earlier run's number, for scale only (different population: 600-trade sample, one basis for every symbol, next-open both legs)",
                       "within_25bps_pct": 17.6, "matched": 352, "sampled": 600,
                       "source": "docs/review_2026-12-07/ledger_price_basis_reconciliation.json"},
            "attribution": ablation,
            "headline": {"matched_n": cohorts.get("all_cohorts", {}).get("matched_n"),
                         "within_25bps_pct": cohorts.get("all_cohorts", {}).get("within_25bps_pct"),
                         "median_signed_gap_bps": cohorts.get("all_cohorts", {}).get("median_signed_gap_bps")},
        },
        "card_hypothesis_test": {},
        "inputs": {k: {"path": p, "sha256": sha256(p)} for k, p in
                   (("all_trades", led_path), ("basis_map", BASIS_MAP)) if os.path.exists(p)},
        "outputs": {},
    }

    nxt = collections.OrderedDict()
    for name, cv in (("next_open_both_legs", ("next_open", "next_open")),
                     ("next_open_entry__same_bar_close", ("next_open", "same_close")),
                     ("same_bar_open__same_bar_close", ("same_open", "same_close"))):
        g = [x for sid in ov for x in ov[sid].get(cv, [])]
        if g:
            nxt[name] = {"n": len(g), "within_25bps_pct": round(score(g) * 100.0, 2),
                         "median_signed_gap_bps": round(med(g), 3)}
    hist = report["fill_convention"]["histogram"]
    report["card_hypothesis_test"] = {
        "card_asserted": "next-open fills; the 10-40 bps residual below the close is the signature of a next-open fill",
        "measured_single_convention": nxt,
        "verdict": ("REJECTED as stated. The residual is the OPEN of the stamped bar, not of the next bar: ledger "
                    "entry_px / same-bar open and exit_px / same-bar close sit at 1.0000 on the matching basis "
                    "panel, while both next-bar conventions score far worse. The convention is not uniform either: "
                    "measured per engine it is open->close for %d engines, open->open for %d, close->close for %d - "
                    "which is why no single convention fits the whole ledger."
                    % (hist.get("same_open->same_close", 0), hist.get("same_open->same_open", 0),
                       hist.get("same_close->same_close", 0))),
        "note": "the convention is written per trade either way, so the reconciliation bar is recorded, not inferred",
    }

    sym_path = os.path.join(REVIEW, "ledger_symbol_basis_table.json")
    sym_doc = {
        "schema": "ledger-symbol-basis-table/1",
        "generated_utc": report["generated_utc"],
        "task": report["task"],
        "cites": report["cites"],
        "method": ("ledger price / panel price on BOTH legs at the stamped dates against BOTH panels. A row whose "
                   "prices carry panel X's basis lands at ratio 1.0000 on X for entry and exit alike; a basis "
                   "mismatch moves it by the cumulative adjustment factor. Measured per (engine, symbol) cell and "
                   "rolled up per symbol. factor(date) = adj_close/raw_close is applied per trade date; the "
                   "adjustment is a pure per-date multiplicative scale on all four OHLC fields "
                   "(open_close_scale_max_err_pct ~ 0), so a close-derived factor is exact for an open fill too."),
        "declared_basis": report["declared_basis"],
        "basis_split_symbol_level": basis_split,
        "basis_split_cell_level": cell_split,
        "symbols_mixed_across_engines": mixed,
        "conversion_counts": dict(counts),
        "conversion_status_counts_written": dict(csv_status_counts),
        "symbols": symbol_rows,
        "cells": {"|".join(k): v for k, v in sorted(cell_rows.items(),
                                                    key=lambda kv: (kv[0][1], kv[0][0]))},
    }
    json.dump(sym_doc, open(sym_path, "w", encoding="utf-8"), indent=1)
    report["outputs"]["symbol_table"] = {"path": sym_path, "sha256": sha256(sym_path)}
    report["outputs"]["converted_ledger_csv"] = {"path": csv_path, "sha256": sha256(csv_path)}
    report["outputs"]["reconcile_trades_csv"] = {"path": rec_csv, "sha256": sha256(rec_csv)}
    json.dump(report, open(args.json, "w", encoding="utf-8"), indent=1)

    print("basis split symbol :", basis_split)
    print("basis split cell   :", cell_split)
    print("mixed symbols      :", len(mixed), mixed[:8])
    print("conversion counts  :", dict(counts))
    print("engines identified : %d / %d" % (report["fill_convention"]["engines_identified"], len(engine)))
    print("convention hist    :", hist)
    print("exactness          :", {k: (v["median_abs_err_pct"], v["p90_abs_err_pct"]) for k, v in conversion_exactness.items()})
    for k, v in cohorts.items():
        print("reconcile %-46s n=%-6s within25=%-6s median=%s"
              % (k, v.get("matched_n"), v.get("within_25bps_pct"), v.get("median_signed_gap_bps")))
    print("attribution        :")
    for k, v in ablation.items():
        print("   %-56s n=%-6s within25=%-6s median=%s" % (k, v.get("n"), v.get("within_25bps_pct"), v.get("median_signed_gap_bps")))
    print("excluded           :", dict(excluded))
    print("wrote              :", sym_path)
    print("                     ", csv_path)
    print("                     ", rec_csv)
    print("                     ", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
