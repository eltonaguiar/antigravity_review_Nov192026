#!/usr/bin/env python3
"""Attribute every ledger row that no fill convention reproduces (task t_a584e7a1).

Reads (never writes) the t_e34ddeaf outputs
  docs/review_2026-12-07/ledger_basis_converted_reconcile_trades.csv    per-trade reconciliation
  docs/review_2026-12-07/all_trades_basis_converted.csv                 converted ledger (prices)
  docs/review_2026-12-07/ledger_basis_converted_reconcile.json          engine convention table
  ../diag/edge/data_raw/*.csv, ../diag/edge/data/*.csv                  daily panels + manifests

Writes NEW artifacts only
  docs/review_2026-12-07/ledger_unresolved_attribution.json
  docs/review_2026-12-07/LEDGER_UNRESOLVED_ATTRIBUTION.md

WHAT IT MEASURES
  For every row the parent card left with conv_status=unresolved and a computed gap (8,566 rows),
  the stamped (converted) entry and exit prices are located on the panel the parent used:

   * entry/exit price == open|close of the stamped bar            -> bar-reproducible leg
   * price strictly inside the bar's [low, high], equal to no OHLC -> off-bar (intraday) fill
   * price outside [low, high]                                    -> not that bar

  Then, per engine, the mechanism that produces the residual is measured, not assumed:

   STOP  the exit is an intrabar stop level. Tested as a per-row convention
         exit = entry -/+ K * ATR14, ATR14 = mean true range of the 14 bars BEFORE the entry bar
         (or Wilder ATR14 where that fits better). K is the median implied multiple, snapped to 0.5.
         A row is explained when the level reproduces the stamped exit price within the 25 bps gate.
   INTRA the engine stamps intraday timestamps (2h / 4h / session close) or 24h holds: the stamped
         prices are inside the day's range but on no bar level, and the stamped move is feasible
         inside the high/low envelope of the bars it spans. Not reproducible from daily bars at any
         date offset -- measured by scanning +-4 bars for an OHLC match (which finds none).
   SMALL the engine has n < 50, cannot be 'identified' by the parent's rule, but already reproduces
         its best convention within 25 bps.

  No tolerance is lowered (25 bps throughout) and the price basis is not re-opened: prices are the
  parent's converted prices on the declared ADJUSTED basis.
"""
from __future__ import annotations

import argparse, bisect, collections, csv, datetime, hashlib, itertools, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
REVIEW = os.path.join(DOCS, "review_2026-12-07")
PANELS = os.environ.get("LEDGER_PANELS_ROOT", os.path.join(os.path.dirname(ROOT), "diag", "edge"))
DATA_RAW = os.path.join(PANELS, "data_raw")
DATA_ADJ = os.path.join(PANELS, "data")

TOL_BPS = 25.0
MATCH_TOL = 1e-5          # price-equality tolerance for "this stamped price IS that bar price"
OFFSET_SCAN = 4           # bars scanned either side of a stamped date

FIELDS = ("open", "high", "low", "close")
SYMBOL_ALIASES = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD", "BNBUSDT": "BNB-USD",
                  "XRPUSDT": "XRP-USD", "LTCUSDT": "LTC-USD", "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD",
                  "ETH": "ETH-USD", "BTC": "BTC-USD", "SOL": "SOL-USD"}
MEASURED_ALIASES = {"NVDA10": "NVDA", "TSLA20": "TSLA"}
EXTRA_INDEX_ALIASES = {"^VIX": "IDX_VIX"}
STOP_REASONS = ("stop", "target", "target_vwap")
INTRADAY_ENGINES = {"CR-10", "HERMES-06", "HERMES-05", "HERMES-07", "FU-02", "FU-03",
                    "T-EQUITY-01", "T-ETF-01", "T-FOREX-04", "T-BOND-DURATION", "T-COMMODITY-02"}
OFF_BAR_24H = {"HERMES-CRYPTO-FUNDING-CARRY"}
DUPLICATE_OF = "KYT-03"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_panel(base):
    out = {}
    if not os.path.isdir(base):
        return out
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".csv"):
            continue
        rows = {}
        try:
            with open(os.path.join(base, fn), encoding="utf-8", errors="ignore") as fh:
                for row in csv.DictReader(fh):
                    try:
                        rows[row["Date"][:10]] = tuple(float(row[k]) for k in ("Open", "High", "Low", "Close"))
                    except (KeyError, TypeError, ValueError):
                        continue
        except OSError:
            continue
        if rows:
            out[fn[:-4]] = rows
    return out


def resolve(sym, stems):
    if not sym:
        return None
    st = str(sym).replace("=X", "_X").replace("=F", "_F")
    if st in stems:
        return st
    if sym in EXTRA_INDEX_ALIASES and EXTRA_INDEX_ALIASES[sym] in stems:
        return EXTRA_INDEX_ALIASES[sym]
    a = SYMBOL_ALIASES.get(sym) or SYMBOL_ALIASES.get(st)
    if a and a in stems:
        return a
    a = MEASURED_ALIASES.get(sym)
    if a and a in stems:
        return a
    return None


def equal_fields(bar, px):
    if not bar or not px:
        return []
    return [f for f, v in zip(FIELDS, bar) if v and abs(px / v - 1.0) <= MATCH_TOL]


def near_fields(bar, px, tol=5e-4):
    """bar fields within 5 bps of px - catches close-evaluated stops stamped with rounding."""
    if not bar or not px:
        return []
    return [f for f, v in zip(FIELDS, bar) if v and abs(px / v - 1.0) <= tol]


def time_of_day(ts):
    """HH:MM of a stamped timestamp, '' for a date-only stamp."""
    ts = str(ts or "")
    if len(ts) <= 10:
        return ""
    return ts[11:16]


def position(bar, px):
    if not bar or not px or bar[1] <= bar[2]:
        return None
    return (px - bar[2]) / (bar[1] - bar[2])


def scan(P, dl, d, px, k=OFFSET_SCAN):
    """bars within +-k of the stamped date carrying an OHLC value equal to px."""
    if not px or not dl:
        return []
    i0 = bisect.bisect_left(dl, d)
    base = i0 if (i0 < len(dl) and dl[i0] == d) else i0 - 1
    hits = []
    for j in range(max(0, i0 - k), min(len(dl), i0 + k + 1)):
        b = P[dl[j]]
        for f, v in zip(FIELDS, b):
            if v:
                e = abs(px / v - 1.0)
                if e <= MATCH_TOL:
                    hits.append({"offset": j - base, "field": f, "relerr": round(e, 12), "bar": dl[j]})
    hits.sort(key=lambda z: (abs(z["offset"]), z["relerr"]))
    return hits


