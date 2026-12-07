#!/usr/bin/env python3
"""Which fill convention does the ledger actually obey?

The audit question is not "is the ledger profitable" but "could those trades have been filled".
We cannot see entry prices, only dates and net_pct, so we test the date conventions against the
price series and see which one reproduces the recorded returns:

  A same_bar_close   entry at the CLOSE of entry_ts, exit at the CLOSE of exit_ts   (look-ahead)
  B next_open        entry at the OPEN of the first bar strictly after entry_ts,
                     exit at the OPEN of the first bar strictly after exit_ts      (tradeable)
  C mixed            entry next_open, exit at the CLOSE of exit_ts

A ledger that only reconciles under A is measuring a price nobody could have traded. A ledger that
reconciles under B is at least internally consistent with a fillable convention.

STAMP RESOLUTION: every resolved bar must sit within MAX_GAP_DAYS of the stamp it replaces. Without
that guard a pre-cache stamp resolved to bar 0 (a bar in the future; measured 168/1500 sampled trades,
median 1,161 days, max 8,736 days) and a post-cache stamp silently reused the last bar. Those trades
are now skipped and counted by reason, not scored.
"""
from __future__ import annotations
import bisect, collections, csv, datetime, hashlib, json, os, random, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = r"C:/Users/zerou/diag/edge/data"
OUT = os.path.join(DOCS, "execution_sim.json")
SAMPLE = int(os.environ.get("SAMPLE", "1500"))
SEED = 7
TOL_BPS = 25.0
MAX_GAP_DAYS = 7

def ledger_path():
    """Prefer the canonical ledger; fall back to the tracked export when it is absent.

    docs/all_trades_canonical.json is gitignored (29.6 MB derived file), so an artifact built from it
    cannot be reproduced from the repo and can go stale silently. Both files are stamped into the
    payload (sha256 + row count) so a reader can tell which input produced the numbers.
    """
    for name in ("all_trades_canonical.json", "all_trades.json"):
        p = os.path.join(DOCS, name)
        if os.path.exists(p):
            return p
    raise SystemExit("no ledger under %s" % DOCS)


def input_stamp(path):
    st = os.stat(path)
    return {"path": os.path.relpath(path, ROOT).replace("\\", "/"),
            "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
            "bytes": st.st_size,
            "mtime_utc": datetime.datetime.fromtimestamp(st.st_mtime, datetime.timezone.utc).isoformat(timespec="seconds")}


def _day(s):
    return datetime.date.fromisoformat(s)


def load(sym):
    p = os.path.join(DATA, sym.replace("=X", "_X").replace("=F", "_F") + ".csv")
    if not os.path.exists(p):
        return None
    rows = []
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append((r["Date"][:10], float(r["Open"]), float(r["High"]),
                             float(r["Low"]), float(r["Close"])))
            except (KeyError, TypeError, ValueError):
                continue
    rows.sort()
    return rows or None


def at_or_after(dates, d):
    """Index + gap of the first bar at or after d. Returns (idx, skip_reason)."""
    i = bisect.bisect_left(dates, d)
    if i >= len(dates):
        return None, "post_cache"
    if d < dates[0]:
        return None, "pre_cache"
    if (_day(dates[i]) - _day(d)).days > MAX_GAP_DAYS:
        return None, "gap_too_wide"
    return i, None


def strictly_after(dates, d):
    i = bisect.bisect_right(dates, d)
    if i >= len(dates):
        return None, "post_cache"
    if d < dates[0]:
        return None, "pre_cache"
    if (_day(dates[i]) - _day(d)).days > MAX_GAP_DAYS:
        return None, "gap_too_wide"
    return i, None


def at_or_before(dates, d):
    i = bisect.bisect_right(dates, d) - 1
    if i < 0:
        return None, "pre_cache"
    if (_day(d) - _day(dates[i])).days > MAX_GAP_DAYS:
        return None, "stale_bar"
    return i, None


def main():
    path = ledger_path()
    trades = json.load(open(path, encoding="utf-8"))["trades"]
    in_stamp = input_stamp(path)
    random.seed(SEED)
    sample = random.sample(trades, min(SAMPLE, len(trades)))
    cache, res = {}, collections.defaultdict(list)
    skipped = collections.Counter()
    skip_by_conv = collections.defaultdict(collections.Counter)
    for t in sample:
        sym = t["symbol"]
        if sym not in cache:
            cache[sym] = load(sym)
        bars = cache[sym]
        if not bars:
            skipped["no_price_file"] += 1
            continue
        dates = [b[0] for b in bars]
        e_d, x_d = t["entry_ts"][:10], t["exit_ts"][:10]
        net = float(t["net_pct"])
        short = str(t.get("side") or "LONG").upper().startswith("SHORT")
        iA, rA1 = at_or_after(dates, e_d)
        jA, rA2 = at_or_before(dates, x_d)
        if iA is None or jA is None:
            skip_by_conv["A_same_bar_close"][rA1 or rA2] += 1
        elif jA <= iA:
            skip_by_conv["A_same_bar_close"]["zero_window"] += 1
        else:
            g = (bars[jA][4] / bars[iA][4] - 1) * 100
            res["A_same_bar_close"].append(((-g if short else g) - net) * 100)
        iB, rB1 = strictly_after(dates, e_d)
        jB, rB2 = strictly_after(dates, x_d)
        if iB is None or jB is None:
            skip_by_conv["B_next_open"][rB1 or rB2] += 1
        elif jB <= iB:
            skip_by_conv["B_next_open"]["zero_window"] += 1
        else:
            g = (bars[jB][1] / bars[iB][1] - 1) * 100
            res["B_next_open"].append(((-g if short else g) - net) * 100)
            if jB - 1 > iB:
                g2 = (bars[jB - 1][4] / bars[iB][1] - 1) * 100
                res["C_mixed"].append(((-g2 if short else g2) - net) * 100)
            else:
                skip_by_conv["C_mixed"]["zero_window"] += 1
    out = {}
    for k in ("A_same_bar_close", "B_next_open", "C_mixed"):
        gaps = res[k]
        within = sum(1 for g in gaps if abs(g) <= TOL_BPS)
        out[k] = {"matched": len(gaps),
                  "within_25bps": within,
                  "within_pct": round(100 * within / len(gaps), 1) if gaps else None,
                  "median_gap_bps": round(statistics.median(gaps), 1) if gaps else None,
                  "share_impossible_over_200bps": round(
                      100 * sum(1 for g in gaps if abs(g) > 200) / len(gaps), 1) if gaps else None}
    best = max(out, key=lambda k: out[k]["within_pct"] or 0)
    payload = {"schema": "execution-sim/v1",
               "inputs": in_stamp,
               "sampled": len(sample), "sample_seed": SEED, "skipped": dict(skipped),
               "skipped_by_convention": {k: dict(v) for k, v in skip_by_conv.items()},
               "tolerance_bps": TOL_BPS,
               "stamp_resolution": {"max_gap_days": MAX_GAP_DAYS,
                                    "pre_cache_bar0_clamp": False,
                                    "post_cache_last_bar_reuse": False},
               "conventions": out,
               "best_fit_convention": best,
               "verdict": ("ledger reconciles only under %s, which is a look-ahead price; the tradeable "
                           "convention %s reconciles at %s%%" % (best,
                           "B_next_open", out["B_next_open"]["within_pct"])
                           if best == "A_same_bar_close" else
                           "ledger reconciles under a tradeable convention (%s)" % best)}
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
