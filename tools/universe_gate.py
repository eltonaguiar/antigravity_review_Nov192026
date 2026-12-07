#!/usr/bin/env python3
"""Own-universe benchmark gate.

For every strategy ledger, compare the strategy's own return against simply buying and holding
the exact symbols it traded, equal-weight, over the same span.

METHOD CONSTRAINT - do not change without re-reading this:
    Returns MUST be additive (sum of net_pct / years). Never compound the trade sequence.
    Compounding a 4,412-trade row yields +204,848 %/yr, which is a pure artefact of sequential
    compounding and makes every high-turnover strategy "win" by construction.

    The benchmark is deliberately harsh: a single buy-and-hold captures every point of a trend that
    a strategy can only sample. For equity rows the benchmark is dominated by mega-cap survivors,
    so negative excess is large and still correct as the counterfactual for "did the signal add
    value over its own universe".

Exit code: 0 always (reporting gate, not a pass/fail gate) unless --strict is passed.
"""
import json, math, os, statistics, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LEDGERS = os.environ.get("LEDGERS", r"C:/Users/zerou/diag/tournament/investigation/deepdive_v2/ledgers")
OUT_JSON = os.path.join(REPO, "docs", "universe_gate.json")
OUT_MD = os.path.join(REPO, "docs", "universe_gate.md")

MIN_TRADES = 20
MIN_DAYS = 365


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def load():
    rows = []
    census = {"loaded": 0, "skipped_old_schema": 0, "skipped_no_prices": 0,
              "skipped_short": 0, "skipped_no_trades": 0, "parse_error": 0, "old_schema_ids": []}
    if not os.path.isdir(LEDGERS):
        raise SystemExit(f"ledger dir not found: {LEDGERS}")
    for f in sorted(os.listdir(LEDGERS)):
        if not f.endswith(".json"):
            continue
        rid = f[:-5]
        try:
            d = json.load(open(os.path.join(LEDGERS, f), encoding="utf-8"))
        except Exception:
            census["parse_error"] += 1
            continue
        raw = d.get("trades") or []
        if not raw:
            census["skipped_no_trades"] += 1
            continue
        tr = [t for t in raw
              if t.get("symbol") and isinstance(t.get("entry_px"), (int, float)) and isinstance(t.get("exit_px"), (int, float))
              and isinstance(t.get("net_pct"), (int, float)) and _d(t.get("entry_ts")) and _d(t.get("exit_ts"))]
        if not tr:
            if any(t.get("entry_date") or t.get("exit_date") for t in raw):
                census["skipped_old_schema"] += 1
                if len(census["old_schema_ids"]) < 20:
                    census["old_schema_ids"].append(rid)
            else:
                census["skipped_no_prices"] += 1
            continue
        t0 = min(_d(t["entry_ts"]) for t in tr)
        t1 = max(_d(t["exit_ts"]) for t in tr)
        days = (t1 - t0).days
        if len(tr) < MIN_TRADES or days < MIN_DAYS:
            census["skipped_short"] += 1
            continue
        rows.append((rid, d, tr, days))
        census["loaded"] += 1
    return rows, census


def compute(rows):
    out = []
    for rid, d, tr, days in rows:
        yrs = days / 365.25
        per = {}
        for t in tr:
            s = str(t["symbol"]).upper().strip()
            e, x = _d(t["entry_ts"]), _d(t["exit_ts"])
            r = per.get(s)
            if r is None:
                per[s] = {"e": e, "epx": t["entry_px"], "x": x, "xpx": t["exit_px"]}
            else:
                if e < r["e"]:
                    r["e"], r["epx"] = e, t["entry_px"]
                if x > r["x"]:
                    r["x"], r["xpx"] = x, t["exit_px"]
        bh = [r["xpx"] / r["epx"] - 1 for r in per.values() if r["epx"] > 0]
        if not bh:
            continue
        basket_tot = sum(bh) / len(bh)
        row_tot = sum(t["net_pct"] for t in tr) / 100.0     # ADDITIVE. never compound.
        row_ann = 100.0 * row_tot / yrs
        bk_ann = 100.0 * basket_tot / yrs
        exc = row_ann - bk_ann
        out.append({"id": rid, "class": (d.get("asset_class") or "UNKNOWN").upper(),
                    "status": d.get("status"),
                    "n": len(tr), "nsym": len(per), "days": days,
                    "trades_per_yr": round(len(tr) / yrs, 2),
                    "row_ann": round(row_ann, 2), "basket_ann": round(bk_ann, 2),
                    "excess_ann": round(exc, 2),
                    "passes_own_universe": exc > 0,
                    "symbols": sorted(per)[:12]})
    return out


