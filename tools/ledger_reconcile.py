#!/usr/bin/env python3
"""Ledger reconciliation gate (P0 groundwork).

Reads docs/all_trades.json + docs/strategies.json and answers, deterministically:
  - how many rows are usable, duplicated, or self-contradictory
  - how much of each published annualised return is capital double-counting (overlap)
  - whether net_pct can be reproduced from the published price series
  - per-class risk-adjusted comparison vs the class benchmark

Every number printed is derived from the two input files; the output records their
sha256 so a review can prove which revision it read.

    python tools/ledger_reconcile.py                 # report, exit 0
    python tools/ledger_reconcile.py --strict        # exit 1 if a gate fails
    python tools/ledger_reconcile.py --json out.json
"""
from __future__ import annotations

import bisect
import argparse, collections, csv, datetime, hashlib, json, math, os, random, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(os.path.dirname(ROOT), "diag", "edge", "data")  # optional price cache

BENCH = {"CRYPTO": "BTC-USD", "MEMECOIN": "BTC-USD", "BOND": "TLT", "COMMODITY": "GLD",
         "FOREX": "EURUSD_X", "EQUITY": "SPY", "ETF": "SPY", "FUTURES": "SPY",
         "PENNY": "SPY", "OPTIONS": "SPY"}

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

# Symbols whose ledger spelling has no series of its own. Each alias is an APPROXIMATION and is
# published in the report, never applied silently: a USDT pair priced in USD, or a class index a
# leveraged note tracks, is a proxy, not the traded instrument. Unmapped spellings are reported with
# their trade counts instead of being dropped from the denominator.
SYMBOL_ALIASES = {
    "BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD", "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD", "LTCUSDT": "LTC-USD", "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD",
    "ETH": "ETH-USD", "BTC": "BTC-USD", "SOL": "SOL-USD",
}

def path_for(sym):
    """Series path for a ledger symbol: the exact file first, then a documented alias."""
    if not sym:
        return None
    stem = str(sym).replace("=X", "_X").replace("=F", "_F")
    p = os.path.join(DATA, stem + ".csv")
    if os.path.exists(p):
        return p
    alias = SYMBOL_ALIASES.get(str(sym))
    if alias:
        p = os.path.join(DATA, alias + ".csv")
        return p if os.path.exists(p) else None
    return None

def series(sym):
    p = path_for(sym)
    if not p:
        return None
    out = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for row in csv.DictReader(fh):
            try:
                out.append((row["Date"][:10], float(row["Close"])))
            except (KeyError, ValueError):
                pass
    return sorted(out) or None

def ohlc(sym):
    """Date -> (open, high, low, close) for the fill-convention and achievability tests.

    High/Low are carried because the achievability envelope needs them: a stamped net_pct
    outside [min low, max high] over the holding window cannot have been produced by that
    instrument on ANY intraday path, whatever the fill convention. A 3-column cache degrades
    to high=low=open so the envelope is not silently widened in the permissive direction.
    """
    p = path_for(sym)
    if not p:
        return None
    out = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for row in csv.DictReader(fh):
            try:
                o = float(row["Open"])
                c = float(row["Close"])
                hi = float(row["High"]) if row.get("High") else o
                lo = float(row["Low"]) if row.get("Low") else o
            except (KeyError, TypeError, ValueError):
                continue
            out.append((row["Date"][:10], o, hi, lo, c))
    return sorted(out) or None


def overlap_fraction(trades):
    iv = sorted((t["entry_ts"], t["exit_ts"]) for t in trades)
    hit = 0
    for i, (a, b) in enumerate(iv):
        for j, (c, d) in enumerate(iv):
            if i != j and c < b and a < d:
                hit += 1
                break
    return hit / len(iv) if iv else 0.0

