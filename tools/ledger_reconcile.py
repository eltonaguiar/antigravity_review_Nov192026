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
import argparse, collections, csv, datetime, hashlib, json, math, os, random, re, statistics, sys

try:  # script mode: python tools/ledger_reconcile.py
    from composite_symbols import classify_cell, is_placeholder, split_composite
except ImportError:  # package import (tests, tools.* callers)
    from tools.composite_symbols import classify_cell, is_placeholder, split_composite

try:  # script mode: python tools/ledger_reconcile.py
    from fill_conventions import DEFAULT_CONVENTION as PE_DEFAULT, repro_gap_bps
except ImportError:  # package import (tests, tools.* callers)
    from tools.fill_conventions import DEFAULT_CONVENTION as PE_DEFAULT, repro_gap_bps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
def _panel_dir(panel):
    """Locate a local price panel independently of WHERE this checkout sits.

    DATA was dirname(ROOT)/diag/edge/data, so only a checkout directly under the user's home
    could measure anything: from a worktree or temp clone every symbol resolved to None, the
    fill-containment block degraded to 0/0, and os.listdir(DATA) raised. The verdict then
    depended on the machine, not on the data. Order: explicit env, checkout sibling, home.
    """
    env = "LEDGER_PANEL_DIR" if panel == "adj" else "LEDGER_PANEL_DIR_RAW"
    name = "data" if panel == "adj" else "data_raw"
    cands = [os.environ.get(env),
             os.path.join(os.path.dirname(ROOT), "diag", "edge", name),
             os.path.join(os.path.expanduser("~"), "diag", "edge", name)]
    for c in cands:
        if c and os.path.isdir(c):
            return c
    return cands[1]


DATA = _panel_dir("adj")  # adjusted panel (optional)
DATA_RAW = _panel_dir("raw")  # unadjusted panel (optional)
PANEL_DIRS = {"adj": DATA, "raw": DATA_RAW}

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
    # A currency pair spelled without the vendor suffix is the same pair as its =X file.
    "EURGBP": "EURGBP_X",
}

def identity_check(export_n, undated, dupes, scored_n):
    """Re-derive raw = canonical + undated + duplicates from the files on disk.

    Returns (holds, expected). The canonical builder also stamps identity_holds at build
    time, but that stamp describes the input as it was THEN: a canonical ledger that has
    fallen behind docs/all_trades.json keeps the stamp and certifies a scored ledger that
    silently omits real trades (observed 3 dated rows missing with identity_holds True).
    """
    if export_n is None:
        return None, None
    expected = export_n - int(undated or 0) - int(dupes or 0)
    return scored_n == expected, expected

def path_for(sym, panel="adj"):
    """Series path for a ledger symbol: the exact file first, then a documented alias.

    panel="adj" reads the dividend-adjusted cache; panel="raw" reads the unadjusted
    (as-traded) panel built by tools/build_price_panel.py --panel raw. Engines differ in
    which basis they stamp, so the containment test needs both.
    """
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
    # Strategy-parameter suffix: NVDA10 / TSLA20 / LLY14 / PM14 are the UNDERLYING's own
    # series with the strategy's lookback appended (proven on the canonical ledger: entry_px
    # equals the raw close on 120/120 sampled fills per symbol, max gap < 1e-4 %). Strip the
    # suffix only when the base symbol has a panel file of its own, so an unknown name is
    # still reported unmapped rather than silently matched to a guess.
    m = re.match(r"^([A-Z][A-Z0-9.\-]{0,6}?)([0-9]{1,2})$", str(sym).upper())
    if m and m.group(1) != str(sym).upper():
        p = os.path.join(base, m.group(1) + ".csv")
        if os.path.exists(p):
            return p
    return None

def path_for_any(sym, panels=("adj", "raw")):
    """First existing series for `sym` across panels, most-preferred first.

    A symbol that only exists in the raw panel is still a priced instrument: the adjusted
    cache is a copy of the same universe, not a different one. Reading only `adj` reported
    every raw-only instrument as `no_price_file` (2026-12-07).
    """
    for panel in panels:
        p = path_for(sym, panel=panel)
        if p:
            return panel, p
    return None, None


def series(sym):
    _panel, p = path_for_any(sym)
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

