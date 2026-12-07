#!/usr/bin/env python3
"""Find strategies whose recorded `side` contradicts the price move.

A row stamped LONG whose recorded net_pct has the opposite sign to the underlying price move is
either a short mislabelled, a sign error in the engine, or a strategy trading something other than
the symbol recorded. VOLTREND20 (4,412 rows, all stamped LONG, ~44% price-implied SHORT) is the case
that prompted this check. Large contradiction shares invalidate any recomputation that flips on `side`.

PRICE RESOLUTION: both stamps must fall on an EXACT bar in the symbol's own cache. The earlier version
used bisect_left with no exact-date check, so a stamp before the cache start resolved to bar 0 - a bar
in the FUTURE (measured: 168/1500 sampled trades, median 1,161 days, max 8,736 days away), and a stamp
after the cache end resolved to the last bar. Those trades are now skipped and counted instead of
being silently folded into `flat`. Same-day entry/exit trades are also counted separately: a
close-to-close sign test cannot judge them, and they are 23% of the ledger.
"""
from __future__ import annotations
import collections, csv, datetime, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = r"C:/Users/zerou/diag/edge/data"
OUT = os.path.join(DOCS, "side_sign_audit.json")
ALIAS = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD"}
MIN_N = 20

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

def input_consistency(canonical_path, trades):
    """Compare per-strategy LONG/SHORT presence with the TRACKED export when both exist.

    The untracked canonical ledger is regenerated locally and can be stale: an artifact built at
    04:51Z published VOLTREND20 as 4,391 rows all stamped LONG (44.2% contradicting), while the
    tracked docs/all_trades.json has carried 2,439 LONG / 1,973 SHORT all along. A strategy that
    has SHORT rows in the tracked export but none in the canonical input is a stale-input signal,
    so it is recorded on the payload instead of being trusted silently.
    """
    other = os.path.join(DOCS, "all_trades.json")
    if os.path.abspath(canonical_path) == os.path.abspath(other) or not os.path.exists(other):
        return None
    blob = json.load(open(other, encoding="utf-8"))
    alt = blob["trades"] if isinstance(blob, dict) else blob

    def prof(ts):
        d = collections.defaultdict(lambda: collections.Counter())
        for t in ts:
            d[t.get("strategy_id")][str(t.get("side") or "LONG").upper()[:1]] += 1
        return d
    a, b = prof(trades), prof(alt)
    shared = set(a) & set(b)
    bad = sorted(sid for sid in shared if (a[sid]["S"] == 0) != (b[sid]["S"] == 0))
    return {"compared_with": "docs/all_trades.json",
            "compared_strategies": len(shared),
            "side_presence_disagreements": bad[:20],
            "n_disagreements": len(bad),
            "n_trades_input": len(trades), "n_trades_export": len(alt)}


def load(sym):
    """Return (close_by_date, sorted_dates) or None when the symbol has no price file."""
    s = ALIAS.get(sym, sym)
    p = os.path.join(DATA, s.replace("=X", "_X").replace("=F", "_F") + ".csv")
    if not os.path.exists(p):
        return None
    by_date = {}
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for r in csv.DictReader(fh):
            try:
                d = r["Date"][:10]
                c = float(r["Close"])
                datetime.date.fromisoformat(d)
            except (KeyError, TypeError, ValueError):
                continue
            by_date[d] = c
    if not by_date:
        return None
    return by_date, sorted(by_date)


def close_on(by_date, dates, d):
    """Close at the exact stamped bar. Returns (close, skip_reason); reason is None on success.

    Never clamps: an out-of-cache stamp is a skip, not a value from the nearest edge bar."""
    c = by_date.get(d)
    if c is not None:
        return c, None
    if d < dates[0]:
        return None, "pre_cache"
    if d > dates[-1]:
        return None, "post_cache"
    return None, "no_exact_bar"