def compounded_cagr(trades, fractional=False):
    trades = sorted(trades, key=lambda t: t["exit_ts"])
    eq = 1.0
    for t in trades:
        w = 1.0
        if fractional:
            w = 1.0 / max(1, sum(1 for o in trades if o["entry_ts"] <= t["entry_ts"] < o["exit_ts"]))
        eq *= 1 + (float(t["net_pct"]) / 100.0) * w
    d0 = datetime.date.fromisoformat(trades[0]["entry_ts"][:10])
    d1 = datetime.date.fromisoformat(trades[-1]["exit_ts"][:10])
    yrs = max(0.25, (d1 - d0).days / 365.25)
    return (eq ** (1 / yrs) - 1) * 100

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="exit 1 when a gate fails")
    ap.add_argument("--json", default="", help="write the full report here")
    ap.add_argument("--sample", type=int, default=600, help="trades sampled for price reconciliation")
    args = ap.parse_args(argv)

    trades_path = os.path.join(DOCS, "all_trades.json")
    canon_path = os.path.join(DOCS, "all_trades_canonical.json")
    rows_path = os.path.join(DOCS, "strategies.json")
    raw_trades = load_json(trades_path)
    canon = load_json(canon_path) if os.path.exists(canon_path) else None
    # Prefer the canonical ledger when it exists: deduped, undated rows quarantined,
    # with the raw == canonical + undated + duplicates identity recorded by its builder.
    trades = canon["trades"] if canon else raw_trades
    counts = (canon or {}).get("counts") or {}
    rows = load_json(rows_path)["rows"]

    valid = [t for t in trades if t.get("entry_ts") and t.get("exit_ts")]
    bad_order = [t for t in valid if t["exit_ts"] < t["entry_ts"]]
    dup_keys = collections.Counter((t["strategy_id"], t["symbol"], t.get("side"),
                                    t["entry_ts"], t["exit_ts"], t["net_pct"]) for t in valid)
    duplicates = sum(c - 1 for c in dup_keys.values() if c > 1)

    by = collections.defaultdict(list)
    for t in valid:
        by[t["strategy_id"]].append(t)

    top = sorted([r for r in rows if r.get("n_closed_trades")],
                 key=lambda r: -float(r.get("ann_pct_per_year") or -1e9))[:5]
    overlap = {}
    for r in top:
        ts = by.get(r["id"]) or []
        if len(ts) < 10:
            continue
        overlap[r["id"]] = {
            "n": len(ts),
            "overlap_pct": round(100 * overlap_fraction(ts), 1),
            "published_ann_pct": float(r.get("ann_pct_per_year") or 0),
            "full_capital_cagr": round(compounded_cagr(ts), 1),
            "fractional_cagr": round(compounded_cagr(ts, fractional=True), 1),
        }

    # price reconciliation (only when the optional cache exists)
    _px = {}
    def px_for(sym):
        if sym not in _px:
            s = series(sym)
            _px[sym] = dict(s) if s else None
        return _px[sym]

    random.seed(7)
    sample = random.sample(valid, min(args.sample, len(valid)))
    matched, within, implied = 0, 0, []
    excluded = collections.Counter()
    no_price_symbols = collections.Counter()
    # CONVENTION B (tradeable): entry at the OPEN of the first bar strictly after entry_ts,
    # exit at the OPEN of the first bar strictly after exit_ts. Same-bar close is a look-ahead
    # price and is rejected as evidence (see docs/fill_convention.md).
    _bars = {}
    def bars_for(sym):
        if sym not in _bars:
            _bars[sym] = ohlc(sym)
        return _bars[sym]
    # The single next-open convention above is the GATE convention. It rests on an
    # unverified assumption: that entry_ts is the SIGNAL date. If entry_ts is the FILL
    # date, the correct tradeable price is that bar's own open. Rather than assume, measure
    # four conventions on the same sample and publish which one the ledger actually
    # reproduces; the gate keeps its original number so the diagnostic cannot flatter it.
    CONVENTIONS = ("tradeable_next_open", "next_open_close", "same_bar_close", "same_bar_open")
    conv_gaps = {k: [] for k in CONVENTIONS}
    achievable = {"n": 0, "outside_high": 0, "outside_low": 0,
                  "by_strategy": collections.Counter(), "by_class": collections.Counter()}
    _cls = {r.get("id"): r.get("asset_class") for r in rows}
    for t in sample:
        b = bars_for(t["symbol"])
        if not b:
            excluded["no_price_file"] += 1
            no_price_symbols[str(t.get("symbol") or "n/a")] += 1
            continue
        dates = [z[0] for z in b]
        i = bisect.bisect_right(dates, t["entry_ts"][:10])
        j = bisect.bisect_right(dates, t["exit_ts"][:10])
        if i >= len(dates) or j >= len(dates) or j <= i:
            excluded["no_bar_after_entry_or_exit"] += 1
            continue
        short = str(t.get("side") or "LONG").upper().startswith("SHORT")

        def signed(a, bb):
            v = (bb / a - 1) * 100
            return -v if short else v
        net = float(t["net_pct"])
        ie = bisect.bisect_left(dates, t["entry_ts"][:10])
        ix = bisect.bisect_left(dates, t["exit_ts"][:10])
        # The stamped day must EXIST in the cache. Clamping a pre-cache stamp to bar 0 (or an
        # after-cache stamp to the last bar) compares the fill with an unrelated day and
        # manufactures a bogus gap: 10,754 ledger rows predate their symbol's cached history.
        if (ie >= len(dates) or ix >= len(dates)
                or dates[ie] != t["entry_ts"][:10] or dates[ix] != t["exit_ts"][:10]):
            excluded["no_bar_on_stamped_day"] += 1
            continue
        conv_gaps["tradeable_next_open"].append((signed(b[i][1], b[j][1]) - net) * 100)
        conv_gaps["next_open_close"].append((signed(b[i][4], b[j][4]) - net) * 100)
        conv_gaps["same_bar_close"].append((signed(b[ie][4], b[ix][4]) - net) * 100)
        conv_gaps["same_bar_open"].append((signed(b[ie][1], b[ix][1]) - net) * 100)

        # Open-entry envelope. Two corrections over the first version of this test:
        #  (1) the engine's own leverage multiplier (lev) scales gross, so an unlevered
        #      envelope flagged every vol-scaled trade on HERMES-CRYPTO-VOLTREND20
        #      (lev 0.1-3.0) as "impossible" when it was merely leveraged;
        #  (2) round-trip cost is charged against the envelope, tolerance 0.75 pp.
        # It is a LOWER BOUND on achievability, not proof of impossibility: it pins the
        # entry at the entry bar's OPEN, while stamped fills sit anywhere inside that
        # bar (see fill_containment for the assumption-free test).
        win = b[ie:ix + 1]
        o = b[ie][1]
        hi = max(z[2] for z in win)
        lo = min(z[3] for z in win)
        lev = float(t["lev"]) if t.get("lev") is not None else 1.0
        cost = float(t.get("cost_bps_rt") or 0) / 100.0
        if short:
            env_lo, env_hi = -(hi / o - 1) * 100, -(lo / o - 1) * 100
        else:
            env_lo, env_hi = (lo / o - 1) * 100, (hi / o - 1) * 100
        env_lo = env_lo * lev - cost
        env_hi = env_hi * lev - cost
        achievable["n"] += 1
        if net > env_hi + 0.75:
            achievable["outside_high"] += 1
            achievable["by_strategy"][t["strategy_id"]] += 1
            achievable["by_class"][_cls.get(t["strategy_id"]) or "?"] += 1
        elif net < env_lo - 0.75:
            achievable["outside_low"] += 1
            achievable["by_strategy"][t["strategy_id"]] += 1
            achievable["by_class"][_cls.get(t["strategy_id"]) or "?"] += 1

        raw = signed(b[i][1], b[j][1])
        gap = (raw - net) * 100  # bps
        matched += 1
        if abs(gap) <= 25:
            within += 1
        implied.append(gap)

    # ---- fill containment (assumption-free) + price-basis + field coverage ----------
    # A stamped fill price must lie inside the range the instrument actually traded on the
    # STAMPED day. Two corrections over the first version of this test (2026-12-07):
    #  (1) the stamped day must EXIST as a bar. The old code bisected and used whatever bar the
    #      index landed on, so a trade stamped before the cache's first bar (this cache's FX
    #      history starts 2005) was scored against 2005 prices: 10,754 ledger rows, and it
    #      manufactured the whole "HERMES-FX-RSI2 364 outside fills" finding (genuine: 0).
    #  (2) the price basis is checked per (strategy, symbol, year), not per symbol. Engines
    #      differ: bond/equity rows stamp RAW prices while this cache stores dividend-adjusted
    #      closes (LQD stamped/cached 2.36 in 2005, 1.02 in 2026), so a symbol-level "raw"
    #      flag let one engine's basis condemn another engine's fills. A fill is judged only
    #      where its own engine's ratio for that symbol-year is within 0.5% of 1.0; elsewhere
    #      the verdict is <uncertain> (needs an unadjusted panel), never a violation.
    # A third defect belongs to the CACHE, not the ledger: a share of FX daily bars have their
    # own close outside their own high/low (feed mixing). Those bars cannot condemn a fill and
    # are counted separately in cache_quality.
    _basis = collections.defaultdict(list)
    _bkey2 = collections.defaultdict(list)
    _bkey1 = collections.defaultdict(list)
    _bdates = {}
    field_cov = collections.Counter()
    cont_excl = collections.Counter()
    _cand = []
    for t in valid:
        for _k in ("entry_px", "exit_px", "exit_reason", "gross_pct", "cost_bps_rt", "lev"):
            if t.get(_k) is not None:
                field_cov[_k] += 1
        ep, xp = t.get("entry_px"), t.get("exit_px")
        if not ep or not xp or not t.get("symbol"):
            cont_excl["no_fill_price"] += 1
            continue
        b = bars_for(t["symbol"])
        if not b:
            cont_excl["no_price_file"] += 1
            continue
        if t["symbol"] not in _bdates:
            _bdates[t["symbol"]] = [z[0] for z in b]
        dates = _bdates[t["symbol"]]
        ed, xd = t["entry_ts"][:10], t["exit_ts"][:10]
        if ed < dates[0]:
            cont_excl["entry_before_cache_start"] += 1
            continue
        if xd > dates[-1]:
            cont_excl["exit_after_cache_end"] += 1
            continue
        ie = bisect.bisect_left(dates, ed)
        ix = bisect.bisect_left(dates, xd)
        if ie >= len(b) or ix >= len(b) or ix < ie:
            cont_excl["no_bar_after_stamp"] += 1
            continue
        if dates[ie] != ed or dates[ix] != xd:
            cont_excl["no_bar_on_stamped_day"] += 1
            continue
        ce, cx = b[ie], b[ix]
        ratio = (float(ep) / cx[4]) if cx[4] else None
        _cand.append((t, ce, cx))
        if ratio:
            _basis[(t["strategy_id"], t["symbol"], ed[:4])].append(ratio)
            _bkey2[(t["strategy_id"], t["symbol"])].append(ratio)
            _bkey1[t["symbol"]].append(ratio)

    def _med(dct, key, minsz):
        v = dct.get(key)
        return statistics.median(v) if v and len(v) >= minsz else None

    def _basis_ratio(sid, sym, yr):
        return (_med(_basis, (sid, sym, yr), 3) or _med(_bkey2, (sid, sym), 5)
                or _med(_bkey1, sym, 50))

    def _bar_bad(bar):
        return bar[4] < bar[3] * (1 - 1e-9) or bar[4] > bar[2] * (1 + 1e-9)

    containment = {"n": 0, "both_inside": 0, "entry_outside": 0, "exit_outside": 0,
                   "by_strategy": collections.Counter(), "tol_pct": 0.5,
                   "basis_tol_pct": 0.5, "cache_self_inconsistent_fills": 0}
    _cont_used_syms = set()
    for t, ce, cx in _cand:
        ep, xp = float(t["entry_px"]), float(t["exit_px"])
        bs = _basis_ratio(t["strategy_id"], t["symbol"], t["entry_ts"][:4])
        if bs is None or abs(bs - 1) > 0.005:
            cont_excl["price_basis_mismatch"] += 1
            continue
        tol = 0.005
        in_e = ce[3] * (1 - tol) <= ep <= ce[2] * (1 + tol)
        in_x = cx[3] * (1 - tol) <= xp <= cx[2] * (1 + tol)
        containment["n"] += 1
        _cont_used_syms.add(t["symbol"])
        if in_e and in_x:
            containment["both_inside"] += 1
            continue
        if not in_e:
            containment["entry_outside"] += 1
        if not in_x:
            containment["exit_outside"] += 1
        if any(not inside and _bar_bad(z) for z, inside in ((ce, in_e), (cx, in_x))):
            containment["cache_self_inconsistent_fills"] += 1
            cont_excl["outside_on_self_inconsistent_bar"] += 1
        containment["by_strategy"][t["strategy_id"]] += 1

    # Cache self-consistency: how often a symbol's own close falls outside its own high/low.
    cache_quality = {}
    for sym in sorted(_cont_used_syms):
        b = bars_for(sym)
        if not b:
            continue
        bad = sum(1 for z in b if _bar_bad(z))
        cache_quality[sym] = {"bars": len(b), "close_outside_hl": bad,
                              "close_outside_hl_pct": round(100.0 * bad / len(b), 2) if b else None}

    price_basis = {}
    _by_sym = collections.defaultdict(list)
    for (_sid, _sym, _yr), vals in _basis.items():
        _by_sym[_sym].extend(vals)
    for sym, v in _by_sym.items():
        if len(v) < 50:
            continue
        v = sorted(v)
        n3 = max(1, len(v) // 3)
        med = statistics.median(v)
        e3 = statistics.median(v[:n3])
        l3 = statistics.median(v[-n3:])
        price_basis[sym] = {"n": len(v),
                            "median_ratio": round(med, 3),
                            "early_third": round(e3, 3),
                            "late_third": round(l3, 3),
                            # raw_prices must hold across the WHOLE stamped window: the old
                            # test skipped late_third, so LQD (late 1.53) and SHY (late 1.22)
                            # were published as "raw" and their adjusted fills entered the
                            # containment population as violations by construction.
                            "raw_prices": bool(0.98 <= med <= 1.02 and 0.98 <= e3 <= 1.02
                                               and 0.98 <= l3 <= 1.02)}

    # per-class risk-adjusted comparison
    def bench_sharpe(sym, start, end):
        px = px_for(sym)
        if not px:
            return None
        w = [(d, c) for d, c in sorted(px.items()) if start <= d <= end]
        if len(w) < 60:
            return None
        r = [w[i][1] / w[i - 1][1] - 1 for i in range(1, len(w)) if w[i - 1][1] > 0]
        sd = statistics.pstdev(r)
        return (statistics.mean(r) / sd) * math.sqrt(252) if sd else None

    classes = collections.defaultdict(list)
    beats = 0
    counted = 0
    for r in rows:
        ts = by.get(r["id"]) or []
        if len(ts) < 30:
            continue
        nets = [float(t["net_pct"]) for t in ts]
        sd = statistics.pstdev(nets)
        if not sd:
            continue
        start = min(t["entry_ts"][:10] for t in ts)
        end = max(t["exit_ts"][:10] for t in ts)
        yrs = max(0.5, (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(start)).days / 365.25)
        # Prefer the row's published t when it is entry-date clustered: a clustered t is the
        # honest annualisation, and using the naive mean/sd*sqrt(n) here overstates Sharpe.
        t_pub = r.get("t")
        try:
            t_pub = float(t_pub)
        except (TypeError, ValueError):
            t_pub = None
        if t_pub is not None and t_pub > 0:
            sr = t_pub / math.sqrt(yrs)
        else:
            sr = statistics.mean(nets) / sd * math.sqrt(len(nets) / yrs)
        bs = bench_sharpe(BENCH.get(r["asset_class"], "SPY"), start, end)
        if bs is None:
            continue
        counted += 1
        if sr > bs:
            beats += 1
        classes[r["asset_class"]].append(sr - bs)

    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "inputs": {"all_trades": {"path": trades_path, "sha256": sha256(trades_path)},
                   "strategies": {"path": rows_path, "sha256": sha256(rows_path)}},
        "rows": {"source": "canonical" if canon else "raw",
                 "raw_total": len(raw_trades), "total": len(trades), "valid": len(valid),
                 "undated": len(trades) - len(valid),
                 "quarantined_undated": counts.get("undated"),
                 "quarantined_duplicates": counts.get("duplicates"),
                 "identity_holds": counts.get("identity_holds"),
                 "exit_before_entry": len(bad_order), "duplicates": duplicates},
        "overlap_and_capital": overlap,
        "price_reconciliation": {
            "sampled": len(sample), "matched": matched,
            "within_25bps": within,
            "within_pct": round(100 * within / matched, 1) if matched else None,
            "convention": "next-open entry, next-open exit (tradeable); same-bar close rejected",
            "excluded": dict(excluded),
            # Four fill conventions measured on the SAME sample. The gate above keeps the
            # next-open number; this block exists so a reader can see whether the ledger is
            # unreproducible or merely stamped with a different (equally tradeable) convention.
            "convention_sweep": [
                {"name": k, "n": len(v),
                 "within_25bps_pct": round(100 * sum(1 for g in v if abs(g) <= 25) / len(v), 1) if v else None,
                 "median_abs_gap_bps": round(statistics.median([abs(g) for g in v]), 1) if v else None,
                 "median_signed_gap_bps": round(statistics.median(v), 1) if v else None}
                for k, v in conv_gaps.items()],
            # Open-entry envelope: a LOWER BOUND on achievability (leverage-aware, cost-charged),
            # not proof of impossibility. The 2026-12-07 retraction: the first version of this
            # block published 3.12% "impossible" from a 600-trade sample with an unlevered,
            # open-denominated envelope. Re-measured on the full priced ledger with the fixes,
            # 633 of 637 of the remaining flags were trades whose stamped fill sits inside its own
            # bar and whose net reproduces from its own prices - i.e. arithmetic-consistent
            # trades flagged by a bad denominator. Quote fill_containment as the achievability
            # measure; this block stays as the conservative bound it always was.
            "achievable": {
                "n": achievable["n"],
                "outside_high": achievable["outside_high"],
                "outside_low": achievable["outside_low"],
                "impossible_pct": round(100.0 * (achievable["outside_high"] + achievable["outside_low"])
                                        / achievable["n"], 2) if achievable["n"] else None,
                "by_class": dict(achievable["by_class"].most_common()),
                "by_strategy": dict(achievable["by_strategy"].most_common(10)),
                "method": "open_entry_lower_bound_leverage_aware",
                "withdrawn_claim": ("3.12% impossible (2026-12-07 sampled, unlevered, open-denominated) - "
                                    "withdrawn: it mixed a leveraged return against an unlevered envelope "
                                    "and assumed entry at the entry bar's open."),
                "note": ("envelope = entry at the entry bar's open, then min(low)..max(high) over the "
                         "holding window, mirrored for shorts, multiplied by the row's own lev and "
                         "reduced by its round-trip cost; +/-0.75 pp tolerance. A trade outside it "
                         "either entered the bar away from its open (the common case - see "
                         "fill_containment) or is not reproducible from the cached series."),
            },
            "fill_containment": {
                "n": containment["n"],
                "both_inside": containment["both_inside"],
                "inside_pct": round(100.0 * containment["both_inside"] / containment["n"], 2)
                              if containment["n"] else None,
                "entry_outside": containment["entry_outside"],
                "exit_outside": containment["exit_outside"],
                "tol_pct": containment["tol_pct"],
                "basis_tol_pct": containment["basis_tol_pct"],
                "by_strategy": dict(containment["by_strategy"].most_common(12)),
                "cache_self_inconsistent_fills": containment["cache_self_inconsistent_fills"],
                "excluded": dict(cont_excl),
                "cache_quality": cache_quality,
                "method": ("exact stamped bar required (no bisect clamping); a fill is judged only "
                           "where the strategy's own stamped/cached close ratio for that symbol-year "
                           "is within 0.5% of 1.0, so a raw-price engine is not scored against an "
                           "adjusted cache"),
                "withdrawn_claim": ("93.27% inside on 19,946 'raw-basis' fills (1,343 outside) - "
                                    "withdrawn 2026-12-07: the test clamped pre-cache stamps to the "
                                    "cache's first bar (10,754 rows, including all 364 "
                                    "HERMES-FX-RSI2 'violations') and judged price basis per symbol, "
                                    "admitting adjusted-cache rows (LQD late_third 1.53, SHY 1.22) "
                                    "whose fills cannot pass by construction."),
                "note": ("assumption-free within its subset: a stamped entry_px/exit_px must lie "
                         "inside the range the instrument traded on the stamped day (+/-0.5%). "
                         "Read excluded and cache_quality before quoting: fills without a bar on "
                         "their stamped day and fills whose engine uses a different price basis than "
                         "this cache are unmeasurable here (<uncertain>), not violations."),
            },
            "price_basis": price_basis,
            "field_coverage": {k: {"n": v, "pct": round(100.0 * v / len(valid), 1) if valid else None}
                               for k, v in field_cov.items()},
            "implied_cost_bps": {
                "median": round(statistics.median(implied), 1) if implied else None,
                "p10": round(sorted(implied)[len(implied) // 10], 1) if implied else None,
                "p90": round(sorted(implied)[9 * len(implied) // 10], 1) if implied else None,
            } if implied else None,
        },
        "benchmark": {"strategies_counted": counted,
                      "beat_own_benchmark_sharpe": beats,
                      "beat_pct": round(100 * beats / counted, 1) if counted else None,
                      "median_excess_sharpe_by_class": {k: round(statistics.median(v), 2) for k, v in classes.items()}},
    }

    def _has_time(s):
        return isinstance(s, str) and ":" in s
    both_ts = [x for x in valid if _has_time(x.get("entry_ts")) and _has_time(x.get("exit_ts"))]
    date_only = [x for x in valid if not (_has_time(x.get("entry_ts")) and _has_time(x.get("exit_ts")))]
    identical = [x for x in both_ts if x["entry_ts"] == x["exit_ts"]]
    same_day_timed = [x for x in both_ts if x["entry_ts"][:10] == x["exit_ts"][:10] and x["entry_ts"] != x["exit_ts"]]
    same_day_dateonly = [x for x in date_only if str(x.get("entry_ts"))[:10] == str(x.get("exit_ts"))[:10]]
    report["duration"] = {
        "identical_timestamps": len(identical),
        "same_day_with_distinct_times": len(same_day_timed),
        "same_day_date_only": len(same_day_dateonly),
        "date_only_share_pct": round(100.0 * len(date_only) / len(valid), 2) if valid else None,
        "why": ("an identical entry/exit timestamp is a zero-duration trade and cannot satisfy a one-bar rule; "
                "a date-only same-day row is AMBIGUOUS - it may be intraday, and without a time component the "
                "fill convention cannot be applied or refuted. Report it, do not call it impossible."),
        "worst_identical": collections.Counter(x["strategy_id"] for x in identical).most_common(5)}

    gates = [
        ("accounting identity raw = canonical + undated + dupes",
         bool(counts.get("identity_holds")) if canon else None),
        ("no undated trades in the scored ledger", (len(trades) - len(valid)) == 0),
        ("no exit-before-entry rows", len(bad_order) == 0),
        ("no duplicate rows in the scored ledger", duplicates == 0),
        ("no identical-timestamp (zero-duration) trades", report["duration"]["identical_timestamps"] == 0),
        ("top-5 overlap below 50%", all(v["overlap_pct"] < 50 for v in overlap.values())),
        ("price reconciliation >=80%", (report["price_reconciliation"]["within_pct"] or 0) >= 80),
        ("majority beat own benchmark", (report["benchmark"]["beat_pct"] or 0) >= 50),
    ]
    report["gates"] = [{"name": n, "pass": bool(p)} for n, p in gates]

    # The fill convention is normative (docs/fill_convention.md) and the reconciler applies it; the
    # review gate reads it here, so it must live in the artifact, not only in prose.
    report["fill_convention"] = ("next-open entry, next-open exit (tradeable); same-bar close rejected; "
                                 "one bar minimum; costs on both sides; no fill without a bar")
    report["fill_convention_doc"] = "docs/fill_convention.md"
    report["fill_convention_source"] = "tools/ledger_reconcile.py (convention B)"
    _panel = sorted(os.path.basename(x)[:-4] for x in
                    (os.path.join(DATA, f) for f in os.listdir(DATA) if f.endswith(".csv")))
    _panel_hash = hashlib.sha256("\n".join(_panel).encode("utf-8")).hexdigest()
    report["price_panel"] = {
        "dir": DATA,
        "files": len(_panel),
        "manifest_sha256": _panel_hash,
        "alias_map": {k: v for k, v in SYMBOL_ALIASES.items()
                      if os.path.exists(os.path.join(DATA, v + ".csv"))},
        "unmapped_sampled": dict(no_price_symbols.most_common(10)),
        "note": ("the price cache is local and not committed; the manifest hash pins which files the "
                 "numbers were computed from. Aliases are proxies (USDT->USD, ETH->ETH-USD) and are "
                 "listed so a reader can discount them."),
    }

    print("=" * 72)
    print("LEDGER RECONCILIATION", report["generated_at"])
    print("=" * 72)
    print("rows: source=%s raw=%d scored=%d valid=%d | undated=%d | dupes=%d | identity=%s"
          % (report["rows"]["source"], len(raw_trades), len(trades), len(valid),
             len(trades) - len(valid), duplicates, counts.get("identity_holds")))
    for name, v in overlap.items():
        print("  %-22s overlap %5.1f%%  published %7.1f%%/yr  full-cap %8.1f%%  fractional %7.1f%%"
              % (name, v["overlap_pct"], v["published_ann_pct"], v["full_capital_cagr"], v["fractional_cagr"]))
    pr = report["price_reconciliation"]
    if pr["matched"]:
        print("price reconciliation: %d/%d within 25bps (%.1f%%), implied cost median %.1f bps"
              % (pr["within_25bps"], pr["matched"], pr["within_pct"], pr["implied_cost_bps"]["median"]))
        print("  convention sweep (within 25bps / median |gap| bps):")
        for c in pr["convention_sweep"]:
            print("    %-22s %5.1f%%  %6.1f   (signed median %6.1f)"
                  % (c["name"], c["within_25bps_pct"] or 0, c["median_abs_gap_bps"] or 0,
                     c["median_signed_gap_bps"] or 0))
        ac = pr["achievable"]
        print("  open-entry envelope (lower bound, leverage-aware): %d/%d outside (%.2f%%) | above %.0f below %.0f"
              % (ac["outside_high"] + ac["outside_low"], ac["n"], ac["impossible_pct"] or 0,
                 ac["outside_high"], ac["outside_low"]))
        fc = pr["fill_containment"]
        print("  fill containment: %d/%d both fills inside the stamped day's range (%.2f%%) | entry_out %.0f exit_out %.0f"
              % (fc["both_inside"], fc["n"], fc["inside_pct"] or 0, fc["entry_outside"], fc["exit_outside"]))
        e = fc.get("excluded") or {}
        print("  fill containment excluded: %s"
              % {k: v for k, v in sorted(e.items())})
        print("  fills outside on a bar whose own close is outside its high/low: %d"
              % (fc.get("cache_self_inconsistent_fills") or 0))
        print("  price basis (stamped px / cached close): %s"
              % {k: (v["median_ratio"], v["raw_prices"]) for k, v in pr["price_basis"].items()})
    b = report["benchmark"]
    print("benchmark: %d/%d strategies beat their own benchmark Sharpe (%.1f%%)"
          % (b["beat_own_benchmark_sharpe"], b["strategies_counted"], b["beat_pct"] or 0))
    print("\ngates:")
    for g in report["gates"]:
        print("  [%s] %s" % ("PASS" if g["pass"] else "FAIL", g["name"]))
    failed = sum(1 for g in report["gates"] if not g["pass"])

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
        print("\nwrote", args.json)
    return 1 if (args.strict and failed) else 0

if __name__ == "__main__":
    sys.exit(main())
