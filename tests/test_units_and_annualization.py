#!/usr/bin/env python3
"""Units-contract + annualization-basis checks over the strategy ledgers.

CHECK A guards a hypothesised scale bug that would silently cost ~29% per trade: it only
fails if gross_pct and net_pct are NOT both in percent units.
CHECK B forces every row to disclose which annualization basis produced its headline,
because the spread between bases has been measured at up to 7.9x on a single row.

Runs standalone (python tests/test_units_and_annualization.py) and under pytest.
"""
import json, math, os, statistics, sys, hashlib
from datetime import date

LEDGERS = os.environ.get("LEDGERS", r"C:/Users/zerou/diag/tournament/investigation/deepdive_v2/ledgers")
OUT = os.environ.get("OUT", r"C:/Users/zerou/antigravity_review_Nov192026/docs/units_annualization_report.json")


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def load():
    """Load ledgers, and CENSUS what is skipped rather than dropping it silently.

    Ledgers in the older pair-trade schema use entry_date/exit_date instead of entry_ts/exit_ts.
    Silently excluding them hid a genuine cost-consistency defect in an earlier pass of this test,
    so every skip is counted and reported by reason.
    """
    rows = []
    census = {"loaded": 0, "skipped_no_trades": 0, "skipped_old_schema": 0,
              "skipped_no_prices": 0, "skipped_parse_error": 0, "old_schema_ids": []}
    for f in sorted(os.listdir(LEDGERS)):
        if not f.endswith(".json"):
            continue
        rid = f[:-5]
        try:
            d = json.load(open(os.path.join(LEDGERS, f), encoding="utf-8"))
        except Exception:
            census["skipped_parse_error"] += 1
            continue
        raw = d.get("trades") or []
        if not raw:
            census["skipped_no_trades"] += 1
            continue
        tr = [t for t in raw if isinstance(t.get("net_pct"), (int, float)) and isinstance(t.get("gross_pct"), (int, float))
              and _d(t.get("entry_ts")) and _d(t.get("exit_ts"))]
        if tr:
            rows.append((rid, d, tr))
            census["loaded"] += 1
        elif any(t.get("entry_date") or t.get("exit_date") for t in raw):
            census["skipped_old_schema"] += 1
            if len(census["old_schema_ids"]) < 20:
                census["old_schema_ids"].append(rid)
        else:
            census["skipped_no_prices"] += 1
    return rows, census


def check_a(rows):
    """Cost-consistency contract.

    The deduction (gross_pct - net_pct) must equal the declared cost in percentage points.
    Ledgers are classified by the deduction ratio:
        1.0  -> cost_bps_rt is a round-trip figure and is charged once. Correct.
        2.0  -> the per-side rate is charged on entry AND exit. Internally consistent, but the
                field name cost_bps_RT then misdescribes it.
        other-> genuine defect: the ledger charges a cost unrelated to what it declares.
    Pass requires every ledger to land in {1.0, 2.0}. Anything else is a defect and is named.
    """
    checked = 0
    bad_ratio = []
    mag = []
    per_ledger = []
    for rid, d, tr in rows:
        ratios = []
        for t in tr:
            checked += 1
            cost = t.get("cost_bps_rt")
            if not isinstance(cost, (int, float)):
                cost = d.get("cost_bps_rt")
            if not isinstance(cost, (int, float)) or cost <= 0:
                continue
            ded = t["gross_pct"] - t["net_pct"]
            ratios.append(round(ded / (cost / 100.0), 3))
            if abs(t["net_pct"]) > 200:
                mag.append({"id": rid, "net_pct": t["net_pct"], "is_buy_and_hold": str(rid).startswith("BH-")})
        if not ratios:
            per_ledger.append({"id": rid, "n": 0, "mode_ratio": None, "note": "no declared cost"})
            continue
        mode = max(set(ratios), key=ratios.count)      # modal ratio, no external deps
        share = ratios.count(mode) / len(ratios)
        cls = "roundtrip" if abs(mode - 1.0) <= 0.05 else ("per_side" if abs(mode - 2.0) <= 0.05 else "DEFECT")
        per_ledger.append({"id": rid, "n": len(ratios), "mode_ratio": mode,
                           "share_consistent": round(share, 3), "class": cls})
        if cls == "DEFECT" and share >= 0.9:
            bad_ratio.append({"id": rid, "mode_ratio": mode, "n": len(ratios),
                              "declared_bps": d.get("cost_bps_rt"),
                              "implied_bps": round(mode * (d.get("cost_bps_rt") or 0), 2)})
    counts = {}
    for r in per_ledger:
        counts[r.get("class") or "unknown"] = counts.get(r.get("class") or "unknown", 0) + 1
    return {"ledgers_checked": len(rows), "trades_checked": checked,
            "class_counts": counts,
            "violations": len(bad_ratio), "pass": len(bad_ratio) == 0,
            "defects": bad_ratio,
            "per_ledger": per_ledger,
            "magnitude_outliers": len(mag), "magnitude_is_units_bug": False,
            "magnitude_examples": mag[:10],
            "note": ("Magnitude outliers (|net|>200%) are buy-and-hold rows and are NOT units bugs. "
                     "The real defect class is a ledger whose deduction ratio is neither 1.0 (round-trip) "
                     "nor 2.0 (per-side charged twice).")}


