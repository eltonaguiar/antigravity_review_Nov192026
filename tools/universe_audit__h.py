#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
universe_audit__h.py

Independent audit of the universe work (snapshots + survivorship reconciliation).

  (1) For 2005, 2015, 2026 recompute from the price CSVs how many symbols have
      a bar on or before 31 Dec of that year and compare to the snapshot files;
      report mismatches (count-level and per-symbol membership).
  (2) Recompute the SURVIVORSHIP_RISK count and the DATA_STARTS_AFTER_ENTRY /
      NO_DATA_FOR_SYMBOL split from the canonical ledger and report the exact
      delta against the reconciliation claims (14255 / 6707 / 7548).
  (3) List the top 10 symbols in the NO_DATA_FOR_SYMBOL bucket and say whether
      each is simply absent from the data directory (coverage gap) rather than
      a delisted name with data present.

Read-only w.r.t. the snapshots and the reconciliation file. Only writes
docs/universe_audit__h.json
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
SNAP_DIR = os.path.join(REPO, "docs", "universe_snapshots")
RECON_FILE = os.path.join(REPO, "docs", "universe_reconciliation.json")
OUT_FILE = os.path.join(REPO, "docs", "universe_audit__h.json")

YEARS = [2005, 2015, 2026]
CLAIM_TOTAL = 14255
CLAIM_DSAE = 6707
CLAIM_NDFS = 7548


def load_csv_symbols(data_dir):
    """Return {stem: {'first_bar','last_bar','bars':[iso dates sorted]}}."""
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
            di = 0
            for i, h in enumerate(hdr):
                if h.strip().lower() == "date":
                    di = i
                    break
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


def resolve_symbol(sym, csv_stems):
    """Mirror of the auditable resolution rule (exact -> '='->'_' -> case-insens
    -> whitespace-stripped -> ^VIX alias)."""
    s = sym.strip()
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
    reasons = Counter()
    resolved_ok = 0
    unflag_cats = Counter()
    total_checked = 0
    for t in trades:
        sym = t["symbol"]
        kind, stem = resolve_symbol(sym, csv_stems)
        ed = entry_date(t)
        total_checked += 1
        rec = {
            "strategy_id": t["strategy_id"],
            "symbol": sym,
            "entry_ts": t.get("entry_ts"),
            "exit_ts": t.get("exit_ts"),
            "net_pct": t.get("net_pct"),
        }
        if kind == "csv":
            fb = syms[stem]["first_bar"]
            rec["resolved_symbol"] = stem
            rec["first_bar"] = fb
            if ed is not None and fb > ed:
                rec["flag"] = "SURVIVORSHIP_RISK"
                rec["reason"] = "DATA_STARTS_AFTER_ENTRY"
                flagged.append(rec)
                reasons["DATA_STARTS_AFTER_ENTRY"] += 1
            else:
                resolved_ok += 1
        else:
            cat = classify_unresolved(sym)
            if cat == "missing_data":
                rec["flag"] = "SURVIVORSHIP_RISK"
                rec["reason"] = "NO_DATA_FOR_SYMBOL"
                flagged.append(rec)
                reasons["NO_DATA_FOR_SYMBOL"] += 1
            else:
                unflag_cats[cat] += 1
    return {
        "flagged": flagged,
        "reasons": dict(reasons),
        "unflagged_categories": dict(unflag_cats),
        "resolved_ok": resolved_ok,
        "total_checked": total_checked,
    }


def snapshot_check(year, syms):
    cutoff = f"{year}-12-31"
    snap_path = os.path.join(SNAP_DIR, f"{year}.json")
    with open(snap_path, "r", encoding="utf-8") as f:
        snap = json.load(f)
    snap_n = snap["n_symbols"]
    snap_members = set(snap["symbols"].keys())
    computed_members = {}
    for stem, info in syms.items():
        if info["first_bar"] <= cutoff:
            computed_members[stem] = info
    computed_n = len(computed_members)
    only_snapshot = sorted(snap_members - set(computed_members))
    only_computed = sorted(set(computed_members) - snap_members)
    # per-symbol bar availability check for shared members
    bars_mismatch = []
    last_bar_mismatch = []
    for stem in sorted(snap_members & set(computed_members)):
        s = snap["symbols"][stem]
        c = computed_members[stem]
        k = bisect.bisect_right(c["bars"], cutoff)
        if (s.get("bars_available"), s.get("last_bar")) != (k, c["bars"][k - 1] if k else c["first_bar"]):
            bars_mismatch.append({
                "symbol": stem,
                "snapshot": {"bars_available": s.get("bars_available"), "last_bar": s.get("last_bar")},
                "computed": {"bars_available": k, "last_bar": c["bars"][k - 1] if k else c["first_bar"]},
            })
    return {
        "year": year,
        "snapshot_n": snap_n,
        "computed_n": computed_n,
        "count_match": snap_n == computed_n,
        "membership_only_in_snapshot": only_snapshot,
        "membership_only_in_computed": only_computed,
        "bars_available_mismatches": bars_mismatch,
    }


