#!/usr/bin/env python3
"""Find strategies whose recorded `side` contradicts the price move.

A row stamped LONG whose recorded net_pct has the opposite sign to the underlying price move is
either a short mislabelled, a sign error in the engine, or a strategy trading something other than
the symbol recorded. VOLTREND20 (4,412 rows, all stamped LONG, ~44% price-implied SHORT) is the case
that prompted this check. Large contradiction shares invalidate any recomputation that flips on `side`.
"""
from __future__ import annotations
import bisect, collections, csv, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = r"C:/Users/zerou/diag/edge/data"
OUT = os.path.join(DOCS, "side_sign_audit.json")
ALIAS = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD"}

def load(sym):
    s = ALIAS.get(sym, sym)
    p = os.path.join(DATA, s.replace("=X", "_X").replace("=F", "_F") + ".csv")
    if not os.path.exists(p):
        return None
    out = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            try:
                out.append((r["Date"][:10], float(r["Close"])))
            except (KeyError, TypeError, ValueError):
                continue
    return sorted(out) or None

def close_on(bars, dates, d):
    i = bisect.bisect_left(dates, d)
    return bars[i][1] if i < len(bars) else None

def main():
    trades = json.load(open(os.path.join(DOCS, "all_trades_canonical.json"), encoding="utf-8"))["trades"]
    cache, per = {}, collections.defaultdict(lambda: collections.Counter())
    for t in trades:
        sym = t["symbol"]
        if sym not in cache:
            cache[sym] = load(sym)
        bars = cache[sym]
        if not bars:
            continue
        dates = [b[0] for b in bars]
        e = close_on(bars, dates, t["entry_ts"][:10])
        x = close_on(bars, dates, t["exit_ts"][:10])
        if not e or not x or e <= 0:
            continue
        c = per[t["strategy_id"]]
        c["checked"] += 1
        raw = x / e - 1
        net = t["net_pct"]
        if abs(raw) < 1e-6 or abs(net) < 1e-9:
            c["flat"] += 1
            continue
        side = str(t.get("side") or "LONG").upper()
        # Compare against the return the STAMPED side predicts: a SHORT expects -raw.
        expected = raw if side.startswith("L") else -raw
        agrees = (expected > 0) == (net > 0)
        c["agrees" if agrees else "contradicts"] += 1
        c["stamped_" + ("LONG" if side.startswith("L") else "SHORT")] += 1
    rows = []
    for sid, c in per.items():
        n = c["agrees"] + c["contradicts"]
        if n < 20:
            continue
        share = 100.0 * c["contradicts"] / n
        rows.append({"strategy_id": sid, "n_checked": n, "contradicts": c["contradicts"],
                     "contradiction_pct": round(share, 1),
                     "stamped": {k[8:]: v for k, v in c.items() if k.startswith("stamped_")},
                     "label_suspect": share > 20.0})
    rows.sort(key=lambda r: -r["contradiction_pct"])
    sus = [r for r in rows if r["label_suspect"]]
    payload = {"schema": "side-sign-audit/v1",
               "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "method": "sign(net_pct) vs sign(close_to_close price move) per row; >20% contradiction marks the side label suspect",
               "strategies_checked": len(rows), "label_suspect": len(sus),
               "rows": rows,
               "summary": {"worst": rows[:5], "suspect_ids": [r["strategy_id"] for r in sus][:20]},
               "consequence": "a suspect label breaks any recomputation that flips returns on `side`; use price-implied sign instead"}
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print("checked %d strategies | suspect %d" % (len(rows), len(sus)))
    for r in rows[:8]:
        print("  %-32s %5.1f%% contradicts (n=%d, stamped %s)" % (r["strategy_id"], r["contradiction_pct"], r["n_checked"], r["stamped"]))
    return 0

if __name__ == "__main__":
    sys.exit(main())