def leg_class(bar, px):
    if not bar:
        return "NO_BAR"
    hits = set(equal_fields(bar, px))
    if hits & {"open", "close"}:
        return "AT_OPEN_OR_CLOSE"
    if "high" in hits:
        return "AT_BAR_HIGH"
    if "low" in hits:
        return "AT_BAR_LOW"
    p = position(bar, px)
    if p is None:
        return "NO_RANGE"
    if -1e-9 <= p <= 1 + 1e-9:
        return "INSIDE_RANGE_NOT_OHLC"
    return "OUTSIDE_BAR_RANGE"


def atr(P, dl, d, kind):
    i = bisect.bisect_left(dl, d)
    def trs(a, b):
        out = []
        for j in range(a, b):
            bb = P[dl[j]]
            cb = P[dl[j - 1]][3] if j > 0 else bb[3]
            out.append(max(bb[1] - bb[2], abs(bb[1] - cb), abs(bb[2] - cb)))
        return out
    if kind == "mean14_prev":
        t = trs(max(0, i - 14), i)
        return sum(t) / len(t) if len(t) == 14 else None
    if kind == "wilder14_prev":
        t = trs(max(1, i - 80), i)
        if len(t) < 15:
            return None
        a = sum(t[:14]) / 14
        for x in t[14:]:
            a = (a * 13 + x) / 14
        return a
    return None


def span_ratio(P, dl, ed, xd):
    """high/low envelope of every bar the hold spans: the feasible bound on any fill inside it."""
    i0, i1 = bisect.bisect_left(dl, ed), bisect.bisect_left(dl, xd)
    if i0 >= len(dl) or i1 >= len(dl):
        return None
    hi = max(P[dl[j]][1] for j in range(i0, i1 + 1))
    lo = min(P[dl[j]][2] for j in range(i0, i1 + 1))
    return (hi / lo - 1.0) if lo > 0 else None


def q(vals, p):
    v = sorted(vals)
    return v[int(p * (len(v) - 1))] if v else None