def ohlc(sym, panel="adj"):
    """Date -> (open, high, low, close) for the fill-convention and achievability tests.

    High/Low are carried because the achievability envelope needs them: a stamped net_pct
    outside [min low, max high] over the holding window cannot have been produced by that
    instrument on ANY intraday path, whatever the fill convention. A 3-column cache degrades
    to high=low=open so the envelope is not silently widened in the permissive direction.
    """
    p = path_for(sym, panel=panel)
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
    # 1,500 is the sample size docs/fill_convention.md and tools/execution_sim.py use. 600
    # could not supply the gate's matched>=400 evidence floor: ~36% of a 600 draw has no bar
    # strictly after entry and exit, so matched topped out at 383. The floor is about evidence
    # sufficiency; a larger draw is MORE evidence, and the 25bps/80% test is unchanged.
    ap.add_argument("--sample", type=int, default=1500, help="trades sampled for price reconciliation")
    ap.add_argument("--sample-seed", type=int, default=7, help="RNG seed for the sample draw")
    ap.add_argument("--engine-conventions", default=os.path.join(DOCS, "fill_convention_by_engine.json"),
                    help="per-engine fill-convention assignment (tools/fill_convention_by_engine.py)")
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

    random.seed(args.sample_seed)
    sample = random.sample(valid, min(args.sample, len(valid)))
    matched, within, implied = 0, 0, []
    excluded = collections.Counter()
    no_price_symbols = collections.Counter()
    # Rows that ARE in the gate metric but are unmeasurable under a NON-gate convention. Kept
    # apart from `excluded` so that counter still means "rows the gate could not price".
    conv_unmeasurable = collections.Counter()
    past_cache_end = []  # (last cached bar, offending stamp) for the stale-cache report
    # CONVENTION B (tradeable): entry at the OPEN of the first bar strictly after entry_ts,
    # exit at the OPEN of the first bar strictly after exit_ts. Same-bar close is a look-ahead
    # price and is rejected as evidence (see docs/fill_convention.md).
    _bars = {}
    def bars_for(sym):
        if sym not in _bars:
            _panel, p = path_for_any(sym)
            _bars[sym] = ohlc(sym, panel=_panel) if p else None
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
        esig = str(t.get("signal_bar") or t["entry_ts"])[:10]
        xsig = str(t.get("exit_signal_bar") or t["exit_ts"])[:10]
        i = bisect.bisect_right(dates, esig)
        j = bisect.bisect_right(dates, xsig)
        # Split, because these three have different owners. A stamp past the last cached bar
        # is a STALE CACHE (refresh the panel); a window with no bar between the two next-open
        # indices is a zero-length trade (no price to reproduce under any convention);
        # lumping them into one counter hid which one dominated the 248-row exclusion.
        if i >= len(dates):
            excluded["entry_after_last_cached_bar"] += 1
            past_cache_end.append((dates[-1], esig))
            continue
        if j >= len(dates):
            excluded["exit_after_last_cached_bar"] += 1
            past_cache_end.append((dates[-1], xsig))
            continue
        if j <= i:
            excluded["no_bar_between_entry_and_exit"] += 1
            continue
        short = str(t.get("side") or "LONG").upper().startswith("SHORT")

        def signed(a, bb):
            v = (bb / a - 1) * 100
            return -v if short else v
        net = float(t["net_pct"])
        ie = bisect.bisect_left(dates, esig)
        ix = bisect.bisect_left(dates, xsig)
        # The signal day must EXIST for the SAME-BAR conventions, which read that day's
        # close/open. Clamping a pre-cache stamp to bar 0 (or an after-cache stamp to the last
        # bar) compares the fill with an unrelated day and manufactures a bogus gap: 10,754
        # ledger rows predate their symbol's cached history.
        stamped_day = not (ie >= len(dates) or ix >= len(dates)
                           or dates[ie] != esig or dates[ix] != xsig)
        # The GATE convention reads the FIRST BAR AFTER each stamp, so it does not care whether
        # the stamp itself landed on a bar. Requiring one excluded weekend/holiday-stamped
        # trades from the gate metric for a condition the gate never checks.
        # The fill leg is the first bar strictly after each signal bar (emitter contract).
        ifill, xfill = i, j
        conv_gaps["tradeable_next_open"].append((signed(b[i][1], b[j][1]) - net) * 100)
        conv_gaps["next_open_close"].append((signed(b[i][4], b[j][4]) - net) * 100)
        raw = signed(b[i][1], b[j][1])
        gap = (raw - net) * 100  # bps
        matched += 1
        if abs(gap) <= 25:
            within += 1
        implied.append(gap)
        if not stamped_day:
            # Measurable on the tradeable legs, unmeasurable on the same-bar legs.
            conv_unmeasurable["no_bar_on_stamped_day"] += 1
            continue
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
        win = b[ifill:xfill + 1]
        o = b[ifill][1]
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

    # ---- fill containment (assumption-free) + price-basis + field coverage ----------
    # A stamped fill price must lie inside the range the instrument actually traded on the
    # STAMPED day, ON THE PRICE BASIS THE ENGINE USED. Three corrections, all 2026-12-07:
    #  (1) the stamped day must EXIST as a bar. The first version bisected and used whatever
    #      bar the index landed on, so a trade stamped before the cache's first bar was scored
    #      against that first bar: 10,754 ledger rows, and it manufactured the whole
    #      "HERMES-FX-RSI2 364 outside fills" finding (genuine: 0).
    #  (2) the basis ratio must not carry the trade's own return. The first version divided
    #      entry_px by the EXIT bar's close, so any engine whose median trade moves more than
    #      0.5% was excluded as a "basis mismatch". Measured: HERMES-CRYPTO-VOLTREND20/BTC-USD
    #      medians entry/exit-close 0.9837 (excluded on 4,025 fills) while entry/entry-close
    #      was 1.0000 and exit/exit-close 1.0000 - the basis matched all along.
    #  (3) one basis flag for the whole ledger is wrong in both directions: bond/equity engines
    #      stamp RAW prices while this cache stores dividend-adjusted closes (TLT x1.36,
    #      SPY x1.16), and crypto/FX are identical on both. So BOTH legs are compared against
    #      BOTH panels (tools/build_price_panel.py builds the raw one) per (strategy, symbol)
    #      cell, and a fill is judged on the panel that reproduces the engine's own prices.
    PANELS = ("adj", "raw")
    _barcache = {p: {} for p in PANELS}
    _datecache = {p: {} for p in PANELS}

    def bars_p(sym, panel):
        c = _barcache[panel]
        if sym not in c:
            c[sym] = ohlc(sym, panel=panel)
        return c[sym]

    def dates_p(sym, panel):
        c = _datecache[panel]
        if sym not in c:
            b = bars_p(sym, panel)
            c[sym] = [z[0] for z in b] if b else None
        return c[sym]

    def _stamp_pos(b, dates, ed, xd):
        """Exact stamped bar in BOTH legs, or None. No bisect clamping: a pre-cache stamp
        must never be scored against the first available bar."""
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

    # Composite / pair fills (tools/composite_symbols.py, convention v1). A symbol such as
    # "NQ=F/ES=F" names a SPREAD, not an instrument: it has no panel of its own, so before this
    # convention every such fill left the denominator as "no_price_file", indistinguishable from
    # an unknown ticker. Each (strategy, composite) cell is classified once: which leg its stamps
    # sit on (so the fills can be containment-tested on that leg) and whether the row's own
    # gross_pct is the difference of the two legs' returns. Unresolved cells keep a named reason.
    _comp_cells = {}
    _comp_groups = collections.defaultdict(list)
    for _t in valid:
        if split_composite(_t.get("symbol")):
            _comp_groups[(_t["strategy_id"], _t["symbol"])].append(_t)
    _comp_leg = {}
    for _ck, _crows in sorted(_comp_groups.items()):
        _ccell = classify_cell(_crows, bars_p, panels=PANELS)
        _comp_cells["%s|%s" % _ck] = _ccell
        if _ccell.get("price_basis") in ("legA", "legB"):
            _comp_leg[_ck] = _ccell["legs"][0 if _ccell["price_basis"] == "legA" else 1]
    _comp_containment_excluded = collections.Counter()

    _basis = collections.defaultdict(list)   # (panel, sid, sym, year) -> [(ep/entryC, xp/exitC)]
    _bkey2 = collections.defaultdict(list)   # (panel, sid, sym)
    _bkey1 = collections.defaultdict(list)   # (panel, sym)
    field_cov = collections.Counter()
    cont_excl = collections.Counter()
    _cands = []
    for t in valid:
        for _k in ("entry_px", "exit_px", "exit_reason", "gross_pct", "cost_bps_rt", "lev"):
            if t.get(_k) is not None:
                field_cov[_k] += 1
        ep, xp = t.get("entry_px"), t.get("exit_px")
        if not ep or not xp or not t.get("symbol"):
            cont_excl["no_fill_price"] += 1
            continue
        sym = t["symbol"]
        if is_placeholder(sym):
            # "n/a" is not an unknown ticker: the engine stamped no instrument, so no price test
            # can ever apply. Counted separately from no_price_file so the two are not confused.
            cont_excl["no_symbol_stamped"] += 1
            continue
        ed, xd = t["entry_ts"][:10], t["exit_ts"][:10]
        sym_eff = sym
        _cell = _comp_cells.get("%s|%s" % (t["strategy_id"], sym))
        if _cell is not None:
            if (t["strategy_id"], sym) in _comp_leg:
                sym_eff = _comp_leg[(t["strategy_id"], sym)]
            else:
                if not _cell.get("legs_available"):
                    _reason = "composite_leg_unavailable"
                elif _cell.get("price_basis") == "ratio":
                    _reason = "composite_ratio_basis_not_leg_price"
                else:
                    _reason = "composite_price_basis_unresolved"
                _cell["containment_excluded"] = _cell.get("containment_excluded", 0) + 1
                cont_excl[_reason] += 1
                _comp_containment_excluded[t["strategy_id"]] += 1
                continue
        have_panel = False
        stamped = []
        too_early = too_late = False
        for panel in PANELS:
            b = bars_p(sym_eff, panel)
            if not b:
                continue
            have_panel = True
            dates = dates_p(sym_eff, panel)
            pos = _stamp_pos(b, dates, ed, xd)
            if pos is None:
                if ed < dates[0]:
                    too_early = True
                if xd > dates[-1]:
                    too_late = True
                continue
            stamped.append((panel, b, pos))
            ie, ix = pos
            ce, cx = b[ie], b[ix]
            if ce[4] and cx[4]:
                pair = (float(ep) / ce[4], float(xp) / cx[4])
                _basis[(panel, t["strategy_id"], sym_eff, ed[:4])].append(pair)
                _bkey2[(panel, t["strategy_id"], sym_eff)].append(pair)
                _bkey1[(panel, sym_eff)].append(pair)
        if not have_panel:
            cont_excl["no_price_file"] += 1
            continue
        if not stamped:
            if too_early:
                cont_excl["entry_before_cache_start"] += 1
            elif too_late:
                cont_excl["exit_after_cache_end"] += 1
            else:
                cont_excl["no_bar_on_stamped_day"] += 1
            continue
        _cands.append((t, stamped, sym_eff))

    # A matching panel reproduces the engine's own price on BOTH legs; a dividend basis
    # difference moves it 5-30%. 2% is the gap between those two populations, not a fudge
    # factor: the per-cell medians below are printed so the split can be inspected.
    BASIS_FIT_PCT = 2.0
    FIT = BASIS_FIT_PCT / 100.0
    TOL = 0.005

    def _med_pair(dct, key, minsz):
        v = dct.get(key)
        if not v or len(v) < minsz:
            return None
        return (statistics.median(a for a, b in v), statistics.median(b for a, b in v))

    def _basis_pair(panel, sid, sym, yr):
        for dct, key, sz in ((_basis, (panel, sid, sym, yr), 3),
                             (_bkey2, (panel, sid, sym), 5),
                             (_bkey1, (panel, sym), 50)):
            mp = _med_pair(dct, key, sz)
            if mp is not None:
                return mp
        return None

    def _fits(mp):
        return mp is not None and abs(mp[0] - 1) <= FIT and abs(mp[1] - 1) <= FIT

    def _bar_bad(bar):
        return bar[4] < bar[3] * (1 - 1e-9) or bar[4] > bar[2] * (1 + 1e-9)

    containment = {"n": 0, "both_inside": 0, "entry_outside": 0, "exit_outside": 0,
                   "by_strategy": collections.Counter(), "tol_pct": 0.5,
                   "by_panel": {p: {"n": 0, "both_inside": 0, "entry_outside": 0,
                                    "exit_outside": 0, "cache_self_inconsistent": 0}
                                for p in PANELS},
                   "cache_self_inconsistent_fills": 0, "basis_unresolved": 0}
    _cont_used_syms = set()
    _unresolved_by_strategy = collections.Counter()
    for t, stamped, sym_eff in _cands:
        ep, xp = float(t["entry_px"]), float(t["exit_px"])
        chosen = None
        any_fit = False
        for panel in PANELS:
            if not _fits(_basis_pair(panel, t["strategy_id"], sym_eff, t["entry_ts"][:4])):
                continue
            any_fit = True
            for sp, b, pos in stamped:
                if sp == panel:
                    chosen = (panel, b, pos)
                    break
            if chosen:
                break
        if chosen is None:
            if any_fit:
                cont_excl["no_bar_on_other_panel"] += 1
            else:
                cont_excl["price_basis_mismatch"] += 1
                containment["basis_unresolved"] += 1
                _unresolved_by_strategy[t["strategy_id"]] += 1
            continue
        panel, b, (ie, ix) = chosen
        ce, cx = b[ie], b[ix]
        in_e = ce[3] * (1 - TOL) <= ep <= ce[2] * (1 + TOL)
        in_x = cx[3] * (1 - TOL) <= xp <= cx[2] * (1 + TOL)
        containment["n"] += 1
        containment["by_panel"][panel]["n"] += 1
        _cont_used_syms.add(sym_eff)
        if in_e and in_x:
            containment["both_inside"] += 1
            containment["by_panel"][panel]["both_inside"] += 1
            continue
        if not in_e:
            containment["entry_outside"] += 1
            containment["by_panel"][panel]["entry_outside"] += 1
        if not in_x:
            containment["exit_outside"] += 1
            containment["by_panel"][panel]["exit_outside"] += 1
        if any(not inside and _bar_bad(z) for z, inside in ((ce, in_e), (cx, in_x))):
            containment["cache_self_inconsistent_fills"] += 1
            containment["by_panel"][panel]["cache_self_inconsistent"] += 1
            cont_excl["outside_on_self_inconsistent_bar"] += 1
        containment["by_strategy"][t["strategy_id"]] += 1

    # ---- per-engine fill convention (the GATE metric) ---------------------------------
    # The gate used to score every engine against ONE convention (next-open) on ONE panel
    # (adjusted) and compare an UNLEVERED bar return with net_pct, which is the LEVERED
    # price return minus the recorded cost. Those are measurement errors, not tolerance
    # questions. Each engine's convention and price panel are measured on rows OUTSIDE this
    # sample by tools/fill_convention_by_engine.py and applied here; the 25 bps tolerance
    # and the 80% threshold are untouched.
    eng_conv, eng_doc = {}, {}
    eng_conv_meta = {"path": args.engine_conventions, "loaded": False}
    if os.path.exists(args.engine_conventions):
        try:
            _ec = json.load(open(args.engine_conventions, encoding="utf-8"))
            eng_conv = _ec.get("engines") or {}
            eng_doc = _ec
            eng_conv_meta.update({"schema": _ec.get("schema"), "loaded": True,
                                  "sha256": sha256(args.engine_conventions),
                                  "generated_utc": _ec.get("generated_utc"),
                                  "holdout": _ec.get("holdout"),
                                  "engines": len(eng_conv)})
        except (OSError, ValueError) as e:
            eng_conv_meta["error"] = "%s: %s" % (type(e).__name__, e)
    pe_matched = pe_within = 0
    pe_implied = []
    pe_excluded = collections.Counter()
    pe_default_matched = pe_default_excluded = 0
    pe_by_engine = collections.defaultdict(lambda: {"n": 0, "within": 0})
    for t in sample:
        rec = eng_conv.get(t["strategy_id"]) or {}
        panel = rec.get("panel") if rec.get("panel") in PANEL_DIRS else "adj"
        conv = rec.get("convention") or PE_DEFAULT
        on_default = not rec.get("convention")
        b = bars_p(t["symbol"], panel)
        if not b:
            pe_excluded["no_price_file_on_assigned_panel"] += 1
            pe_default_excluded += 1 if on_default else 0
            continue
        dates = dates_p(t["symbol"], panel)
        # Measure against the SIGNAL bar the emitter records (signal_bar /
        # exit_signal_bar), falling back to the stamp for pre-remint rows. The
        # fill bar is the first bar strictly after the signal bar, which is what
        # next_bar_open reads.
        ed = str(t.get("signal_bar") or t["entry_ts"])[:10]
        xd = str(t.get("exit_signal_bar") or t["exit_ts"])[:10]
        pos = _stamp_pos(b, dates, ed, xd)
        if pos is None:
            pe_excluded["no_bar_on_stamped_day"] += 1
            pe_default_excluded += 1 if on_default else 0
            continue
        ie, ix = pos
        i = bisect.bisect_right(dates, ed)
        j = bisect.bisect_right(dates, xd)
        if i >= len(dates) or j >= len(dates) or j <= i:
            pe_excluded["no_bar_after_entry_or_exit"] += 1
            pe_default_excluded += 1 if on_default else 0
            continue
        gap = repro_gap_bps(t, b, ie, ix, i, j, conv)
        if gap is None:
            pe_excluded["no_measurable_leg"] += 1
            pe_default_excluded += 1 if on_default else 0
            continue
        pe_matched += 1
        pe_default_matched += 1 if on_default else 0
        pe_implied.append(gap)
        pe_by_engine[t["strategy_id"]]["n"] += 1
        if abs(gap) <= 25:
            pe_within += 1
            pe_by_engine[t["strategy_id"]]["within"] += 1
    pe_within_pct = round(100.0 * pe_within / pe_matched, 1) if pe_matched else None
    # A verdict on n=2 is not a test. The floor is read from the measurement artifact (and
    # defaults to 20); below it the engine is published as UNSCORED, never as a pass, and the
    # aggregate still runs on every matched row so the split is visible rather than hidden.
    gate_floor = int(eng_doc.get("gate_sample_floor") or (eng_doc.get("totals") or {})
                     .get("gate_sample_floor", {}).get("floor") or 20)
    per_engine_rows = []
    for sid, v in sorted(pe_by_engine.items(), key=lambda kv: -kv[1]["n"]):
        rec = eng_conv.get(sid) or {}
        engine_n = v["n"]
        scored = engine_n >= gate_floor
        pct = round(100.0 * v["within"] / engine_n, 1) if engine_n else None
        per_engine_rows.append({
            "strategy_id": sid, "n": engine_n, "within_25bps": v["within"],
            "within_25bps_pct": pct,
            "gate_floor": gate_floor, "gate_scored": bool(scored),
            # three-state, never a pass below the floor
            "verdict": ("UNSCORED" if not scored else ("PASS" if (pct or 0) >= 80 else "FAIL")),
            "engine_gate_sample_n": rec.get("n_gate_sample"),
            "intraday_timestamp_share_pct": rec.get("intraday_timestamp_share_pct"),
            "fills_at_own_bar": rec.get("fills_at_own_bar"),
            "tradeable_fill": rec.get("tradeable_fill"),
            "fill_basis": rec.get("fill_basis"),
            "panel": rec.get("panel"), "convention": rec.get("convention"),
            "confidence": rec.get("confidence"), "mechanism": rec.get("mechanism")})
    pe_scored = [r for r in per_engine_rows if r["gate_scored"]]
    pe_unscored = [r for r in per_engine_rows if not r["gate_scored"]]
    pe_unscored_rows = sum(r["n"] for r in pe_unscored)
    pe_nontradeable = [r for r in per_engine_rows if r.get("tradeable_fill") is False]
    tradeable_pub = ((eng_doc.get("totals") or {}).get("tradeable_fill_reconciliation") or {})
    same_bar_pub = ((eng_doc.get("totals") or {}).get("same_bar") or {})

    # Cache self-consistency: how often a symbol's own close falls outside its own high/low.
    # Adjusted-panel symbols keep their bare key (back-compat); raw entries are prefixed.
    cache_quality = {}
    for sym in sorted(_cont_used_syms):
        for panel in PANELS:
            b = bars_p(sym, panel)
            if not b:
                continue
            bad = sum(1 for z in b if _bar_bad(z))
            key = sym if panel == "adj" else "raw:" + sym
            cache_quality[key] = {"bars": len(b), "close_outside_hl": bad,
                                  "close_outside_hl_pct": round(100.0 * bad / len(b), 2) if b else None}

    # Per-symbol basis, per panel: median entry/entry-close and exit/exit-close ratios. A
    # panel whose medians are 1.00 reproduces that symbol's engine; 1.3 means the engine
    # stamps an unadjusted price and the panel must be the raw one.
    price_basis = {}
    for panel in PANELS:
        _by_sym = collections.defaultdict(list)
        for (_p, _sid, _sym, _yr), vals in _basis.items():
            if _p == panel:
                _by_sym[_sym].extend(vals)
        for sym, v in _by_sym.items():
            if len(v) < 50:
                continue
            me = statistics.median(a for a, b in v)
            mx = statistics.median(b for a, b in v)
            price_basis.setdefault(sym, {})[panel] = {
                "n": len(v),
                "median_entry_close_ratio": round(me, 4),
                "median_exit_close_ratio": round(mx, 4),
                "fits": bool(abs(me - 1) <= FIT and abs(mx - 1) <= FIT),
            }

    # Raw-panel provenance: the manifest is what pins which files the numbers came from.
    raw_panel_meta = {"dir": DATA_RAW, "available": os.path.isdir(DATA_RAW)}
    _man = os.path.join(DATA_RAW, "manifest.json")
    if os.path.exists(_man):
        try:
            _m = json.load(open(_man, encoding="utf-8"))
            raw_panel_meta.update({"panel": _m.get("panel"), "fetched_at": _m.get("fetched_at"),
                                   "files": len(_m.get("files") or {}),
                                   "failed": len(_m.get("failed") or []),
                                   "manifest_sha256": sha256(_man),
                                   "manifest": os.path.basename(_man)})
        except Exception as _e:
            raw_panel_meta["manifest_error"] = "%s: %s" % (type(_e).__name__, _e)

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

    # Fail closed on a stale input: re-derive the identity instead of echoing the builder.
    if canon:
        identity_rederived, identity_expected = identity_check(
            len(raw_trades), counts.get("undated"), counts.get("duplicates"), len(trades))
        identity_holds = bool(counts.get("identity_holds")) and identity_rederived
    else:
        identity_rederived = identity_expected = None
        identity_holds = None

    def _pin(path):
        """Repo-relative when the input lives in the tree, else the absolute path.

        A committed artifact that names one workstation's scratch directory cannot be
        reproduced anywhere else; the sha256 is the pin, the path is the map to it.
        """
        try:
            rel = os.path.relpath(path, ROOT)
        except ValueError:
            rel = path
        return rel.replace(os.sep, "/") if not rel.startswith("..") else path

    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "inputs": {"all_trades": {"path": _pin(trades_path), "sha256": sha256(trades_path)},
                   "strategies": {"path": _pin(rows_path), "sha256": sha256(rows_path)}},
        "rows": {"source": "canonical" if canon else "raw",
                 "raw_total": len(raw_trades), "total": len(trades), "valid": len(valid),
                 "undated": len(trades) - len(valid),
                 "quarantined_undated": counts.get("undated"),
                 "quarantined_duplicates": counts.get("duplicates"),
                 "identity_stamped": counts.get("identity_holds"),
                 "identity_rederived": identity_rederived,
                 "identity_expected_scored": identity_expected,
                 "identity_holds": identity_holds,
                 "exit_before_entry": len(bad_order), "duplicates": duplicates},
        "overlap_and_capital": overlap,
        "price_reconciliation": {
            # GATE metric: per-engine convention, per-engine price panel, like-for-like return
            # (leverage applied; gross compared to gross so the recorded cost cancels).
            "sampled": len(sample), "matched": pe_matched,
            "within_25bps": pe_within,
            "within_pct": pe_within_pct,
            # WHAT THIS NUMBER IS. It was published as "price reconciliation" and read as
            # "the ledger's fills reproduce". It does not measure that: it measures whether the
            # ledger's own returns are the bar series' own returns under a named convention.
            # On a daily bar a same-bar close fill is not executable (the close is known only at
            # that bar's end), so a high score there is a close-to-close IDENTITY, not evidence
            # of a tradeable order. The name now says so; the tradeable reading is published
            # beside it (tradeable_fill_reconciliation) and gated separately as T4T.
            "metric": "convention_fit_of_the_ledger",
            "what_it_measures": ("SELF-CONSISTENCY: the share of matched rows whose recorded return is "
                                 "reproduced by bar OHLC under the convention measured for that engine, on "
                                 "the panel that reproduces its prices, leverage applied, gross-to-gross, "
                                 "within 25 bps"),
            "does_not_certify": ("that the fills were executable. A same-bar fill on a daily bar is not: "
                                 "the bar's close is knowable only at that bar's end. See "
                                 "tradeable_fill_reconciliation for the executable reading and the T4T check."),
            "convention": ("per-engine measured convention fit (docs/fill_convention_by_engine.json): "
                           "each engine scored at the bar price its own prices obey (stamped-bar "
                           "open/close or next-bar open/close) on the panel that reproduces those "
                           "prices, leverage applied, gross-to-gross. This is convention fit, NOT "
                           "reconciliation of tradeable fills"),
            "basis": "per_engine_convention_gross_to_gross",
            "tradeable_fill_reconciliation": {
                "rows_scored": tradeable_pub.get("rows_scored"),
                "within_25bps": tradeable_pub.get("within_25bps"),
                "within_25bps_pct": tradeable_pub.get("within_25bps_pct"),
                "threshold_pct": 80.0,
                "meets_threshold": bool((tradeable_pub.get("within_25bps_pct") or 0) >= 80),
                "convention": tradeable_pub.get("convention") or
                              ("each engine at the convention it would have to use to be executable: its own "
                               "when that is tradeable (next-bar, or same-bar on an intraday stamp), "
                               "otherwise the forced next_bar_open->next_bar_open"),
                "method": tradeable_pub.get("method"),
                "note": ("the executable reading. It is NOT the T4 gate number; it is published beside it so a "
                         "green convention-fit badge cannot be read as executable fills."),
                "same_bar": same_bar_pub,
            },
            "per_engine": {
                "source": eng_conv_meta, "default_convention": PE_DEFAULT,
                "rows_scored_on_default_convention": pe_default_matched,
                "rows_without_assignment_and_unpriceable": pe_default_excluded,
                "engines_in_sample": len(pe_by_engine),
                "engines_without_assignment": sum(1 for sid in pe_by_engine if sid not in eng_conv),
                "gate_floor": gate_floor,
                "engines_scored": len(pe_scored),
                "engines_unscored_below_floor": len(pe_unscored),
                "rows_carried_by_unscored_engines": pe_unscored_rows,
                "engines_on_non_tradeable_fill": len(pe_nontradeable),
                "rule": ("a per-engine verdict is issued only at n>=%d gate-sample rows; below the floor the "
                         "row is UNSCORED. The aggregate above still runs on every matched row, so the "
                         "unscored share is published rather than dropped" % gate_floor),
                "by_engine": per_engine_rows,
            },
            "legacy_next_open": {
                "matched": matched, "within_25bps": within,
                "within_pct": round(100 * within / matched, 1) if matched else None,
                "convention": ("next-open entry, next-open exit (tradeable), adjusted panel, "
                               "unlevered bar gross compared to net_pct"),
                "excluded": dict(excluded),
            },
            "excluded": dict(pe_excluded),
            # The four single-convention numbers that produced the old gate verdict, kept for
            # continuity: they are measured exactly as before (adjusted panel, unlevered bar
            # gross vs net_pct), so a reader can reproduce the 17-19% history and see the
            # measurement error the per-engine block removes. They do NOT feed the gate.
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
                "panel_available": {"adj": os.path.isdir(DATA), "raw": os.path.isdir(DATA_RAW)},
                "unmeasurable": (None if containment["n"] else
                                 "no price panel produced a stamped bar for any fill; looked in %s and %s. "
                                 "inside_pct is null, NOT 0%% - this block is unmeasured, not a violation."
                                 % (DATA, DATA_RAW)),
                "n": containment["n"],
                "both_inside": containment["both_inside"],
                "inside_pct": round(100.0 * containment["both_inside"] / containment["n"], 2)
                              if containment["n"] else None,
                "entry_outside": containment["entry_outside"],
                "exit_outside": containment["exit_outside"],
                "tol_pct": containment["tol_pct"],
                "basis_fit_tol_pct": BASIS_FIT_PCT,
                "by_panel": {
                    p: {"n": v["n"],
                        "both_inside": v["both_inside"],
                        "inside_pct": round(100.0 * v["both_inside"] / v["n"], 2) if v["n"] else None,
                        "entry_outside": v["entry_outside"],
                        "exit_outside": v["exit_outside"],
                        "cache_self_inconsistent": v["cache_self_inconsistent"]}
                    for p, v in containment["by_panel"].items()},
                "basis_unresolved": containment["basis_unresolved"],
                "basis_unresolved_by_strategy": dict(_unresolved_by_strategy.most_common(10)),
                "by_strategy": dict(containment["by_strategy"].most_common(12)),
                "cache_self_inconsistent_fills": containment["cache_self_inconsistent_fills"],
                "excluded": dict(cont_excl),
                "composite": {
                    "convention": ("a composite symbol names a spread, never an instrument: legs "
                                   "resolve independently, return = difference of leg returns, "
                                   "price basis = the leg whose stamped-bar closes reproduce the fill"),
                    "source": "tools/composite_symbols.py (convention v1)",
                    "fills": sum(c.get("fills") or 0 for c in _comp_cells.values()),
                    "cells": len(_comp_cells),
                    "cells_resolved_to_a_leg": sum(1 for c in _comp_cells.values()
                                                   if c.get("price_basis") in ("legA", "legB")),
                    "cells_ratio_basis_not_a_leg_price": sum(1 for c in _comp_cells.values()
                                                             if c.get("price_basis") == "ratio"),
                    "cells_unresolved": sum(1 for c in _comp_cells.values()
                                            if not c.get("containment_applicable")),
                    "containment_excluded_by_strategy": dict(_comp_containment_excluded.most_common()),
                    "detail": _comp_cells,
                    "note": ("cells whose stamps sit on one leg are containment-tested on that leg "
                             "and enter the headline denominator; a ratio-basis stamp is reported, "
                             "not tested, because a constructed ratio's range (low/high, high/low) "
                             "is wider than either leg's and the test would have little power."),
                },
                "cache_quality": cache_quality,
                "raw_panel": raw_panel_meta,
                "method": ("exact stamped bar required (no bisect clamping); basis judged per "
                           "(strategy, symbol) cell from BOTH legs against BOTH panels -- a fill is "
                           "judged on the panel whose entry/entry-close and exit/exit-close medians "
                           "are within %s%% of 1.0, so a raw-price engine is scored against the raw "
                           "panel and an adjusted engine against the adjusted panel" % BASIS_FIT_PCT),
                "withdrawn_claims": [
                    "93.27% inside on 19,946 'raw-basis' fills (1,343 outside) - withdrawn 2026-12-07: "
                    "the test clamped pre-cache stamps to the cache's first bar (10,754 rows, including "
                    "all 364 HERMES-FX-RSI2 'violations') and judged price basis per symbol, admitting "
                    "adjusted-cache rows whose fills cannot pass by construction.",
                    "98.65% inside on 36,424 fills (321 entry + 411 exit outside) - withdrawn 2026-12-07: "
                    "the basis ratio divided entry_px by the EXIT bar's close, so the ratio carried the "
                    "trade's own return and every engine with a median move above 0.5% was excluded as a "
                    "'basis mismatch' (42,161 of 78,585 fills); crypto engines that matched the cache "
                    "exactly were among the excluded.",
                ],
                "note": ("assumption-free within its subset: a stamped entry_px/exit_px must lie "
                         "inside the range the instrument traded on the stamped day (+/-0.5%) on the "
                         "panel that reproduces the engine's own prices. Read excluded before quoting: "
                         "fills with no bar on their stamped day on either panel, and fills no panel "
                         "can explain (basis_unresolved), are unmeasurable here (<uncertain>), not "
                         "violations."),
            },
            "price_basis": price_basis,
            "field_coverage": {k: {"n": v, "pct": round(100.0 * v / len(valid), 1) if valid else None}
                               for k, v in field_cov.items()},
            "implied_cost_bps": {
                "median": round(statistics.median(pe_implied), 1) if pe_implied else None,
                "p10": round(sorted(pe_implied)[len(pe_implied) // 10], 1) if pe_implied else None,
                "p90": round(sorted(pe_implied)[9 * len(pe_implied) // 10], 1) if pe_implied else None,
                "basis": "per-engine like-for-like gap (residual not explained by the fill convention)",
                "legacy_next_open_median": round(statistics.median(implied), 1) if implied else None,
            } if pe_implied else None,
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
        ("accounting identity raw = canonical + undated + dupes", identity_holds),
        ("no undated trades in the scored ledger", (len(trades) - len(valid)) == 0),
        ("no exit-before-entry rows", len(bad_order) == 0),
        ("no duplicate rows in the scored ledger", duplicates == 0),
        ("no identical-timestamp (zero-duration) trades", report["duration"]["identical_timestamps"] == 0),
        ("top-5 overlap below 50%", all(v["overlap_pct"] < 50 for v in overlap.values())),
        # The name states the target. A green here means the ledger's returns are the bar series'
        # returns under the measured convention - self-consistency, NOT executable fills.
        ("ledger convention fit >=80% (self-consistency; NOT tradeability)",
         (report["price_reconciliation"]["within_pct"] or 0) >= 80),
        # The executable reading, gated separately. It fails today; that is the finding.
        ("tradeable fill reconciliation >=80% (executable fills)",
         (report["price_reconciliation"]["tradeable_fill_reconciliation"]["within_25bps_pct"] or 0) >= 80),
        ("majority beat own benchmark", (report["benchmark"]["beat_pct"] or 0) >= 50),
    ]
    report["gates"] = [{"name": n, "pass": bool(p)} for n, p in gates]

    # The fill convention is normative (docs/fill_convention.md) and the reconciler applies it; the
    # review gate reads it here, so it must live in the artifact, not only in prose.
    report["fill_convention"] = ("per-engine measured convention FIT (self-consistency, NOT tradeability): "
                                 "each engine is scored at the bar price its own prices obey (stamped-bar "
                                 "open/close or next-bar open/close) on the panel that reproduces those "
                                 "prices; leverage applied; gross-to-gross; one bar minimum; no fill without "
                                 "a bar; 25 bps tolerance unchanged. A same-bar fill on a daily bar is not "
                                 "executable; the executable reading is "
                                 "price_reconciliation.tradeable_fill_reconciliation and the T4T check.")
    report["fill_convention_normative"] = ("next-open entry, stop checked before target, one bar per "
                                           "position, costs charged on both sides (docs/gate_thresholds.json "
                                           "fill_convention.required) - the EMITTER contract this gate "
                                           "measures the ledger against, not a description of its fills")
    report["fill_convention_by_engine"] = eng_conv_meta
    report["fill_convention_doc"] = "docs/fill_convention.md"
    report["fill_convention_source"] = "tools/ledger_reconcile.py (per-engine convention; tools/fill_conventions.py lattice)"
    if os.path.isdir(DATA):
        _panel = sorted(os.path.basename(x)[:-4] for x in
                        (os.path.join(DATA, f) for f in os.listdir(DATA) if f.endswith(".csv")))
        _panel_hash = hashlib.sha256("\n".join(_panel).encode("utf-8")).hexdigest()
    else:
        _panel, _panel_hash = [], None
    report["price_panel"] = {
        "dir": DATA,
        "available": bool(_panel),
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
        print("convention fit (per-engine, SELF-CONSISTENCY not tradeability): %d/%d within 25bps (%.1f%%), "
              "residual median %.1f bps"
              % (pr["within_25bps"], pr["matched"], pr["within_pct"], pr["implied_cost_bps"]["median"]))
        _tr = pr.get("tradeable_fill_reconciliation") or {}
        print("  tradeable fill reconciliation (executable reading, T4T): %s/%s within 25bps (%s%%) - %s"
              % (_tr.get("within_25bps"), _tr.get("rows_scored"), _tr.get("within_25bps_pct"),
                 "PASS" if _tr.get("meets_threshold") else "FAIL"))
        _pe = pr.get("per_engine") or {}
        print("  per-engine verdicts at the floor n>=%s: %s scored, %s UNSCORED (carrying %s sampled rows) | "
              "engines on a non-tradeable fill: %s"
              % (_pe.get("gate_floor"), _pe.get("engines_scored"), _pe.get("engines_unscored_below_floor"),
                 _pe.get("rows_carried_by_unscored_engines"), _pe.get("engines_on_non_tradeable_fill")))
        _lg = pr.get("legacy_next_open") or {}
        print("  legacy single convention (next-open, adjusted, unlevered-vs-net): %s/%s within 25bps (%s%%)"
              % (_lg.get("within_25bps"), _lg.get("matched"), _lg.get("within_pct")))
        print("  per-engine assignments: %s (loaded=%s), engines in sample %d, default rows %d"
              % (eng_conv_meta.get("path"), eng_conv_meta.get("loaded"),
                 pr["per_engine"]["engines_in_sample"],
                 pr["per_engine"]["rows_scored_on_default_convention"]))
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
        _cb = fc.get("composite") or {}
        if _cb:
            print("  composite/pair fills: %d in %d cells | leg-basis %d | ratio-basis %d | unresolved %d"
                  % (_cb.get("fills") or 0, _cb.get("cells") or 0,
                     _cb.get("cells_resolved_to_a_leg") or 0,
                     _cb.get("cells_ratio_basis_not_a_leg_price") or 0,
                     _cb.get("cells_unresolved") or 0))
            for _k, _c in sorted((_cb.get("detail") or {}).items()):
                print("    %-44s n=%-4s return=%-18s basis=%-5s dir=%s"
                      % (_k, _c.get("n_measurable"), _c.get("return_convention"),
                         _c.get("price_basis"), _c.get("direction")))
        print("  fills outside on a bar whose own close is outside its high/low: %d"
              % (fc.get("cache_self_inconsistent_fills") or 0))
        _pb = pr["price_basis"]
        _fit_adj = sorted(k for k, v in _pb.items() if v.get("adj", {}).get("fits"))
        _fit_raw = sorted(k for k, v in _pb.items() if v.get("raw", {}).get("fits"))
        _neither = sorted(k for k, v in _pb.items()
                          if not v.get("adj", {}).get("fits") and not v.get("raw", {}).get("fits"))
        print("  basis panel fit: adj %d symbols, raw %d, neither %d"
              % (len(_fit_adj), len(_fit_raw), len(_neither)))
        if _fit_raw:
            print("    raw-basis symbols (adjusted cache would mis-judge them): %s" % ", ".join(_fit_raw[:12]))
        if _neither:
            print("    unexplained basis: %s" % ", ".join(_neither[:12]))
        bp = fc.get("by_panel") or {}
        for p in ("adj", "raw"):
            v = bp.get(p) or {}
            if v.get("n"):
                print("    panel %-3s n=%d inside=%s%% entry_out=%d exit_out=%d"
                      % (p, v["n"], v.get("inside_pct"), v["entry_outside"], v["exit_outside"]))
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
