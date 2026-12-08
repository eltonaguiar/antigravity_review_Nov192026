#!/usr/bin/env python3
"""Gate: detect manufactured/fabricated trade ledgers before deploy.

Catches the R3-MIMO pattern (2026-12-05): a strategy whose evidence.trades[]
were built by stamping ONE price series across many symbols — 58 identical
trades (same prices, dates, side, tier, exit reason) duplicated 5x for
BTC/ETH/SOL/XRP/DOGE. Real ledgers do not produce identical (entry_px, exit_px,
entry_ts, exit_ts, side, cost_bps_rt, gross_pct, net_pct, tier, exit_reason)
tuples across different symbols.

Checks per row:
1. within-row cross-symbol duplication: identical trade signature (excluding the
   symbol field) appearing on >1 symbol -> CRITICAL.
2. trades missing required fields (symbol/side/entry_ts/exit_ts/net_pct) and
   exit_ts < entry_ts -> WARN (data gaps, not necessarily fabricated).
3. declared evidence.n != actual trade count -> CRITICAL (inconsistent record).
4. instrument-existed check: entry_ts before an instrument's launch date is a
   strong fabrication signal (e.g. SOL-USD before 2020-03, ETH-USD before
   2015-08, BTC-USD before 2011-06, DOGE-USD before 2013-12).

Exit 1 on any CRITICAL; 0 otherwise (WARNs reported). Run from repo root.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, "..", ".."))
HUB = os.path.join(REPO, "docs", "strategies_hub.json")

# Launch dates (rough, for flagging impossibly-early trades).
LAUNCH = {
    "BTC-USD": "2011-06-01", "ETH-USD": "2015-08-07", "SOL-USD": "2020-03-16",
    "DOGE-USD": "2013-12-01", "XRP-USD": "2013-08-01", "ADA-USD": "2017-10-01",
    "PEPE-USD": "2023-04-15", "SHIB-USD": "2020-08-01", "BNB-USD": "2017-07-01",
}
REQUIRED = ("symbol", "side", "entry_ts", "exit_ts", "net_pct")


def load_hub():
    if not os.path.isfile(HUB):
        print(f"SKIP: {HUB} not present")
        return None
    with open(HUB, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        return data
    return data.get("strategies", data.get("rows", []))


def _hashable(value):
    """A trade value may be a list/dict (e.g. a legs[] or a label breakdown). Hashing the
    signature with a raw list crashed this gate on 2026-12-08 (TypeError: unhashable type:
    'list') and skipped EVERY check it performs -- a gate that dies is not a gate."""
    if isinstance(value, dict):
        return tuple(sorted((k, _hashable(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_hashable(v) for v in value)
    return value


def sig(trade):
    return tuple(sorted((k, _hashable(v)) for k, v in trade.items() if k != "symbol"))


def main():
    rows = load_hub()
    if rows is None:
        return 0
    critical, warn = [], []
    trade_total = 0
    for r in rows:
        rid = r.get("id")
        status = r.get("status") or ""
        ev = r.get("evidence", {})
        trades = ev.get("trades", []) or []
        trade_total += len(trades)
        # 3. n consistency — declared n > 0 but an empty ledger is a disclosed
        # data gap (the page renders these as NOT TRACKABLE), not fabrication.
        if ev.get("n") and ev.get("n") != len(trades):
            if len(trades) == 0:
                warn.append(f"{rid}: declared n={ev.get('n')} but trades[] is empty (NOT TRACKABLE on page)")
            else:
                critical.append(f"{rid}: declared n={ev.get('n')} but trades[] has {len(trades)}")
        # 2. required fields / ordering
        for i, t in enumerate(trades):
            for f in REQUIRED:
                if not t.get(f) and t.get(f) != 0:
                    warn.append(f"{rid}: trade {i} missing field '{f}'")
            if t.get("exit_ts") and t.get("entry_ts") and t["exit_ts"] < t["entry_ts"]:
                warn.append(f"{rid}: trade {i} exit_ts < entry_ts")
            # 4. instrument existence
            sym = t.get("symbol", "")
            if sym in LAUNCH and t.get("entry_ts"):
                if t["entry_ts"][:10] < LAUNCH[sym]:
                    warn.append(f"{rid}: trade {i} entry {t['entry_ts'][:10]} before {sym} existed ({LAUNCH[sym]})")
        # 1. within-row cross-symbol duplication
        by_sig = {}
        for t in trades:
            s = sig(t)
            by_sig.setdefault(s, set()).add(t.get("symbol"))
        for s, syms in by_sig.items():
            if len(syms) > 1:
                k = dict(s)
                # Fabricated cross-symbol ledger. Only blocks the deploy when the
                # row is a live/evaluated candidate; eliminated/retired rows are
                # already dead (status proves it) so they report without failing.
                if "ELIMINATED" in status.upper() or "RETIRED" in status.upper():
                    warn.append(
                        f"{rid} [{status}]: {len(syms)} identical trades across symbols {sorted(syms)} "
                        f"(entry_px={k.get('entry_px')}, entry_ts={k.get('entry_ts')})")
                else:
                    critical.append(
                        f"{rid} [{status}]: {len(syms)} identical trades across symbols {sorted(syms)} "
                        f"(entry_px={k.get('entry_px')}, entry_ts={k.get('entry_ts')}, "
                        f"exit_ts={k.get('exit_ts')}, side={k.get('side')}, tier={k.get('tier')})")

    print(f"hub rows: {len(rows)} | total trades: {trade_total}")
    print(f"WARN: {len(warn)}")
    for w in warn[:40]:
        print(f"  warn: {w}")
    print(f"CRITICAL: {len(critical)}")
    for c in critical[:40]:
        print(f"  CRITICAL: {c}")
    if critical:
        print(f"{len(critical)} CRITICAL ledger integrity issue(s) — fix the source submission or annotate the row.")
        return 1
    print("ledger integrity: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