def summarise(out):
    n = len(out)
    fails = [r for r in out if not r["passes_own_universe"]]
    by_cls = {}
    for r in out:
        by_cls.setdefault(r["class"], []).append(r)
    cls_sum = {}
    for c, rs in by_cls.items():
        cls_sum[c] = {"n": len(rs),
                      "pass": sum(1 for r in rs if r["passes_own_universe"]),
                      "fail": sum(1 for r in rs if not r["passes_own_universe"]),
                      "median_excess": round(statistics.median([r["excess_ann"] for r in rs]), 2)}
    return {"n_rows": n, "n_pass": n - len(fails), "n_fail": len(fails),
            "pct_fail": round(100.0 * len(fails) / n, 1) if n else 0.0,
            "median_excess": round(statistics.median([r["excess_ann"] for r in out]), 2) if out else None,
            "n_beat_by_10pp": sum(1 for r in out if r["excess_ann"] > 10),
            "by_class": dict(sorted(cls_sum.items(), key=lambda kv: -kv[1]["n"]))}


def main():
    args = sys.argv[1:]
    rows, census = load()
    out = compute(rows)
    out.sort(key=lambda r: -r["excess_ann"])
    summary = summarise(out)
    payload = {"method": ("additive (non-compounded) returns, equal-weight own-symbol buy-and-hold, "
                          "span >= 365 days, >= 20 trades"),
               "generated": "2026-12-07", "source": LEDGERS,
               "census": census, "summary": summary, "rows": out}
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(payload, open(OUT_JSON, "w", encoding="utf-8"), indent=1)

    L = []
    L.append("# Own-universe benchmark gate\n")
    L.append(f"Generated 2026-12-07 from `{LEDGERS}`.\n")
    L.append("## Headline\n")
    L.append(f"- Rows tested: **{summary['n_rows']}**")
    L.append(f"- Fail their own buy-and-hold: **{summary['n_fail']} ({summary['pct_fail']}%)**")
    L.append(f"- Median excess: **{summary['median_excess']} pp/yr**")
    L.append(f"- Beat it by more than +10 pp/yr: {summary['n_beat_by_10pp']}\n")
    L.append("## By asset class\n")
    L.append("| Class | Rows | Pass | Fail | Median excess pp/yr |")
    L.append("|---|---|---|---|---|")
    for c, v in summary["by_class"].items():
        L.append(f"| {c} | {v['n']} | {v['pass']} | {v['fail']} | {v['median_excess']:+.2f} |")
    L.append("\n## Coverage\n")
    c = census
    L.append(f"- Loaded: {c['loaded']}")
    L.append(f"- Skipped, older pair-trade schema (entry_date/exit_date, no entry_ts): {c['skipped_old_schema']}")
    L.append(f"- Skipped, no usable prices: {c['skipped_no_prices']}")
    L.append(f"- Skipped, too short or too few trades: {c['skipped_short']}")
    L.append("\nOld-schema ids are excluded from this test and must be assessed separately; they are "
             "listed in `census.old_schema_ids` in the JSON.\n")
    L.append("## Method warning\n")
    L.append("Returns are **additive** (sum of `net_pct` / years). They are deliberately not compounded: "
             "compounding a 4,412-trade sequence produces +204,848 %/yr, an artefact that makes every "
             "high-turnover strategy appear to win by construction.\n")
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(L))

    print("=" * 74)
    print(f"rows {summary['n_rows']}  fail {summary['n_fail']} ({summary['pct_fail']}%)  median excess {summary['median_excess']} pp/yr")
    print(f"coverage: loaded {census['loaded']}, old-schema {census['skipped_old_schema']}, no-prices {census['skipped_no_prices']}, short {census['skipped_short']}")
    print("\nby class:")
    for cl, v in summary["by_class"].items():
        print(f"  {cl:12s} n={v['n']:>3} pass={v['pass']:>3} fail={v['fail']:>3} med={v['median_excess']:>+9.2f}")
    print("\ntop 8:")
    for r in out[:8]:
        print(f"  {r['id']:32s} {r['class']:10s} n={r['n']:>4} row={r['row_ann']:>9.1f} bk={r['basket_ann']:>8.1f} exc={r['excess_ann']:>+9.1f}")
    print(f"\nwrote {OUT_JSON} and {OUT_MD}")
    if "--strict" in args and summary["n_fail"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
