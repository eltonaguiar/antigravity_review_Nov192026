#!/usr/bin/env python3
"""Effective sample size per strategy, and the fields written back into strategies.json.

Two defensible definitions of "how many independent trades is this really":
  n_nonoverlap  greedy by exit: accept a trade only if it opens at/after the last accepted exit
  n_eff_alt     n_total / mean concurrent open positions
When they disagree by more than 20% the row is CONTESTED: its sample size is not a single
number, so any floor (e.g. 200 non-overlapping trades) must report which definition it used.
"""
from __future__ import annotations
import bisect, collections, datetime, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
CANON = os.path.join(DOCS, "all_trades_canonical.json")
STRAT = os.path.join(DOCS, "strategies.json")
OUT = os.path.join(DOCS, "nonoverlap.json")
MIN_N = 30

def ts(s):
    return s

def compute(trades):
    by = collections.defaultdict(list)
    for t in trades:
        by[t["strategy_id"]].append((t["entry_ts"], t["exit_ts"]))
    out = {}
    for sid, iv in by.items():
        iv.sort()
        last_exit, keep = None, 0
        for a, b in iv:
            if last_exit is None or a >= last_exit:
                keep += 1
                last_exit = b
        events = []
        for a, b in iv:
            events.append((a, 1))
            events.append((b, -1))
        events.sort(key=lambda e: (e[0], -e[1]))
        cur = peak = 0
        acc = 0.0
        for _, d in events:
            cur += d
            peak = max(peak, cur)
            acc += cur
        mean_conc = acc / len(events) if events else 1.0
        mean_conc = max(mean_conc, 1.0)
        n = len(iv)
        eff = n / mean_conc
        contested = abs(eff - keep) / max(1.0, float(max(eff, keep))) > 0.20
        out[sid] = {"n_total": n, "n_nonoverlap": keep, "peak_concurrency": peak,
                    "mean_concurrency": round(mean_conc, 3),
                    "n_eff_alt": round(eff, 1), "contested": contested}
    return out

def main():
    trades = json.load(open(CANON, encoding="utf-8"))["trades"]
    per = compute(trades)
    rows = [dict(strategy_id=k, **v) for k, v in sorted(per.items())]
    below = sum(1 for r in rows if r["n_total"] >= MIN_N and r["n_nonoverlap"] < 200)
    contested = sum(1 for r in rows if r["n_total"] >= MIN_N and r["contested"])
    payload = {
        "schema": "nonoverlap/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "definitions": {
            "n_nonoverlap": "greedy by exit: accept a trade only if entry_ts >= previous accepted exit_ts",
            "n_eff_alt": "n_total / mean number of concurrently open trades",
            "contested": "the two definitions differ by more than 20%"},
        "rows": rows,
        "summary": {"strategies": len(rows),
                    "with_30plus_trades": sum(1 for r in rows if r["n_total"] >= MIN_N),
                    "below_200_nonoverlap": below,
                    "contested_count": contested},
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)

    strat = json.load(open(STRAT, encoding="utf-8"))
    touched = 0
    for r in strat.get("rows", []):
        v = per.get(r["id"])
        if not v:
            continue
        r["n_nonoverlap"] = v["n_nonoverlap"]
        r["mean_concurrency"] = v["mean_concurrency"]
        r["n_eff_alt"] = v["n_eff_alt"]
        r["overlap_contested"] = v["contested"]
        touched += 1
    strat["nonoverlap_source"] = "docs/nonoverlap.json"
    json.dump(strat, open(STRAT, "w", encoding="utf-8"), indent=2)
    print("strategies=%d touched=%d | 30plus=%d below200_nonoverlap=%d contested=%d"
          % (len(rows), touched, payload["summary"]["with_30plus_trades"], below, contested))
    top = sorted([r for r in rows if r["n_total"] >= MIN_N], key=lambda r: -r["n_total"])[:10]
    print("%-28s %6s %6s %8s %8s %s" % ("strategy", "n", "nonovl", "mean_conc", "n_eff", "contested"))
    for r in top:
        print("%-28s %6d %6d %8.2f %8.1f %s" % (r["strategy_id"], r["n_total"], r["n_nonoverlap"],
                                                 r["mean_concurrency"], r["n_eff_alt"], r["contested"]))
    return 0

if __name__ == "__main__":
    sys.exit(main())
