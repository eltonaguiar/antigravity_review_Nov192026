#!/usr/bin/env python3
"""Regime-conditional performance: does a strategy work in more than one market state?

States are defined EX ANTE from SPY only, with expanding thresholds so no observation uses a
threshold computed from the future:
  trend   close vs 200-day SMA
  vol     today's 20-day realised vol vs the MEDIAN of all realised vol up to that day
  state   one of trend_up_vol_lo, trend_up_vol_hi, trend_dn_vol_lo, trend_dn_vol_hi

Each trade is bucketed by the state on its ENTRY date. A strategy "passes" only when at least
two distinct states have n>=10 and a positive mean, which is the two-state gate the plan asks for.
"""
from __future__ import annotations
import collections, csv, datetime, json, math, os, random, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
SPY = r"C:/Users/zerou/diag/edge/data/SPY.csv"
CANON = os.path.join(DOCS, "all_trades_canonical.json")
OUT = os.path.join(DOCS, "regime_table.json")
MIN_N, MIN_CELL, BOOT, SEED = 30, 10, 1000, 42

def load_spy():
    rows = []
    with open(SPY, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append((r["Date"][:10], float(r["Close"])))
            except (KeyError, TypeError, ValueError):
                continue
    rows.sort()
    return rows

def build_states(px):
    """date -> state, using expanding (point-in-time) thresholds."""
    closes = [c for _, c in px]
    vols, states = [], {}
    for i, (date, close) in enumerate(px):
        if i >= 20:
            rets = [math.log(closes[j] / closes[j - 1]) for j in range(i - 19, i + 1)
                    if closes[j - 1] > 0]
            if len(rets) > 1 and statistics.pstdev(rets) > 0:
                vols.append((date, statistics.pstdev(rets) * math.sqrt(252)))
        if i < 220:
            continue
        sma = sum(closes[i - 199:i + 1]) / 200.0
        if len(vols) < 60:
            continue
        vol_now = vols[-1][1]
        median_vol = statistics.median(v for _, v in vols)
        trend = "up" if close > sma else "dn"
        vstate = "vol_hi" if vol_now > median_vol else "vol_lo"
        states[date] = "trend_%s_%s" % (trend, vstate)
    return states

def state_for(states, date, keys):
    if date in states:
        return states[date]
    j = bisect_left(keys, date) - 1
    return states[keys[j]] if j >= 0 else None

def boot_ci(vals):
    if len(vals) < 5:
        return (None, None)
    rnd = random.Random(SEED)
    n = len(vals)
    means = sorted(statistics.mean([vals[rnd.randrange(n)] for _ in range(n)]) for _ in range(BOOT))
    return (round(means[int(0.025 * BOOT)], 4), round(means[int(0.975 * BOOT) - 1], 4))

def main():
    px = load_spy()
    states = build_states(px)
    keys = sorted(states)
    trades = json.load(open(CANON, encoding="utf-8"))["trades"]
    per = collections.defaultdict(lambda: collections.defaultdict(list))
    unclassified = 0
    for t in trades:
        s = state_for(states, (t.get("entry_ts") or "")[:10], keys)
        if s is None:
            unclassified += 1
            continue
        per[t["strategy_id"]][s].append(float(t["net_pct"]))
    rows, passing = [], 0
    for sid, cells in per.items():
        n_total = sum(len(v) for v in cells.values())
        if n_total < MIN_N:
            continue
        out, positive = {}, 0
        for s, vals in sorted(cells.items()):
            lo, hi = boot_ci(vals)
            mean = statistics.mean(vals)
            # A cell counts only when its bootstrap CI excludes zero. Counting mean>0 alone
            # lets a coin flip pass, which is how a regime gate becomes decorative.
            if len(vals) >= MIN_CELL and lo is not None and lo > 0:
                positive += 1
            out[s] = {"n": len(vals), "mean": round(mean, 4), "ci_lo": lo, "ci_hi": hi}
        ok = positive >= 2
        passing += int(ok)
        rows.append({"strategy_id": sid, "n_total": n_total, "states": out,
                     "positive_states": positive, "passes_two_state_gate": ok})
    rows.sort(key=lambda r: -r["n_total"])
    payload = {
        "schema": "regime/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "regime_definitions": {
            "trend": "SPY close vs its 200-day SMA",
            "vol": "20-day realised vol vs the expanding median of that series (point in time)",
            "bucket": "state on the trade's entry date",
            "gate": "two states with n>=%d and bootstrap CI lower bound above zero" % MIN_CELL},
        "coverage": {"states": len(states), "first_state_date": keys and keys[0],
                     "trades_unclassified": unclassified},
        "rows": rows,
        "summary": {"strategies": len(rows), "passing": passing,
                    "failing": len(rows) - passing},
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)
    print("states=%d first=%s | strategies=%d passing=%d failing=%d | unclassified trades=%d"
          % (len(states), keys and keys[0], len(rows), passing, len(rows) - passing, unclassified))
    for r in rows[:5]:
        print("\n%s  n=%d  positive_states=%d  pass=%s"
              % (r["strategy_id"], r["n_total"], r["positive_states"], r["passes_two_state_gate"]))
        for s, c in r["states"].items():
            print("   %-22s n=%-5d mean=%+7.3f  ci=[%s, %s]" % (s, c["n"], c["mean"], c["ci_lo"], c["ci_hi"]))
    return 0

from bisect import bisect_left
if __name__ == "__main__":
    sys.exit(main())