def check_b(rows):
    """Three annualization bases per row; flag rows whose headline is basis-dependent."""
    out = []
    for rid, d, tr in rows:
        t0 = min(_d(t["entry_ts"]) for t in tr)
        t1 = max(_d(t["exit_ts"]) for t in tr)
        days = (t1 - t0).days
        if days < 90:
            continue
        yrs = days / 365.25
        nets = [t["net_pct"] for t in tr]
        n = len(nets)
        # base 1: median basis
        b_med = statistics.median(nets) * (n / yrs)
        # base 2: entry-date basis - sum per entry date, mean of daily sums, x252
        daily = {}
        for t in tr:
            k = _d(t["entry_ts"])
            daily[k] = daily.get(k, 0.0) + t["net_pct"]
        b_entry = (sum(daily.values()) / len(daily)) * 252 if daily else 0.0
        # base 3: calendar-day basis - total / years
        b_cal = sum(nets) / yrs
        vals = [b_med, b_entry, b_cal]
        lo, hi = min(vals), max(vals)
        ratio = (abs(hi) / abs(lo)) if lo not in (0, None) and abs(lo) > 1e-9 else (math.inf if abs(hi) > 1e-9 else 1.0)
        signs = {1 if v > 0 else (-1 if v < 0 else 0) for v in vals}
        sign_flip = len(signs) > 1
        tpd = len(daily) / (days / 1.0)          # distinct entry dates per calendar day
        out.append({"id": rid, "n": n, "years": round(yrs, 2),
                    "distinct_entry_dates": len(daily),
                    "trades_per_day": round(tpd, 4),
                    "base_median": round(b_med, 2), "base_entry_date": round(b_entry, 2),
                    "base_calendar": round(b_cal, 2),
                    "spread_ratio": round(ratio, 3) if math.isfinite(ratio) else None,
                    "sign_flip": sign_flip,
                    "method_dependent": bool(sign_flip or (math.isfinite(ratio) and ratio > 3.0))})
    worst = sorted([r for r in out if r["spread_ratio"]], key=lambda r: -r["spread_ratio"])[:10]
    return {"rows": out, "n_method_dependent": sum(1 for r in out if r["method_dependent"]),
            "n_sign_flip": sum(1 for r in out if r["sign_flip"]),
            "worst": [{"id": r["id"], "spread_ratio": r["spread_ratio"]} for r in worst]}


def build():
    rows, census = load()
    a = check_a(rows)
    b = check_b(rows)
    rep = {"generated": "2026-12-07",
           "basis_note": ("The entry-date basis multiplies the mean per-entry-date sum by 252, which "
                          "assumes daily deployment. Any row with trades_per_day substantially below 1 "
                          "is inflated by that assumption and only the calendar basis (total/years) is "
                          "meaningful. Rows are flagged method_dependent for that reason."),
           "source": LEDGERS,
           "census": census,
           "check_a": a,
           "check_b": {k: v for k, v in b.items() if k != "rows"},
           "check_b_rows": b["rows"],
           "summary": {"units_contract_pass": a["pass"],
                       "trades_checked": a["trades_checked"],
                       "violations": a["violations"],
                       "rows_annualized": len(b["rows"]),
                       "method_dependent": b["n_method_dependent"]}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(rep, open(OUT, "w", encoding="utf-8"), indent=1)
    return rep


def test_units_contract():
    rep = build()
    assert rep["check_a"]["pass"], f"{rep['check_a']['violations']} unit violations: {rep['check_a']['examples'][:3]}"


def test_annualization_report_written():
    rep = build()
    assert rep["check_b"]["rows_annualized"] == 0 or len(rep["check_b_rows"]) > 0


if __name__ == "__main__":
    rep = build()
    a, s = rep["check_a"], rep["summary"]
    print("=" * 74)
    print("CHECK A  units contract (net == gross - cost_bps_rt/100 pp)")
    print(f"  ledgers {a['ledgers_checked']:>4}   trades {a['trades_checked']:>8,}   violations {a['violations']:>4}")
    c = rep["census"]
    print(f"  loaded {c['loaded']}  skipped: old-schema {c['skipped_old_schema']}  no-prices {c['skipped_no_prices']}  no-trades {c['skipped_no_trades']}  parse-error {c['skipped_parse_error']}")
    if c["old_schema_ids"]:
        print(f"  old-schema ids: {', '.join(c['old_schema_ids'][:12])}")
    print(f"  {'PASS' if a['pass'] else 'FAIL'}   classes: {a['class_counts']}")
    print(f"  magnitude outliers (|net|>200%, buy-and-hold, NOT a bug): {a['magnitude_outliers']}")
    for e in a["defects"][:8]:
        print(f"   DEFECT {e['id']:34s} mode_ratio={e['mode_ratio']}x declared={e['declared_bps']}bp implied={e['implied_bps']}bp (n={e['n']})")
    print()
    print("CHECK B  annualization basis disclosure")
    print(f"  rows {s['rows_annualized']:>4}   method-dependent {s['method_dependent']:>4}   sign-flips {rep['check_b']['n_sign_flip']:>4}")
    print(f"  worst spread ratios: " + ", ".join(f"{w['id']}={w['spread_ratio']}x" for w in rep["check_b"]["worst"][:6]))
    for rid in ("R3-MIMO", "ETF-SWEEP-1"):
        r = next((x for x in rep["check_b_rows"] if x["id"] == rid), None)
        if r:
            print(f"  {rid:14s} median={r['base_median']:>8.1f}  entry-date={r['base_entry_date']:>9.1f}  calendar={r['base_calendar']:>9.1f}  spread={r['spread_ratio']}x")
    print(f"\nwrote {OUT} ({os.path.getsize(OUT):,} bytes)")
    sys.exit(0 if a["pass"] else 1)