def main():
    path = ledger_path()
    trades = json.load(open(path, encoding="utf-8"))["trades"]
    in_stamp = input_stamp(path)
    consistency = input_consistency(path, trades)
    if consistency and consistency["n_disagreements"]:
        print("WARN stale-input: %d strategy(s) disagree with the tracked export on side presence: %s"
              % (consistency["n_disagreements"], consistency["side_presence_disagreements"]))
    cache = {}
    per = collections.defaultdict(collections.Counter)
    skipped = collections.Counter()
    for t in trades:
        sym = t["symbol"]
        sid = t["strategy_id"]
        if sym not in cache:
            cache[sym] = load(sym)
        got = cache[sym]
        c = per[sid]
        if not got:
            c["no_price_file"] += 1
            skipped["no_price_file"] += 1
            continue
        by_date, dates = got
        e_d, x_d = t["entry_ts"][:10], t["exit_ts"][:10]
        e, er = close_on(by_date, dates, e_d)
        x, xr = close_on(by_date, dates, x_d)
        if er or xr:
            reason = er or xr
            c[reason] += 1
            skipped[reason] += 1
            if er and xr and er != xr:
                skipped["both_out_of_cache"] += 1
            continue
        if e <= 0:
            c["bad_price"] += 1
            skipped["bad_price"] += 1
            continue
        if e_d == x_d:
            c["same_day"] += 1
            skipped["same_day"] += 1
            continue
        raw = x / e - 1.0
        net = t["net_pct"]
        if abs(raw) < 1e-6:
            c["flat_move"] += 1
            skipped["flat_move"] += 1
            continue
        if abs(net) < 1e-9:
            c["flat_net"] += 1
            skipped["flat_net"] += 1
            continue
        side = str(t.get("side") or "LONG").upper()
        # Compare against the return the STAMPED side predicts: a SHORT expects -raw.
        expected = raw if side.startswith("L") else -raw
        agrees = (expected > 0) == (net > 0)
        c["agrees" if agrees else "contradicts"] += 1
        c["stamped_" + ("LONG" if side.startswith("L") else "SHORT")] += 1

    rows, small = [], []
    for sid, c in per.items():
        n = c["agrees"] + c["contradicts"]
        if n < MIN_N:
            small.append(sid)
            continue
        share = 100.0 * c["contradicts"] / n
        rows.append({
            "strategy_id": sid, "n_checked": n, "contradicts": c["contradicts"],
            "contradiction_pct": round(share, 1),
            "stamped": {k[8:]: v for k, v in c.items() if k.startswith("stamped_")},
            "label_suspect": share > 20.0,
            "unmeasurable": {k: c[k] for k in
                             ("same_day", "flat_move", "flat_net", "pre_cache", "post_cache",
                              "no_exact_bar", "no_price_file", "bad_price") if c[k]},
        })
    rows.sort(key=lambda r: -r["contradiction_pct"])
    sus = [r for r in rows if r["label_suspect"]]
    payload = {
        "schema": "side-sign-audit/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "method": ("sign(net_pct) vs sign(close-to-close price move) per row, both stamps resolved to an "
                   "EXACT bar in the symbol's own cache (no edge clamping); >20% contradiction marks the "
                   "side label suspect"),
        "price_resolution": {"exact_bar_required": True, "clamp_pre_cache_to_first_bar": False,
                             "note": "pre-cache/post-cache/no-exact-bar stamps are skipped, never valued at an edge bar"},
        "inputs": dict(in_stamp, consistency=consistency),
        "strategies_checked": len(rows),
        "strategies_below_min_n": len(small),
        "min_n": MIN_N,
        "label_suspect": len(sus),
        "trades": {"total": len(trades), "measurable": sum(r["n_checked"] for r in rows),
                   "skipped": dict(skipped)},
        "rows": rows,
        "summary": {"worst": rows[:5], "suspect_ids": [r["strategy_id"] for r in sus][:20]},
        "consequence": ("a suspect label breaks any recomputation that flips returns on `side`; "
                        "use price-implied sign instead. same_day rows (entry date == exit date) are "
                        "unmeasurable by a close-to-close test and are reported, not scored"),
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print("checked %d strategies | suspect %d | skipped %s" % (len(rows), len(sus), dict(skipped)))
    for r in rows[:8]:
        print("  %-32s %5.1f%% contradicts (n=%d, stamped %s)" % (
            r["strategy_id"], r["contradiction_pct"], r["n_checked"], r["stamped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
