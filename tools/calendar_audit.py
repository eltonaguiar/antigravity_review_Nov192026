#!/usr/bin/env python3
"""Are the recorded entry dates tradeable? Weekends and holiday gaps, per asset class.

Crypto trades seven days a week; equities and FX do not. A trade stamped on a day the symbol has no
bar could not have been filled then - the fill is the NEXT bar, and the gap is how much look-ahead
the stamp hides.
"""
from __future__ import annotations
import bisect, collections, csv, datetime, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = r"C:/Users/zerou/diag/edge/data"
OUT = os.path.join(DOCS, "calendar_audit.json")
CRYPTO = {"CRYPTO", "MEMECOIN"}

def load(sym):
    p = os.path.join(DATA, sym.replace("=X", "_X").replace("=F", "_F") + ".csv")
    if not os.path.exists(p):
        return None
    out = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            d = (r.get("Date") or "")[:10]
            if len(d) == 10:
                out.append(d)
    return sorted(set(out)) or None

def main():
    trades = json.load(open(os.path.join(DOCS, "all_trades_canonical.json"), encoding="utf-8"))["trades"]
    strat = {r["id"]: (r.get("asset_class") or "UNKNOWN")
             for r in (json.load(open(os.path.join(DOCS, "strategies.json"), encoding="utf-8"))["rows"])}
    cache = {}
    per_class = collections.defaultdict(lambda: collections.Counter())
    gaps_by_class = collections.defaultdict(list)
    per_strategy = collections.Counter(); per_strategy_n = collections.Counter()
    no_file = 0
    for t in trades:
        sym = t["symbol"]
        if sym not in cache:
            cache[sym] = load(sym)
        bars = cache[sym]
        cls = strat.get(t["strategy_id"], "UNKNOWN")
        d = (t.get("entry_ts") or "")[:10]
        if not bars or not d:
            no_file += 1
            continue
        per_strategy_n[t["strategy_id"]] += 1
        c = per_class[cls]
        c["trades"] += 1
        i = bisect.bisect_left(bars, d)
        if i < len(bars) and bars[i] == d:
            c["session_entries"] += 1
            continue
        c["non_session_entries"] += 1
        per_strategy[t["strategy_id"]] += 1
        try:
            wd = datetime.date.fromisoformat(d).weekday()
        except ValueError:
            wd = None
        # Order matters: a stamp AFTER the last available bar is a data-coverage problem, not a
        # weekend problem. Classifying it as "weekend" invents an impossible fill that never existed.
        if d > bars[-1]:
            c["after_data_end"] += 1
        elif wd is not None and wd >= 5:
            c["weekend_entries"] += 1
        else:
            c["holiday_gap_entries"] += 1
        gaps_by_class[cls].append(i - (bisect.bisect_left(bars, d) - 1) if i < len(bars) else None)
    classes = {}
    for cls, c in per_class.items():
        g = [x for x in gaps_by_class[cls] if x is not None]
        n = c["trades"]
        classes[cls] = {
            "trades": n, "session_entries": c["session_entries"],
            "non_session_entries": c["non_session_entries"],
            "non_session_pct": round(100.0 * c["non_session_entries"] / n, 2) if n else None,
            "weekend_entries": c["weekend_entries"], "holiday_gap_entries": c["holiday_gap_entries"],
            "after_data_end": c["after_data_end"],
            "median_bars_to_fill": statistics.median(g) if g else None,
            "max_bars_to_fill": max(g) if g else None,
        }
    worst = sorted(((s, per_strategy[s], per_strategy_n[s],
                     100.0 * per_strategy[s] / per_strategy_n[s]) for s in per_strategy),
                   key=lambda x: -x[3])[:10]
    impossible = {cls: v for cls, v in classes.items()
                  if cls not in CRYPTO and v["weekend_entries"] > 0}
    after_end = {cls: v["after_data_end"] for cls, v in classes.items() if v["after_data_end"]}
    payload = {
        "schema": "calendar-audit/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "method": "entry date matched against the symbol's own bar calendar; a stamp with no bar is a weekend or a holiday gap and the fill is the next bar",
        "trades_checked": len(trades), "trades_without_price_file": no_file,
        "by_class": classes,
        "worst_strategies_by_non_session_share": [
            {"strategy_id": s, "non_session": k, "trades": n, "pct": round(p, 2)} for s, k, n, p in worst],
        "impossible_weekend_entries": impossible,
        "stamps_after_data_end": after_end,
        "verdict": ("equity/FX weekend entries exist: %s - those fills are impossible as stamped"
                    % list(impossible) if impossible else
                    "no equity/FX strategy depends on a weekend entry; gaps are holidays only"),
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    for cls, v in sorted(classes.items(), key=lambda kv: -(kv[1]["non_session_pct"] or 0)):
        print("%-10s trades=%-6d non_session=%5.2f%% weekend=%-5d gap=%-5d median_bars=%s"
              % (cls, v["trades"], v["non_session_pct"] or 0, v["weekend_entries"],
                 v["holiday_gap_entries"], v["median_bars_to_fill"]))
    print("impossible (weekend, non-crypto):", list(impossible) or "none")
    print("stamps after the last bar:", after_end or "none")
    return 0

if __name__ == "__main__":
    sys.exit(main())
