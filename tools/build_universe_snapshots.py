#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_universe_snapshots.py

Builds point-in-time universe snapshots from the price-data directory and
reconciles the canonical trade ledger for survivorship risk.

Outputs (ONLY new files are created; nothing existing is modified):
  docs/universe_snapshots/<year>.json   for year in 1981..2026
  docs/universe_reconciliation.json

Universe snapshot semantics (point-in-time, as of 31 Dec of each year):
  - A symbol is a member of year Y iff its CSV has at least one bar on or
    before Y-12-31 (first_bar <= Y-12-31).
  - first_bar: first bar in the CSV (unbounded).
  - last_bar / bars_available: the LATEST bar date and the NUMBER of bars
    with date <= Y-12-31, i.e. exactly what was observable at that date.

Reconciliation semantics:
  - Every trade whose symbol resolves to a price CSV is compared on the date
    boundary: if the symbol's first_bar is AFTER the trade's entry date the
    trade is flagged SURVIVORSHIP_RISK (reason DATA_STARTS_AFTER_ENTRY).
  - Every trade whose symbol does NOT resolve to any price CSV (single-asset
    symbol with no data file at all) is also flagged SURVIVORSHIP_RISK
    (reason NO_DATA_FOR_SYMBOL): a strategy cannot have traded a symbol for
    which no data exists.
  - Symbols classified as non-single-asset (composite/pair strings, and the
    literal "n/a") are NOT flagged; they are reported separately under
    "unflagged_categories".

Resolution of a trade symbol to a CSV stem (exact, auditable):
  - exact match, then "=" -> "_" substitution (EURUSD=X -> EURUSD_X),
    case-insensitive fallback, whitespace stripped, and the single alias
    ^VIX -> IDX_VIX.
