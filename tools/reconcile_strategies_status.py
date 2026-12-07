#!/usr/bin/env python3
"""Stamp the hub's QUARANTINED status onto docs/strategies.json, and refuse to let them drift.

docs/strategies.json recomputes each row's status from its own ledger ("status_source": "computed from
ledger") and therefore has no concept of the price-identity quarantine that the hub applies. Measured
2026-12-07: exactly four rows disagreed, and all four were the quarantined ones -
ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev.

Left alone the two artifacts quietly contradict each other: the hub says QUARANTINED, the export says
OBSERVE/ACCUMULATING/ELIMINATED, and a reader picking up the export cannot tell a row withheld for bad
prices from one that merely ranks low. This tool closes that specific gap and nothing else - it copies
status only for rows the hub marks QUARANTINED, leaves every other field untouched, and records why.

    python tools/reconcile_strategies_status.py            # apply
    python tools/reconcile_strategies_status.py --check    # exit 1 if any quarantined row is unmasked
"""
from __future__ import annotations
import argparse, json, os, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
EXPORT = os.path.join(DOCS, "strategies.json")


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def reconcile(hub, export):
    hub_rows = {r.get("id"): r for r in hub.get("strategies") or []}
    quarantined = {k: v for k, v in hub_rows.items() if (v.get("status") or "").upper() == "QUARANTINED"}
    changes = []
    for row in export.get("rows") or export.get("strategies") or []:
        rid = row.get("id")
        if rid not in quarantined:
            continue
        if (row.get("status") or "").upper() == "QUARANTINED":
            continue
        changes.append({"id": rid, "from": row.get("status"), "to": "QUARANTINED",
                        "status_source_before": row.get("status_source"),
                        "ladder_recomputed": row.get("ladder_recomputed")})
        row["status"] = "QUARANTINED"
        row["status_source"] = "hub quarantine (price identity failed); ledger ladder would have said %s" % (
            row.get("ladder_recomputed") or "unknown")
    rows = export.get("rows") or export.get("strategies") or []
    counts = Counter((r.get("status") or "") for r in rows)
    export["counts"] = dict(sorted(counts.items()))
    export["quarantine_reconciled"] = {
        "from_hub": os.path.basename(HUB),
        "hub_generated_at": hub.get("generated_at"),
        "rows_stamped": [c["id"] for c in changes],
        "rule": "only rows the hub marks QUARANTINED are stamped; every other field is untouched",
    }
    return changes, dict(counts)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 if the export disagrees with the hub's quarantine")
    ap.add_argument("--report", default=os.path.join(DOCS, "review_2026-12-07", "strategies_json_quarantine_reconcile.json"))
    a = ap.parse_args(argv)
    hub, export = load(HUB), load(EXPORT)
    # dry run first so --check never writes
    probe = json.loads(json.dumps(export))
    changes, counts = reconcile(hub, probe)
    if a.check:
        print("OK: no unmasked quarantined rows" if not changes else
              "FAIL: %d quarantined row(s) unmasked: %s" % (len(changes), [c["id"] for c in changes]))
        return 0 if not changes else 1
    if changes:
        reconcile(hub, export)
        with open(EXPORT, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(export, fh, indent=1)
    os.makedirs(os.path.dirname(a.report), exist_ok=True)
    with open(a.report, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"schema": "strategies-quarantine-reconcile/1",
                   "hub": os.path.relpath(HUB, ROOT), "export": os.path.relpath(EXPORT, ROOT),
                   "hub_generated_at": hub.get("generated_at"),
                   "rows_stamped": changes, "counts_after": counts}, fh, indent=1)
    print("stamped %d row(s): %s" % (len(changes), [c["id"] for c in changes]) if changes else "nothing to stamp")
    print("counts after:", counts)
    print("report:", os.path.relpath(a.report, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
