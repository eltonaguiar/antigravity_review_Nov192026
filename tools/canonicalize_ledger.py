#!/usr/bin/env python3
"""Build the canonical trade ledger: dedupe exact rows, quarantine undated ones.

Output:
  docs/all_trades_canonical.json   -- one row per unique, dated trade
  docs/quarantine/undated_trades.json
  docs/quarantine/duplicate_trades.json

The accounting identity is enforced: raw == canonical + undated + duplicates.
Nothing is dropped silently; every removed row is written to quarantine.
"""
from __future__ import annotations
import argparse, collections, datetime, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
RAW = os.path.join(DOCS, "all_trades.json")
OUT = os.path.join(DOCS, "all_trades_canonical.json")
QD = os.path.join(DOCS, "quarantine")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def key(t):
    return (t.get("strategy_id"), t.get("symbol"), t.get("side"),
            t.get("entry_ts"), t.get("exit_ts"), t.get("net_pct"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    raw = json.load(open(RAW, encoding="utf-8"))
    dated, undated = [], []
    for t in raw:
        (dated if (t.get("entry_ts") and t.get("exit_ts")) else undated).append(t)

    seen, canonical, dups = set(), [], []
    for t in dated:
        k = key(t)
        if k in seen:
            dups.append(t)
        else:
            seen.add(k)
            canonical.append(t)

    identity_ok = len(raw) == len(canonical) + len(undated) + len(dups)
    payload = {
        "schema": "trades-canonical/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "source": {"path": RAW, "sha256": sha256(RAW)},
        "counts": {"raw": len(raw), "canonical": len(canonical),
                   "undated": len(undated), "duplicates": len(dups),
                   "identity_holds": identity_ok},
        "trades": canonical,
    }
    os.makedirs(QD, exist_ok=True)
    q_undated = {"schema": "trades-quarantine/v1", "reason": "missing entry_ts or exit_ts",
                 "count": len(undated),
                 "by_strategy": dict(collections.Counter(t.get("strategy_id") for t in undated).most_common()),
                 "trades": undated}
    q_dups = {"schema": "trades-quarantine/v1", "reason": "exact duplicate of an earlier row",
              "count": len(dups),
              "by_strategy": dict(collections.Counter(t.get("strategy_id") for t in dups).most_common()),
              "trades": dups}
    print("raw=%d canonical=%d undated=%d duplicates=%d identity=%s"
          % (len(raw), len(canonical), len(undated), len(dups), identity_ok))
    print("undated by strategy (top):", q_undated["by_strategy"] and list(q_undated["by_strategy"].items())[:5])
    if args.dry_run:
        print("dry run: nothing written")
        return 0 if identity_ok else 1
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    with open(os.path.join(QD, "undated_trades.json"), "w", encoding="utf-8") as fh:
        json.dump(q_undated, fh)
    with open(os.path.join(QD, "duplicate_trades.json"), "w", encoding="utf-8") as fh:
        json.dump(q_dups, fh)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")
    return 0 if identity_ok else 1

if __name__ == "__main__":
    sys.exit(main())