"""

import bisect
import csv
import json
import os
import re
from collections import Counter

REPO = r"C:/Users/zerou/antigravity_review_Nov192026"
DATA_DIR = r"C:/Users/zerou/diag/edge/data"
LEDGER = os.path.join(REPO, "docs", "all_trades_canonical.json")
SNAPSHOT_DIR = os.path.join(REPO, "docs", "universe_snapshots")
RECON_FILE = os.path.join(REPO, "docs", "universe_reconciliation.json")
FIRST_YEAR = 1981
LAST_YEAR = 2026


def load_csv_symbols(data_dir):
    """Return {stem: {'first_bar': str, 'last_bar': str, 'bars': [iso dates sorted]}}."""
    syms = {}
    for fn in sorted(os.listdir(data_dir)):
        if not fn.endswith(".csv"):
            continue
        stem = fn[:-4]
        path = os.path.join(data_dir, fn)
        dates = []
        with open(path, "r", newline="", encoding="utf-8", errors="replace") as fh:
            rd = csv.reader(fh)
            try:
                hdr = next(rd)
            except StopIteration:
                continue
            di = None
            for i, h in enumerate(hdr):
                if h.strip().lower() == "date":
                    di = i
                    break
            if di is None:
                di = 0
            for row in rd:
                if len(row) <= di:
                    continue
                dt = row[di].strip()
                if dt:
                    dates.append(dt)
        dates = sorted(dates)
        if not dates:
            continue
        syms[stem] = {"first_bar": dates[0], "last_bar": dates[-1], "bars": dates}
    return syms


def emit_snapshots(syms, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    year_counts = {}
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        cutoff = f"{year}-12-31"
        members = {}
        for stem, info in syms.items():
            if info["first_bar"] > cutoff:
                continue
            bars = info["bars"]
            k = bisect.bisect_right(bars, cutoff)  # bars <= cutoff
            last_bar = bars[k - 1] if k else info["first_bar"]
            members[stem] = {
                "first_bar": info["first_bar"],
                "last_bar": last_bar,
                "bars_available": k,
            }
        payload = {"year": year, "n_symbols": len(members), "symbols": members,
                   "symbol_aliases": SYMBOL_ALIASES}
        with open(os.path.join(out_dir, f"{year}.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        year_counts[year] = len(members)
        print(f"universe {year}: {len(members)} symbols")
    return year_counts


# Symbols the ledger uses that name the same instrument as a CSV under another convention.
# Only exact, unambiguous mappings belong here: an alias that is a guess would silently convert a
# genuine data gap into a false verification.
SYMBOL_ALIASES = {
    "BTCUSDT": "BTC-USD",
    "ETHUSDT": "ETH-USD",
    "SOLUSDT": "SOL-USD",
}


def resolve_symbol(sym, csv_stems):
    """Return ('csv', stem) if resolvable, else ('unresolved', None)."""
    s = sym.strip()
    if s in SYMBOL_ALIASES and SYMBOL_ALIASES[s] in csv_stems:
        return ("csv", SYMBOL_ALIASES[s])
    if s in csv_stems:
        return ("csv", s)
    cand = s.replace("=", "_")
    if cand in csv_stems:
        return ("csv", cand)
    if cand.upper() in csv_stems:
        return ("csv", cand.upper())
    cand2 = re.sub(r"\s+", "", s).replace("=", "_")
    if cand2 in csv_stems:
        return ("csv", cand2)
    if cand2.upper() in csv_stems:
        return ("csv", cand2.upper())
    if s == "^VIX":
        return ("csv", "IDX_VIX")
    return ("unresolved", None)


def entry_date(t):
    e = t.get("entry_ts")
    if not isinstance(e, str):
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", e.strip())
    return m.group(1) if m else None


COMPOSITE_MARKERS = ("+", "/", "pair")


def classify_unresolved(sym):
    s = sym.strip().lower()
    if s in ("n/a", "na", "nan", "none", ""):
        return "na"
    if any(m in sym for m in COMPOSITE_MARKERS):
        return "composite"
    return "missing_data"


def reconcile(trades, syms, csv_stems):
    flagged = []
    by_year = Counter()
    by_strategy = Counter()
    reasons = Counter()
    unflag_cats = Counter()
    resolved_ok = 0
    total_checked = 0

    for t in trades:
        sym = t["symbol"]
        kind, stem = resolve_symbol(sym, csv_stems)
        ed = entry_date(t)
        rec = {
            "strategy_id": t["strategy_id"],
            "symbol": sym,
            "entry_ts": t.get("entry_ts"),
            "exit_ts": t.get("exit_ts"),
            "net_pct": t.get("net_pct"),
        }
        total_checked += 1
        if kind == "csv":
            fb = syms[stem]["first_bar"]
            rec["resolved_symbol"] = stem
            rec["first_bar"] = fb
            if ed is not None and fb > ed:
                rec["flag"] = "SURVIVORSHIP_RISK"
                rec["reason"] = "DATA_STARTS_AFTER_ENTRY"
                flagged.append(rec)
                reasons["DATA_STARTS_AFTER_ENTRY"] += 1
                by_strategy[t["strategy_id"]] += 1
                if ed[:4]:
                    by_year[ed[:4]] += 1
            else:
                resolved_ok += 1
        else:
            cat = classify_unresolved(sym)
            rec["flag"] = "SURVIVORSHIP_RISK" if cat == "missing_data" else None
            if cat == "missing_data":
                rec["reason"] = "NO_DATA_FOR_SYMBOL"
                flagged.append(rec)
                reasons["NO_DATA_FOR_SYMBOL"] += 1
                by_strategy[t["strategy_id"]] += 1
                if ed and ed[:4]:
                    by_year[ed[:4]] += 1
            else:
                unflag_cats[cat] += 1

    # top 10 offenders by flagged count, with totals
    strat_total = Counter(t["strategy_id"] for t in trades)
    offenders = []
    for sid, n in by_strategy.most_common(10):
        offenders.append({
            "strategy_id": sid,
            "flagged": n,
            "total_trades": strat_total[sid],
            "pct_flagged": round(100.0 * n / strat_total[sid], 2) if strat_total[sid] else 0.0,
        })
    return {
        "flagged": flagged,
        "by_year": dict(sorted(by_year.items())),
        "by_strategy": dict(by_strategy.most_common()),
        "offenders": offenders,
        "reasons": dict(reasons),
        "unflagged_categories": dict(unflag_cats),
        "resolved_ok": resolved_ok,
        "total_checked": total_checked,
    }


def main():
    syms = load_csv_symbols(DATA_DIR)
    print(f"loaded {len(syms)} csv symbols from {DATA_DIR}")
    year_counts = emit_snapshots(syms, SNAPSHOT_DIR)

    with open(LEDGER, "r", encoding="utf-8") as f:
        ledger = json.load(f)
    trades = ledger["trades"]
    csv_stems = set(syms.keys())
    res = reconcile(trades, syms, csv_stems)

    recon = {
        "schema": "universe-reconciliation/v1",
        "generated_at": "2026-12-06T00:00:00Z",
        "source": {
            "ledger": LEDGER,
            "data_dir": DATA_DIR,
            "snapshot_dir": SNAPSHOT_DIR,
            "years": [FIRST_YEAR, LAST_YEAR],
        },
        "total_trades": len(trades),
        "total_flagged": len(res["flagged"]),
        "flag_name": "SURVIVORSHIP_RISK",
        "reasons": res["reasons"],
        "counts_by_year": res["by_year"],
        "counts_by_strategy": res["by_strategy"],
        "top_10_offenders": res["offenders"],
        "unflagged_categories": res["unflagged_categories"],
        "resolved_ok": res["resolved_ok"],
        "snapshot_symbol_counts_by_year": year_counts,
        "flagged_trades": res["flagged"],
    }
    with open(RECON_FILE, "w", encoding="utf-8") as f:
        json.dump(recon, f, indent=2)

    print(f"total trades checked: {len(trades)}")
    print(f"TOTAL FLAGGED (SURVIVORSHIP_RISK): {len(res['flagged'])}")
    print("reasons:", dict(res["reasons"]))
    print("flagged per year:", res["by_year"])
    print("top 10 offenders:")
    for o in res["offenders"]:
        print(f"  {o['strategy_id']}: {o['flagged']}/{o['total_trades']} ({o['pct_flagged']}%)")
    print(f"wrote {RECON_FILE}")


if __name__ == "__main__":
    main()
