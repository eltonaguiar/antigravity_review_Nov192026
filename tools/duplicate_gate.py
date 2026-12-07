#!/usr/bin/env python3
"""Duplicate-ledger gate, keyed on ECONOMIC fields.

WHY THIS IS NOT A DICT HASH:
    An earlier pass cleared duplicates by hashing whole trade dicts and concluded there were none.
    That was wrong. Duplicates hide behind schema drift: exit_reason case differs ("HOLD" vs "hold")
    and the direction field is sometimes "side" and sometimes "direction". A whole-dict hash sees
    two different dicts; the economics are identical.

    So the signature is built ONLY from (symbol, entry_ts, exit_ts, entry_px, exit_px, net_pct),
    normalised: symbol upper/stripped, timestamps to YYYY-MM-DD, numbers rounded.

A second signature ignores net_pct. Pairs that match on prices but NOT on net_pct are the same
trades re-priced under a different cost model - a separate and important class, because it means
the two rows are the same strategy graded under two cost assumptions.
"""
import hashlib, json, os, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LEDGERS = os.environ.get("LEDGERS", r"C:/Users/zerou/diag/tournament/investigation/deepdive_v2/ledgers")
OUT_JSON = os.path.join(REPO, "docs", "duplicate_report.json")
OUT_MD = os.path.join(REPO, "docs", "duplicate_report.md")

ECON = ("symbol", "entry_ts", "exit_ts", "entry_px", "exit_px", "net_pct")
PRICE = ("symbol", "entry_ts", "exit_ts", "entry_px", "exit_px")


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10]).isoformat()
    except Exception:
        return str(s)


def _norm(t, keys):
    parts = []
    for k in keys:
        v = t.get(k)
        if k == "symbol":
            v = str(v).upper().strip() if v is not None else ""
        elif k.endswith("_ts"):
            v = _d(v)
        elif isinstance(v, (int, float)):
            v = round(float(v), 6)
        parts.append(str(v))
    return tuple(parts)


def signature(trades, keys):
    rows = sorted(_norm(t, keys) for t in trades)
    h = hashlib.sha256()
    for r in rows:
        h.update("|".join(r).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def load():
    led = {}
    census = {"loaded": 0, "no_trades": 0, "parse_error": 0}
    for f in sorted(os.listdir(LEDGERS)):
        if not f.endswith(".json"):
            continue
        rid = f[:-5]
        try:
            d = json.load(open(os.path.join(LEDGERS, f), encoding="utf-8"))
        except Exception:
            census["parse_error"] += 1
            continue
        tr = [t for t in (d.get("trades") or [])
              if t.get("symbol") and isinstance(t.get("entry_px"), (int, float))
              and isinstance(t.get("exit_px"), (int, float)) and isinstance(t.get("net_pct"), (int, float))
              and t.get("entry_ts") and t.get("exit_ts")]
        if not tr:
            census["no_trades"] += 1
            continue
        led[rid] = (d, tr)
        census["loaded"] += 1
    return led, census


def main():
    led, census = load()
    by_econ, by_price = {}, {}
    for rid, (d, tr) in led.items():
        by_econ.setdefault(signature(tr, ECON), []).append(rid)
        by_price.setdefault(signature(tr, PRICE), []).append(rid)

    dup_sets = []
    for sig, members in by_econ.items():
        if len(members) > 1:
            members = sorted(members)
            base = led[members[0]][1]
            exact = 0
            for other in members[1:]:
                a = sorted(_norm(t, ECON) for t in base)
                b = sorted(_norm(t, ECON) for t in led[other][1])
                exact = sum(1 for x, y in zip(a, b) if x == y)
            # what non-economic fields differ?
            diffs = set()
            for other in members[1:]:
                for ta, tb in zip(base, led[other][1]):
                    for k in set(ta) | set(tb):
                        if k in ECON:
                            continue
                        if ta.get(k) != tb.get(k):
                            diffs.add(k)
            dup_sets.append({"canonical_id": members[0], "members": members,
                             "trades_each": [len(led[m][1]) for m in members],
                             "exact_economic_matches": exact,
                             "non_economic_fields_that_differ": sorted(diffs),
                             "class": (led[members[0]][0].get("asset_class") or "?").upper(),
                             "statuses": [led[m][0].get("status") for m in members]})

    repriced = []
    for sig, members in by_price.items():
        if len(members) > 1 and len({signature(led[m][1], ECON) for m in members}) > 1:
            repriced.append({"members": sorted(members),
                             "trades_each": [len(led[m][1]) for m in members]})

    total_dup = sum(len(s["members"]) - 1 for s in dup_sets)
    payload = {"generated": "2026-12-07",
               "method": "economic-field sha256 (schema-normalised); whole-dict hashing is known to miss these",
               "source": LEDGERS, "census": census,
               "duplicate_sets": dup_sets, "repriced_sets": repriced,
               "summary": {"n_ledgers": len(led), "n_sets": len(dup_sets),
                           "n_redundant_ledgers": total_dup,
                           "total_duplicate_trades": sum(sum(s["trades_each"]) - s["trades_each"][0] for s in dup_sets),
                           "n_repriced_sets": len(repriced)}}
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(payload, open(OUT_JSON, "w", encoding="utf-8"), indent=1)

    L = ["# Duplicate-ledger report\n", "Generated 2026-12-07.\n",
         "Keyed on ECONOMIC fields (symbol, entry_ts, exit_ts, entry_px, exit_px, net_pct), "
         "because whole-dict hashing misses duplicates that differ only by schema drift "
         "(`exit_reason` case, `side` vs `direction`).\n",
         f"- Ledgers scanned: {len(led)}", f"- Duplicate sets: {len(dup_sets)}",
         f"- Redundant ledgers: {total_dup}",
         f"- Duplicate trades: {payload['summary']['total_duplicate_trades']}",
         f"- Same trades re-priced under a different cost model: {len(repriced)} set(s)\n"]
    if dup_sets:
        L.append("| Canonical | Members | Trades each | Exact economic matches | Non-economic fields that differ |")
        L.append("|---|---|---|---|---|")
        for s in dup_sets:
            L.append(f"| {s['canonical_id']} | {', '.join(s['members'])} | {s['trades_each']} | "
                     f"{s['exact_economic_matches']} | {', '.join(s['non_economic_fields_that_differ']) or '-'} |")
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(L))

    print("=" * 74)
    print(f"ledgers {len(led)}   duplicate sets {len(dup_sets)}   redundant {total_dup}   dup trades {payload['summary']['total_duplicate_trades']}")
    for s in dup_sets:
        print(f"  {s['canonical_id']:32s} = {', '.join(m for m in s['members'][1:]):24s} trades={s['trades_each']} diffs={s['non_economic_fields_that_differ']}")
    if repriced:
        print(f"\nre-priced (same prices, different net_pct): {len(repriced)}")
        for r in repriced[:6]:
            print("  ", r["members"], r["trades_each"])
    print(f"\nwrote {OUT_JSON} and {OUT_MD}")


if __name__ == "__main__":
    main()