def main():
    syms = load_csv_symbols(DATA_DIR)
    csv_stems = set(syms.keys())
    print(f"loaded {len(syms)} csv symbols from {DATA_DIR}")

    # (1) snapshot checks
    snap_checks = [snapshot_check(y, syms) for y in YEARS]
    for c in snap_checks:
        print(f"year {c['year']}: snapshot_n={c['snapshot_n']} computed_n={c['computed_n']} "
              f"match={c['count_match']} only_snap={c['membership_only_in_snapshot']} "
              f"only_comp={c['membership_only_in_computed']} bars_mm={len(c['bars_available_mismatches'])}")

    # (2) reconciliation recomputation
    with open(LEDGER, "r", encoding="utf-8") as f:
        ledger = json.load(f)
    trades = ledger["trades"]
    res = reconcile(trades, syms, csv_stems)
    n_total = len(res["flagged"])
    n_dsae = res["reasons"].get("DATA_STARTS_AFTER_ENTRY", 0)
    n_ndfs = res["reasons"].get("NO_DATA_FOR_SYMBOL", 0)
    print(f"recomputed total flagged = {n_total} (claimed {CLAIM_TOTAL}, delta {n_total - CLAIM_TOTAL})")
    print(f"recomputed DSAE = {n_dsae} (claimed {CLAIM_DSAE}, delta {n_dsae - CLAIM_DSAE})")
    print(f"recomputed NDFS = {n_ndfs} (claimed {CLAIM_NDFS}, delta {n_ndfs - CLAIM_NDFS})")
    print("unflagged_categories:", res["unflagged_categories"], "resolved_ok:", res["resolved_ok"],
          "total_checked:", res["total_checked"])

    # (3) top-10 No-data symbols + data-dir coverage
    ndfs = [t for t in res["flagged"] if t.get("reason") == "NO_DATA_FOR_SYMBOL"]
    sym_counts = Counter(t["symbol"] for t in ndfs)
    top10 = []
    data_fnames = os.listdir(DATA_DIR)
    data_stems = {fn[:-4] for fn in data_fnames if fn.endswith(".csv")}
    for sym, cnt in sym_counts.most_common(10):
        s = sym.strip()
        hits = [fn for fn in data_fnames if fn[:-4].lower() == s.lower()]
        # alias / whitespace-normalised variants
        if not hits:
            cand = s.replace("=", "_").replace(" ", "")
            hits = [fn for fn in data_fnames if fn[:-4].lower() == cand.lower()]
        top10.append({
            "symbol": sym,
            "count": cnt,
            "data_dir_absent": len(hits) == 0,
            "matching_data_files": sorted(hits),
            "assessment": "coverage_gap_absent_from_data_dir" if not hits else "data_present_but_unresolved",
        })
    for e in top10:
        print(f"  {e['symbol']}: {e['count']} absent={e['data_dir_absent']} files={e['matching_data_files']}")

    out = {
        "schema": "universe-audit/v1",
        "generated_at": "2026-12-06T00:00:00Z",
        "source": {
            "ledger": LEDGER,
            "data_dir": DATA_DIR,
            "snapshot_dir": SNAP_DIR,
            "reconciliation": RECON_FILE,
            "years_checked": YEARS,
        },
        "snapshot_checks": snap_checks,
        "flagged": {
            "total_checked": res["total_checked"],
            "recomputed_total": n_total,
            "claimed_total": CLAIM_TOTAL,
            "delta_total": n_total - CLAIM_TOTAL,
            "data_starts_after_entry": {
                "claimed": CLAIM_DSAE,
                "recomputed": n_dsae,
                "delta": n_dsae - CLAIM_DSAE,
            },
            "no_data_for_symbol": {
                "claimed": CLAIM_NDFS,
                "recomputed": n_ndfs,
                "delta": n_ndfs - CLAIM_NDFS,
            },
            "resolved_ok": res["resolved_ok"],
            "unflagged_categories": res["unflagged_categories"],
        },
        "top_10_no_data_symbols": top10,
    }
    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"wrote {OUT_FILE}")


if __name__ == "__main__":
    main()