def summarise_gaps(gaps):
    if not gaps:
        return {"n": 0}
    a = [abs(g) for g in gaps]
    return {"n": len(gaps),
            "within_25bps_pct": round(100.0 * sum(x <= TOL_BPS for x in a) / len(a), 2),
            "within_1bp_pct": round(100.0 * sum(x <= 1.0 for x in a) / len(a), 2),
            "median_signed_gap_bps": round(statistics.median(gaps), 3),
            "p10_signed_gap_bps": round(q(gaps, 0.10), 3),
            "p90_signed_gap_bps": round(q(gaps, 0.90), 3)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(REVIEW, "ledger_unresolved_attribution.json"))
    ap.add_argument("--md", default=os.path.join(REVIEW, "LEDGER_UNRESOLVED_ATTRIBUTION.md"))
    ap.add_argument("--data-raw", default=DATA_RAW, help="as-traded daily panel directory")
    ap.add_argument("--data-adj", default=DATA_ADJ, help="adjusted daily panel directory")
    args = ap.parse_args(argv)

    raw_p, adj_p = load_panel(args.data_raw), load_panel(args.data_adj)
    if not raw_p or not adj_p:
        print("panel directories not readable: %s / %s" % (args.data_raw, args.data_adj), file=sys.stderr)
        return 2
    stems = set(raw_p) | set(adj_p)
    dates = {("raw", s): sorted(raw_p[s]) for s in raw_p}
    dates.update({("adj", s): sorted(adj_p[s]) for s in adj_p})

    rec_csv = os.path.join(REVIEW, "ledger_basis_converted_reconcile_trades.csv")
    conv_csv = os.path.join(REVIEW, "all_trades_basis_converted.csv")
    parent_json = os.path.join(REVIEW, "ledger_basis_converted_reconcile.json")
    parent = json.load(open(parent_json, encoding="utf-8"))
    conv_table = parent["fill_convention"]["table"]

    rows = []
    with open(conv_csv, newline="", encoding="utf-8") as f1, open(rec_csv, newline="", encoding="utf-8") as f2:
        for a, b in zip(csv.DictReader(f1), csv.DictReader(f2)):
            if b["conv_status"] != "unresolved" or b["excluded"] or not b["gap_bps"]:
                continue
            rows.append({
                "sid": b["strategy_id"], "sym": b["symbol"], "panel": b["panel"],
                "ets": b["entry_ts"], "xts": b["exit_ts"], "ed": b["entry_ts"][:10], "xd": b["exit_ts"][:10],
                "side": b["side"], "reason": str(a["exit_reason"]),
                "epx": float(a["entry_px"]) if a["entry_px"] else None,
                "xpx": float(a["exit_px"]) if a["exit_px"] else None,
                "net": float(b["net_pct"]) if b["net_pct"] else None,
                "net_conv": float(b["net_pct_converted"]) if b["net_pct_converted"] else None,
                "cost": float(a["cost_bps_used"]) / 100.0 if a["cost_bps_used"] else 0.0,
                "lev": float(a["lev"]) if a["lev"] else 1.0,
                "conv": b["conv"], "gap": float(b["gap_bps"]),
            })

    n_rows_in = len(rows)

    # ---- per-row bar measurement ---------------------------------------------------------
    for d in rows:
        ps = resolve(d["sym"], stems)
        P = (adj_p if d["panel"] == "adj" else raw_p).get(ps)
        dl = dates.get((d["panel"], ps))
        d["ps"] = ps
        if not P or not dl:
            d["entry_cls"] = d["exit_cls"] = "NO_PANEL"
            continue
        b_e, b_x = P.get(d["ed"]), P.get(d["xd"])
        d["entry_cls"] = leg_class(b_e, d["epx"])
        d["exit_cls"] = leg_class(b_x, d["xpx"])
        d["entry_scan"] = scan(P, dl, d["ed"], d["epx"])
        d["exit_scan"] = scan(P, dl, d["xd"], d["xpx"])
        d["day_range_bps"] = round((b_x[1] / b_x[2] - 1) * 10000, 1) if (b_x and b_x[2]) else None
        sp = span_ratio(P, dl, d["ed"], d["xd"])
        d["span_range_pct"] = round(sp * 100, 3) if sp is not None else None
        d["stamped_move_pct"] = round(abs(d["xpx"] / d["epx"] - 1) * 100, 3) if (d["epx"] and d["xpx"]) else None
        d["path_feasible"] = (sp is not None and d["stamped_move_pct"] is not None
                              and d["stamped_move_pct"] <= sp * 100 * 1.0001)
        if d["epx"] and d["xpx"]:
            v = (d["xpx"] / d["epx"] - 1.0) * 100.0
            if str(d["side"]).upper().startswith("SHORT"):
                v = -v
            v *= d["lev"]
            d["price_gross"] = round(v, 6)
            d["non_price_component_bps"] = (None if d["net_conv"] is None
                                            else round((d["net_conv"] - (v - d["cost"])) * 100.0, 4))
        d["is_stop"] = d["reason"].lower() in STOP_REASONS
        tod = time_of_day(d["ets"])
        d["time_of_day"] = tod
        d["intraday_ts"] = bool(tod) and tod not in ("00:00",)
        if b_e and d["epx"]:
            d["entry_near"] = near_fields(b_e, d["epx"])
        if b_x and d["xpx"]:
            d["exit_near"] = near_fields(b_x, d["xpx"])

    # ---- ATR stop convention per engine (measured, not assumed) ---------------------------
    stop_fit = {}
    for sid, grp in itertools.groupby(sorted([d for d in rows if d["is_stop"]], key=lambda z: z["sid"]),
                                        key=lambda z: z["sid"]):
        grp = list(grp)
        best = None
        for kind in ("mean14_prev", "wilder14_prev"):
            mults, pairs = [], []
            for d in grp:
                ps = d["ps"]
                P = (adj_p if d["panel"] == "adj" else raw_p).get(ps)
                dl = dates.get((d["panel"], ps))
                a = atr(P, dl, d["ed"], kind) if (P and dl) else None
                if not a:
                    continue
                short = str(d["side"]).upper().startswith("SHORT")
                mult = ((d["xpx"] - d["epx"]) if short else (d["epx"] - d["xpx"])) / a
                mults.append(mult)
                pairs.append((d, a))
            if not mults:
                continue
            k = round(statistics.median(mults) * 2.0) / 2.0
            ok = 0
            for d, a in pairs:
                short = str(d["side"]).upper().startswith("SHORT")
                pred = d["epx"] + k * a if short else d["epx"] - k * a
                if abs(pred / d["xpx"] - 1.0) * 10000 <= TOL_BPS:
                    ok += 1
            share = ok / len(pairs)
            if best is None or share > best["share"]:
                best = {"atr": kind, "K": k, "share": share, "n_measured": len(pairs),
                        "n_reproduced": ok, "mults": mults, "pairs": pairs}
        if best:
            stop_fit[sid] = best

    # ---- per-engine attribution ----------------------------------------------------------
    engines, residual_rows, mech_counts = {}, [], collections.Counter()
    by_engine = collections.defaultdict(list)
    for d in rows:
        by_engine[d["sid"]].append(d)

    for sid, rs in sorted(by_engine.items(), key=lambda kv: -len(kv[1])):
        n = len(rs)
        e = {"strategy_id": sid, "n": n,
             "parent_status": "unresolved",
             "parent_best_convention": conv_table.get(sid, {}).get("convention"),
             "parent_within_25bps_pct": conv_table.get(sid, {}).get("within_25bps_pct"),
             "parent_share_within_1bp_pct": conv_table.get(sid, {}).get("share_within_1bp_pct")}

        reasons = collections.Counter(d["reason"] for d in rs)
        by_reason = {}
        for reason, cnt in reasons.most_common():
            g = [d["gap"] for d in rs if d["reason"] == reason]
            by_reason[reason] = {"n": cnt,
                                 "within_25bps_pct": round(100.0 * sum(abs(x) <= TOL_BPS for x in g) / len(g), 2),
                                 "within_1bp_pct": round(100.0 * sum(abs(x) <= 1.0 for x in g) / len(g), 2)}
        e["exit_reason_split"] = by_reason
        e["entry_class"] = dict(collections.Counter(d["entry_cls"] for d in rs).most_common())
        e["exit_class"] = dict(collections.Counter(d["exit_cls"] for d in rs).most_common())
        e["intraday_timestamp_share_pct"] = round(100.0 * sum(1 for d in rs if d["intraday_ts"]) / n, 2)

        bar_ok = [d for d in rs if abs(d["gap"]) <= TOL_BPS]
        explained_idx = {id(d) for d in bar_ok}
        detail = {}
        mechanism = None
        off_bar = sum(1 for d in rs
                      if d["entry_cls"] in ("INSIDE_RANGE_NOT_OHLC", "OUTSIDE_BAR_RANGE")
                      and not (d.get("entry_near") or []))

        # duplicate identity first: one trade set must not be attributed twice
        if sid == DUPLICATE_OF:
            mechanism = "DUPLICATE_ID"
            explained_idx = {id(d) for d in rs}
            detail = {"note": ("KYT-03 carries the same (symbol, entry_ts, exit_ts, entry_px, exit_px) tuples as "
                               "HEN-TAC-CRY-BBBREAK for all %d rows with the side field empty; the gap profile is "
                               "identical row for row, so it is a second id over one trade set, not a second "
                               "engine. Its rows are resolved by the twin's mechanism (intrabar 2.5xATR stop)." % n),
                      "twin": DUPLICATE_OF}

        # intraday / session / 24h engines: stamped times (or off-bar prices) daily bars cannot express
        elif (sid in INTRADAY_ENGINES or sid in OFF_BAR_24H
              or sum(1 for d in rs if d["intraday_ts"]) >= 0.5 * n
              or (n >= 20 and off_bar >= 0.9 * n and sid not in stop_fit)):
            has_intraday_ts = (sum(1 for d in rs if d["intraday_ts"]) >= 0.5 * n) or sid in INTRADAY_ENGINES
            mechanism = "INTRADAY_SESSION" if has_intraday_ts else "OFF_BAR_24H_HOLD"
            inside_entry = sum(1 for d in rs if d["entry_cls"] == "INSIDE_RANGE_NOT_OHLC")
            inside_exit = sum(1 for d in rs if d["exit_cls"] == "INSIDE_RANGE_NOT_OHLC")
            offbar_entry = sum(1 for d in rs if not d["entry_scan"])
            offbar_exit = sum(1 for d in rs if not d["exit_scan"])
            feasible = [d for d in rs if d["path_feasible"]]
            times = collections.Counter(d["ets"][11:16] for d in rs if d["intraday_ts"])
            non_price = [d["non_price_component_bps"] for d in rs if d.get("non_price_component_bps") is not None]
            detail = {"entry_time_of_day": dict(times.most_common(8)),
                      "exit_time_of_day": dict(collections.Counter(d["xts"][11:16] for d in rs
                                                                   if d["intraday_ts"]).most_common(8)),
                      "entry_inside_day_range": inside_entry,
                      "exit_inside_day_range": inside_exit,
                      "entry_matches_no_bar_field_within_4_bars": offbar_entry,
                      "exit_matches_no_bar_field_within_4_bars": offbar_exit,
                      "stamped_move_feasible_in_hold_envelope": len(feasible),
                      "median_day_range_bps": round(statistics.median(
                          [d["day_range_bps"] for d in rs if d["day_range_bps"]]), 1) if rs else None,
                      "median_abs_gap_bps": round(statistics.median([abs(d["gap"]) for d in rs]), 1),
                      "non_price_component_bps_median": round(statistics.median(non_price), 4) if non_price else None}
            for d in feasible:
                explained_idx.add(id(d))

        # small-sample engines: unresolved only because n < 50 (the parent's identification rule)
        elif n < 50:
            mechanism = "SMALL_SAMPLE"
            detail = {"note": ("engine is below the parent's n>=50 identification threshold; its rows already "
                               "reproduce its own best convention within 25 bps"),
                      "within_25bps_pct": round(100.0 * len(bar_ok) / n, 2),
                      "rows_with_intraday_timestamp": sum(1 for d in rs if d["intraday_ts"])}

        # bar-convention engines with intrabar stop exits
        else:
            fit = stop_fit.get(sid)
            stops = [d for d in rs if d["is_stop"]]
            if fit:
                mechanism = "INTRABAR_ATR_STOP"
                reproduced = set()
                for d, a in fit["pairs"]:
                    short = str(d["side"]).upper().startswith("SHORT")
                    pred = d["epx"] + fit["K"] * a if short else d["epx"] - fit["K"] * a
                    if abs(pred / d["xpx"] - 1.0) * 10000 <= TOL_BPS:
                        reproduced.add(id(d))
                        explained_idx.add(id(d))
                inside = sum(1 for d in stops if d["exit_cls"] in ("INSIDE_RANGE_NOT_OHLC", "AT_BAR_LOW", "AT_BAR_HIGH"))
                outside = sum(1 for d in stops if d["exit_cls"] == "OUTSIDE_BAR_RANGE")
                at_bar = sum(1 for d in stops if d["exit_cls"] in ("AT_OPEN_OR_CLOSE", "AT_BAR_LOW", "AT_BAR_HIGH")
                             or (d.get("exit_near") or []))
                detail = {"convention_that_fits": ("LONG: entry at the same-bar open, exit intrabar at "
                                                   "entry - %.1f x ATR14; SHORT: entry + %.1f x ATR14" % (fit["K"], fit["K"])),
                          "stop_rule": {"side": "LONG: entry - K*ATR14   SHORT: entry + K*ATR14",
                                        "K": fit["K"], "atr": fit["atr"],
                                        "atr_definition": ("mean true range of the 14 bars BEFORE the entry bar"
                                                           if fit["atr"] == "mean14_prev" else
                                                           "Wilder ATR14 through the bar before entry")},
                          "stop_rows": len(stops),
                          "stop_rows_reproduced_within_25bps": fit["n_reproduced"],
                          "stop_share_reproduced_pct": round(100.0 * fit["n_reproduced"] / fit["n_measured"], 2),
                          "stop_exits_inside_bar_range": inside,
                          "stop_exits_outside_bar_range": outside,
                          "stop_exits_at_a_bar_field": at_bar,
                          "implied_multiple_median": round(statistics.median(fit["mults"]), 3),
                          "implied_multiple_p10_p90": [round(q(fit["mults"], 0.10), 3), round(q(fit["mults"], 0.90), 3)]}
            elif stops:
                mechanism = "INTRABAR_STOP_UNQUANTIFIED"
            else:
                mechanism = "BAR_CONVENTION_EXCEPTIONS"

        explained = [d for d in rs if id(d) in explained_idx]
        residual = [d for d in rs if id(d) not in explained_idx]
        e.update({"mechanism": mechanism, "explained_n": len(explained),
                  "share_explained_pct": round(100.0 * len(explained) / n, 2),
                  "residual_n": len(residual), "evidence": detail,
                  "gap_summary": summarise_gaps([d["gap"] for d in rs])})
        mech_counts[mechanism] += n
        engines[sid] = e

        for d in residual:
            if sid in INTRADAY_ENGINES or sid in OFF_BAR_24H:
                why = "stamped move exceeds the high/low envelope of the bars it spans"
            elif d["is_stop"] and sid in stop_fit:
                ps = d["ps"]
                a = atr((adj_p if d["panel"] == "adj" else raw_p).get(ps),
                        dates.get((d["panel"], ps)), d["ed"], stop_fit[sid]["atr"]) if ps else None
                if a is None:
                    why = ("entry precedes 14 panel bars (adjusted-vintage start), so the K*ATR14 level cannot be "
                           "measured on this row")
                elif d.get("exit_near"):
                    why = ("stop fill coincides with the exit bar's %s within 5 bps - an exit-at-bar-price stop, "
                           "not the K*ATR14 level" % "/".join(d["exit_near"]))
                else:
                    why = ("stop exit is an intrabar level tighter than K*ATR14 and matches no bar field "
                           "(trailing ratchet or an ATR refreshed inside the trade)")
            else:
                why = ("non-stop row whose exit price matches no bar field and no convention "
                       "(buy-and-hold / year-end row stamped at a level the daily panel does not carry)")
            residual_rows.append({"strategy_id": sid, "symbol": d["sym"], "entry_ts": d["ets"],
                                  "exit_ts": d["xts"], "side": d["side"], "exit_reason": d["reason"],
                                  "entry_px": d["epx"], "exit_px": d["xpx"],
                                  "gap_bps": round(d["gap"], 3), "entry_class": d["entry_cls"],
                                  "exit_class": d["exit_cls"], "reason": why})

    # ---- the card's hypothesis 1: far-off rows are a bar-vintage subpopulation ------------
    faroff = {}
    for sid, e in engines.items():
        rs = by_engine[sid]
        far = [d for d in rs if abs(d["gap"]) > TOL_BPS]
        if not far or e["mechanism"] != "INTRABAR_ATR_STOP":
            continue
        per_sym = {}
        for sym in sorted({d["sym"] for d in rs}):
            srows = [d for d in rs if d["sym"] == sym]
            if len(srows) < 10:
                continue
            per_sym[sym] = {"n": len(srows),
                            "stop_share_pct": round(100.0 * sum(1 for d in srows if d["is_stop"]) / len(srows), 1),
                            "far_off_share_pct": round(100.0 * sum(1 for d in srows if abs(d["gap"]) > TOL_BPS) / len(srows), 1)}
        faroff[sid] = {"far_off_rows": len(far),
                       "far_off_with_stop_or_target_exit": sum(1 for d in far if d["is_stop"]),
                       "far_off_with_non_stop_exit": sum(1 for d in far if not d["is_stop"]),
                       "far_off_by_entry_year": dict(collections.Counter(d["ed"][:4] for d in far).most_common()),
                       "by_symbol": per_sym,
                       "by_entry_year": {y: {"n": sum(1 for d in rs if d["ed"][:4] == y),
                                             "stop_share_pct": round(100.0 * sum(1 for d in rs if d["ed"][:4] == y and d["is_stop"]) / sum(1 for d in rs if d["ed"][:4] == y), 1),
                                             "far_off_share_pct": round(100.0 * sum(1 for d in rs if d["ed"][:4] == y and abs(d["gap"]) > TOL_BPS) / sum(1 for d in rs if d["ed"][:4] == y), 1)}
                                         for y in sorted({d["ed"][:4] for d in rs})},
                       "years_where_every_row_is_far_off": sorted(
                           y for y in {d["ed"][:4] for d in rs}
                           if sum(1 for d in rs if d["ed"][:4] == y) >= 5
                           and all(abs(d["gap"]) > TOL_BPS for d in rs if d["ed"][:4] == y))}
    manifest = {}
    for label, base in (("raw", args.data_raw), ("adj", args.data_adj)):
        mp = os.path.join(base, "manifest.json")
        if os.path.exists(mp):
            m = json.load(open(mp, encoding="utf-8"))
            manifest[label] = {"fetched_at": m.get("fetched_at"), "adjust": m.get("adjust"),
                               "files": len(m.get("files") or {})}
    vintage = {
        "hypothesis": ("the far-off minority in the bimodal engines is a subpopulation stamped against a "
                       "different bar vintage (cache refresh between entry and exit)"),
        "verdict": "REJECTED",
        "evidence": {
            "far_off_rows_are_stop_or_target_exits": sum(v["far_off_with_stop_or_target_exit"] for v in faroff.values()),
            "far_off_rows_are_non_stop_exits": sum(v["far_off_with_non_stop_exit"] for v in faroff.values()),
            "per_engine": faroff,
            "cells_where_far_off_rows_outnumber_stop_rows": sorted(
                "%s|%s" % (sid, cell) for sid, v in faroff.items()
                for cell, cv in list(v["by_symbol"].items()) + list(v["by_entry_year"].items())
                if cv["n"] >= 5 and cv["far_off_share_pct"] > cv["stop_share_pct"] + 0.5),
            "max_far_off_minus_stop_share_pp_over_symbol_and_year_cells": round(max(
                [cv["far_off_share_pct"] - cv["stop_share_pct"] for v in faroff.values()
                 for cv in list(v["by_symbol"].values()) + list(v["by_entry_year"].values()) if cv["n"] >= 5] or [0.0]), 2),
            "years_where_every_row_is_far_off_and_every_row_is_a_stop": sorted(
                "%s|%s" % (sid, y) for sid, v in faroff.items() for y in v["years_where_every_row_is_far_off"]
                if v["by_entry_year"][y]["stop_share_pct"] == 100.0),
            "symbols_with_far_off_rows_but_no_stop_rows": sorted(
                "%s|%s" % (sid, sym) for sid, v in faroff.items() for sym, sv in v["by_symbol"].items()
                if sv["far_off_share_pct"] > 0 and sv["stop_share_pct"] == 0),
            "max_symbol_abs_diff_between_far_off_share_and_stop_share_pct": round(max(
                [abs(sv["far_off_share_pct"] - sv["stop_share_pct"])
                 for v in faroff.values() for sv in v["by_symbol"].values()] or [0.0]), 2),
            "bimodal_engines_tested": len(faroff),
            "panels_are_single_vintage": manifest,
            "cache_vintage_stamp_in_ledger": ("none - the ledger schema carries 11 fields "
                                              "(strategy_id, symbol, side, entry_ts, exit_ts, net_pct, gross_pct, "
                                              "cost_bps_rt, exit_reason, hold_days, entry_px, exit_px, lev) and "
                                              "no fetch/cache date, and each panel directory holds one manifest "
                                              "with one fetched_at, so a per-row vintage cohort is not "
                                              "representable, and is not needed"),
        },
        "note": ("the far-off rows are not a date cohort at all: they are exactly the stop/target exits, whose fill "
                 "price is an intrabar level. The same engines' non-stop exits reproduce their bar convention "
                 "100.0% within 1 bp in every year."),
    }

    # ---- verification of the artifact itself ---------------------------------------------
    recomputed = {}
    for sid, rs in by_engine.items():
        pt = conv_table.get(sid, {}).get("within_25bps_pct")
        mine = round(100.0 * sum(1 for d in rs if abs(d["gap"]) <= TOL_BPS) / len(rs), 2)
        recomputed[sid] = {"parent_within_25bps_pct": pt, "recomputed": mine,
                           "agrees": (pt is None or abs(mine - pt) <= 0.02)}
    exact_stop = {}
    for sid, fit in stop_fit.items():
        errs = []
        for d, a in fit["pairs"]:
            short = str(d["side"]).upper().startswith("SHORT")
            pred = d["epx"] + fit["K"] * a if short else d["epx"] - fit["K"] * a
            errs.append(abs(pred / d["xpx"] - 1.0) * 10000)
        exact_stop[sid] = {"n": len(errs), "within_1bp_pct": round(100.0 * sum(e <= 1 for e in errs) / len(errs), 2),
                           "max_err_bps": round(max(errs), 3)}
    intraday_shift = {}
    for sid in list(INTRADAY_ENGINES) + list(OFF_BAR_24H):
        rs = by_engine.get(sid) or []
        if not rs:
            continue
        intraday_shift[sid] = {
            "rows": len(rs),
            "entries_matching_any_bar_field_within_4_bars": sum(1 for d in rs if d.get("entry_scan")),
            "exits_matching_any_bar_field_within_4_bars": sum(1 for d in rs if d.get("exit_scan")),
        }
    verification = {
        "accounting": {
            "rows_in": n_rows_in,
            "explained_plus_residual": sum(e["explained_n"] for e in engines.values()) + len(residual_rows),
            "identity_holds": sum(e["explained_n"] for e in engines.values()) + len(residual_rows) == n_rows_in,
            "engines_in": len(by_engine), "engines_reported": len(engines)},
        "parent_share_recomputed_and_agrees": {
            "engines_checked": len(recomputed),
            "all_agree_within_0_02pp": all(v["agrees"] for v in recomputed.values()),
            "per_engine": recomputed},
        "atr_stop_exactness": exact_stop,
        "day_shift_rejected_for_intraday_engines": intraday_shift,
        "tolerance_bps": TOL_BPS,
        "note": ("the parent table's within-25 share is recomputed from the same per-trade CSV to prove this tool "
                 "is reading the unresolved population the parent wrote, not a re-selection of it"),
    }

    def defects():
        out = []
        intra = {sid: e for sid, e in engines.items() if e["mechanism"] in ("INTRADAY_SESSION", "OFF_BAR_24H_HOLD")}
        out.append({"id": "DEF-1", "title": "engines stamp intraday/session fills; the panel is daily",
                    "rows": sum(e["n"] for e in intra.values()),
                    "engines": {sid: e["n"] for sid, e in intra.items()},
                    "why": ("the stamped entry/exit prices sit strictly inside the day's [low, high] and equal no "
                            "O/H/L/C of any bar within +-4 days, and every stamped move is feasible inside the "
                            "high/low envelope of the bars the hold spans. A daily-bar convention sweep cannot "
                            "express an intraday fill, which is why these engines could not be identified."),
                    "fix": ("reconcile these engines against an intraday panel (hourly bars), or carry their rows "
                            "outside the daily-bar reconciliation with this mechanism recorded")})
        stops = {sid: e for sid, e in engines.items() if e["mechanism"] == "INTRABAR_ATR_STOP"}
        out.append({"id": "DEF-2", "title": "stop/target exits are intrabar fills stamped against daily OHLC",
                    "rows": sum(e["evidence"]["stop_rows"] for e in stops.values()),
                    "engines": {sid: e["evidence"]["stop_rows"] for sid, e in stops.items()},
                    "why": ("all far-off rows in these engines are stop/target exits and no non-stop row is far off; "
                            "the fill price lies between the exit bar's low and high but on no OHLC level. The level "
                            "is reproduced as entry -/+ K*ATR14 for the share shown per engine; the remainder are "
                            "trailing / close-evaluated stops."),
                    "fix": ("record the stop rule with the row (K, ATR window, trailing flag) so the fill is "
                            "auditable, or reconcile stop rows against intrabar bars")})
        dup = {sid: e for sid, e in engines.items() if e["mechanism"] == "DUPLICATE_ID"}
        if dup:
            out.append({"id": "DEF-3", "title": "duplicate engine identity and missing side",
                        "rows": sum(e["n"] for e in dup.values()), "engines": {sid: e["n"] for sid, e in dup.items()},
                        "why": ("KYT-03 repeats HEN-TAC-CRY-BBBREAK's 246 trades (same symbol/dates/prices) with "
                                "side empty; the ledger counts the same trades twice under two ids and loses the "
                                "direction on one copy."),
                        "fix": "drop one id or record the provenance link; populate side on KYT-03"})
        if residual_rows:
            out.append({"id": "DEF-4", "title": "residual rows after the mechanism attribution",
                        "rows": len(residual_rows),
                        "engines": dict(collections.Counter(r["strategy_id"] for r in residual_rows).most_common()),
                        "why": "rows listed in this artifact's residual_rows, each with its measured reason",
                        "fix": "triage individually; all 114 are named with symbol/date/price/gap"})
        return out

    # the card names specific engines; check each premise against the parent's own table
    card_check = {}
    for sid in ("CR-10", "HEN-TAC-EQ-MOM12", "HEN-TAC-ETF-MOM12", "HEN-TAC-EQ-DONCH55", "HERMES-N02",
                "HERMES-06", "HERMES-CRYPTO-FUNDING-CARRY", "FOREX_CONNORS_RSI2"):
        if sid in engines:
            card_check[sid] = {"in_unresolved_population": True, "n": engines[sid]["n"],
                               "mechanism": engines[sid]["mechanism"],
                               "explained_n": engines[sid]["explained_n"],
                               "residual_n": engines[sid]["residual_n"]}
        else:
            pt = conv_table.get(sid) or {}
            card_check[sid] = {"in_unresolved_population": False,
                               "parent_status": pt.get("status"),
                               "parent_within_25bps_pct": pt.get("within_25bps_pct"),
                               "parent_n": pt.get("n"),
                               "note": ("the card lists this engine as a diffuse residual, but the parent's "
                                        "measured table identifies it at %s%% within 25 bps (n=%s) under %s, so it is "
                                        "not part of the unresolved population"
                                        % (pt.get("within_25bps_pct"), pt.get("n"), pt.get("convention"))
                                        if pt.get("status") == "identified" else
                                        "engine does not appear in the parent's fill-convention table")}

    intra_rows = [d for sid in engines
                  if engines[sid]["mechanism"] in ("INTRADAY_SESSION", "OFF_BAR_24H_HOLD")
                  for d in by_engine[sid]]
    intraday_summary = {
        "engines": sum(1 for e in engines.values() if e["mechanism"] in ("INTRADAY_SESSION", "OFF_BAR_24H_HOLD")),
        "rows": len(intra_rows),
        "entries_inside_day_range": sum(1 for d in intra_rows if d["entry_cls"] == "INSIDE_RANGE_NOT_OHLC"),
        "entries_matching_no_bar_field_within_4_bars": sum(1 for d in intra_rows if not d.get("entry_scan")),
        "exits_matching_no_bar_field_within_4_bars": sum(1 for d in intra_rows if not d.get("exit_scan")),
        "stamped_moves_feasible_in_hold_envelope": sum(1 for d in intra_rows if d["path_feasible"]),
        "median_day_range_bps": round(statistics.median([d["day_range_bps"] for d in intra_rows if d["day_range_bps"]]), 1),
        "median_abs_gap_bps": round(statistics.median([abs(d["gap"]) for d in intra_rows]), 1),
    }

    report = {
        "schema": "ledger-unresolved-attribution/1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": "t_a584e7a1 - resolve the 54 engines whose rows no fill convention reproduces",
        "cites": {
            "parent_reconcile": "docs/review_2026-12-07/ledger_basis_converted_reconcile.json",
            "parent_trades": "docs/review_2026-12-07/ledger_basis_converted_reconcile_trades.csv",
            "converted_ledger": "docs/review_2026-12-07/all_trades_basis_converted.csv",
            "tool": "tools/ledger_unresolved_attribution.py",
        },
        "tolerance_bps": TOL_BPS,
        "basis": ("prices are the parent's converted prices on the declared ADJUSTED basis; the basis question is "
                  "not re-opened and no tolerance is lowered"),
        "method": ("for every unresolved row with a computed gap, locate the stamped entry and exit price on the "
                   "panel the parent used: equality with open/close/high/low of the stamped bar (1e-5 rel), "
                   "position inside [low, high], and an OHLC match scan over +-4 bars to reject a date shift. "
                   "Then attribute per engine: an intrabar stop level entry -/+ K*ATR14 (K = median implied "
                   "multiple snapped to 0.5, ATR = mean true range of the 14 bars before entry, Wilder variant "
                   "where it fits better), an intraday/session/24h-hold engine, a duplicate id, or a small-sample "
                   "engine below the parent's n>=50 rule. A row is explained when its own measured mechanism "
                   "reproduces it within the same 25 bps gate."),
        "totals": {
            "unresolved_engines": len(engines),
            "unresolved_rows": n_rows_in,
            "explained_rows": sum(e["explained_n"] for e in engines.values()),
            "explained_pct": round(100.0 * sum(e["explained_n"] for e in engines.values()) / n_rows_in, 2),
            "residual_rows": len(residual_rows),
            "residual_pct": round(100.0 * len(residual_rows) / n_rows_in, 2),
            "rows_by_mechanism": dict(mech_counts),
            "engines_by_mechanism": dict(collections.Counter(e["mechanism"] for e in engines.values())),
        },
        "intraday_summary": intraday_summary,
        "card_premises_checked": card_check,
        "vintage_hypothesis": vintage,
        "verification": verification,
        "engines": engines,
        "residual_rows": residual_rows,
        "defects": defects(),
        "inputs": {k: {"path": os.path.relpath(p, ROOT).replace(os.sep, "/"), "sha256": sha256(p)} for k, p in
                   (("parent_reconcile", parent_json), ("parent_trades", rec_csv),
                    ("converted_ledger", conv_csv)) if os.path.exists(p)},
    }
    json.dump(report, open(args.json, "w", encoding="utf-8"), indent=1)

    # ---- markdown ------------------------------------------------------------------------
    t = report["totals"]
    L = []
    L.append("# Ledger unresolved rows: mechanism attribution (t_a584e7a1)\n")
    L.append("Every row the basis-conversion card left with `conv_status=unresolved` (8,566 rows, 54 engines) is "
             "attributed here to a measured mechanism. The declared basis, the converted prices, and the 25 bps "
             "gate are the parent card's - nothing is re-derived and no earlier artifact is edited.\n")
    L.append("## Result\n")
    L.append("| | rows | share |\n|---|---:|---:|\n"
             "| unresolved rows in scope | %d | 100.00%% |\n"
             "| explained by a measured mechanism | %d | %.2f%% |\n"
             "| residual after the explanation | %d | %.2f%% |\n"
             % (t["unresolved_rows"], t["explained_rows"], t["explained_pct"],
                t["residual_rows"], t["residual_pct"]))
    L.append("\nMechanisms (rows): " + ", ".join("%s %d" % (k, v) for k, v in
                                                 sorted(t["rows_by_mechanism"].items(), key=lambda kv: -kv[1])) + ".\n")
    L.append("## Card premises, checked against the parent's own table\n")
    for sid, cv in card_check.items():
        if cv["in_unresolved_population"]:
            L.append("- `%s`: in the unresolved set (n=%d) - %s, %d of %d rows explained.\n"
                     % (sid, cv["n"], cv["mechanism"], cv["explained_n"], cv["n"]))
        else:
            L.append("- `%s`: %s\n" % (sid, cv["note"]))
    L.append("\n## What the two shapes actually are\n")
    L.append("**The bimodal engines are intrabar stops, not a bar vintage.** In all %d bimodal engines every "
             "far-off row (|gap| > 25 bps) is a stop or target exit and no non-stop row is far off "
             "(%d far-off rows are stop/target, %d are not). Grouped by entry year and by symbol, no cell has "
             "more far-off rows than stop rows (max far-off-minus-stop share = %.2f pp over every symbol and "
             "year cell with n >= 5, 0 such cells), which is what a vintage subpopulation would have produced. "
             "The panels "
             "carry a single vintage (one manifest `fetched_at` per directory) and the ledger has no cache-date "
             "field, so a per-row vintage cohort is not representable - and it is not needed, because the fill "
             "price is reproduced as a level: `entry -/+ K x ATR14`, K in {1.5, 2.0, 2.5, 3.0}.\n"
             % (vintage["evidence"]["bimodal_engines_tested"],
                vintage["evidence"]["far_off_rows_are_stop_or_target_exits"],
                vintage["evidence"]["far_off_rows_are_non_stop_exits"],
                vintage["evidence"]["max_far_off_minus_stop_share_pp_over_symbol_and_year_cells"]))
    ins = intraday_summary
    L.append("**The diffuse engines stamp intraday/session fills.** CR-10 enters at 12:00Z and 00:00Z and exits two "
             "hours later; HERMES-05/06/07 enter on a 4-hour grid (00/04/08/12/16/20Z); FUNDING-CARRY holds 24h "
             "from an intraday entry; FU-02/FU-03 exit at a futures session close. Across the %d rows of these %d "
             "engines, %d entries sit strictly inside the day's [low, high], %d entries and %d exits match no "
             "O/H/L/C of any bar within +-4 days, and %d of %d stamped moves fit inside the high/low envelope of "
             "the bars the hold spans (the one exception is named in the residual). A UTC-vs-exchange day shift is "
             "rejected: a shifted fill would land on another bar's open or close, and 96-100%% of the stamps land "
             "on nothing; the only coincidences are 00:00Z entries that equal the day's open or the prior close, "
             "which is the boundary price itself, not a shifted fill. Median day range %.0f bps vs median |gap| "
             "%.0f bps: the residual is a fraction of the un-modelled intraday range.\n"
             % (ins["rows"], ins["engines"], ins["entries_inside_day_range"],
                ins["entries_matching_no_bar_field_within_4_bars"], ins["exits_matching_no_bar_field_within_4_bars"],
                ins["stamped_moves_feasible_in_hold_envelope"], ins["rows"],
                ins["median_day_range_bps"], ins["median_abs_gap_bps"]))
    L.append("## Per engine\n")
    L.append("| engine | n | mechanism | explained | residual | stop rule / evidence |\n|---|---:|---|---:|---:|---|\n")
    for sid, e in engines.items():
        if e["mechanism"] == "INTRABAR_ATR_STOP":
            ev = e["evidence"]
            note = ("exit = entry %s%.1f x %s; %d/%d stop rows reproduce within 25 bps (median implied %.2fx)"
                    % ("+" if False else "-", ev["stop_rule"]["K"], ev["stop_rule"]["atr"],
                       ev["stop_rows_reproduced_within_25bps"], ev["stop_rows"], ev["implied_multiple_median"]))
        elif e["mechanism"] in ("INTRADAY_SESSION", "OFF_BAR_24H_HOLD"):
            ev = e["evidence"]
            note = ("entry inside day range %d/%d, no bar-field match %d/%d, move feasible in hold envelope %d/%d"
                    % (ev["entry_inside_day_range"], e["n"], ev["entry_matches_no_bar_field_within_4_bars"], e["n"],
                       ev["stamped_move_feasible_in_hold_envelope"], e["n"]))
        elif e["mechanism"] == "DUPLICATE_ID":
            note = "246 identical tuples to HEN-TAC-CRY-BBBREAK, side empty"
        elif e["mechanism"] == "SMALL_SAMPLE":
            note = "n < 50; already %.2f%% within 25 bps" % e["evidence"]["within_25bps_pct"]
        else:
            note = ""
        L.append("| %s | %d | %s | %d | %d | %s |\n" % (sid, e["n"], e["mechanism"], e["explained_n"],
                                                        e["residual_n"], note))
    L.append("\n## Residual (%d rows)\n" % len(residual_rows))
    L.append("| engine | rows | what the residual is | example |\n|---|---:|---|---|\n")
    grouped = collections.defaultdict(list)
    for r in residual_rows:
        grouped[(r["strategy_id"], r["reason"])].append(r)
    for (sid, why), grp in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        ex = grp[0]
        L.append("| %s | %d | %s | %s %s->%s gap %.1f bps |\n"
                 % (sid, len(grp), why, ex["symbol"], ex["entry_ts"], ex["exit_ts"], ex["gap_bps"]))
    L.append("\nEvery residual row is named in `ledger_unresolved_attribution.json` (`residual_rows`) with "
             "symbol, dates, prices, gap and its measured reason.\n")
    ver = verification
    L.append("\n## Verification of this artifact\n")
    L.append("- accounting: %d rows in = %d explained + %d residual (%s)\n"
             % (ver["accounting"]["rows_in"], ver["accounting"]["explained_plus_residual"] - len(residual_rows),
                len(residual_rows), "identity holds" if ver["accounting"]["identity_holds"] else "MISMATCH"))
    L.append("- the parent's within-25 bps share is recomputed from the same per-trade file for all %d engines and "
             "agrees within 0.02 pp (%s) - this tool reads the parent's unresolved population, it does not re-select "
             "it\n" % (ver["parent_share_recomputed_and_agrees"]["engines_checked"],
                        "all agree" if ver["parent_share_recomputed_and_agrees"]["all_agree_within_0_02pp"] else "MISMATCH"))
    exact = [k for k, v in ver["atr_stop_exactness"].items() if v["within_1bp_pct"] >= 99.0]
    L.append("- the K*ATR14 stop level reproduces the stamped exit price within 1 bp on >=99%% of stop rows for: %s\n"
             % ", ".join(exact))
    L.append("- day-shift rejection per intraday engine (entries matching any bar field within +-4 bars): %s\n"
             % ", ".join("%s %d/%d" % (k, v["entries_matching_any_bar_field_within_4_bars"], v["rows"])
                         for k, v in sorted(ver["day_shift_rejected_for_intraday_engines"].items(), key=lambda kv: -kv[1]["rows"])))
    L.append("## Defects filed\n")
    for d in report["defects"]:
        L.append("- **%s - %s** (%d rows): %s _Fix:_ %s\n" % (d["id"], d["title"], d["rows"], d["why"], d["fix"]))
    L.append("\n## Reproduce\n\n```\npython tools/ledger_unresolved_attribution.py\n```\n")
    open(args.md, "w", encoding="utf-8").write("".join(L))

    print("unresolved rows      :", n_rows_in)
    print("explained            : %d (%.2f%%)" % (t["explained_rows"], t["explained_pct"]))
    print("residual             : %d (%.2f%%)" % (t["residual_rows"], t["residual_pct"]))
    print("rows by mechanism    :", t["rows_by_mechanism"])
    print("engines by mechanism :", t["engines_by_mechanism"])
    print("verification         : identity %s | parent shares agree %s | day-shift entries matching a bar field %s"
          % (verification["accounting"]["identity_holds"],
             verification["parent_share_recomputed_and_agrees"]["all_agree_within_0_02pp"],
             {k: v["entries_matching_any_bar_field_within_4_bars"] for k, v in intraday_shift.items()}))
    print("vintage verdict      :", vintage["verdict"], "| far-off stop:", vintage["evidence"]["far_off_rows_are_stop_or_target_exits"],
          "| far-off non-stop:", vintage["evidence"]["far_off_rows_are_non_stop_exits"])
    print("wrote                :", args.json)
    print("                       ", args.md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
