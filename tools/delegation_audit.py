#!/usr/bin/env python3
"""Audit whether dispatched subagents actually delivered files.

A worker's own "completed" line is not evidence. This walks the delegation transcripts, classifies
each task from its tail, and then checks whether every file path named in the transcript exists.
Usage: python tools/delegation_audit.py [--units c72dd8bc,9cb20787,...] [--all]
"""
from __future__ import annotations
import argparse, collections, datetime, glob, json, os, re, sys

DEFAULT_ROOT = r"C:/Users/zerou/AppData/Local/hermes/cache/delegation/live"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "docs", "subagent_delivery_audit_raw.json")
PATH = re.compile(r"(C:[\\/][^\s\"',\)\]]+\.(?:json|py|md|patch|yml|jsonl))")
FAIL = re.compile(r"http (429|402|404)|model_not_found|all models exhausted|operation interrupted|not processed")

def classify(text):
    tail = text[-2000:].lower()
    if FAIL.search(tail):
        return "failed"
    if "completed" in tail:
        return "completed"
    return "unknown"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--units", default="", help="comma separated delegation ids (without deleg_)")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    dirs = sorted(glob.glob(os.path.join(a.root, "deleg_*")), key=os.path.getmtime)
    want = {u.strip() for u in a.units.split(",") if u.strip()}
    if want:
        dirs = [d for d in dirs if os.path.basename(d)[len("deleg_"):] in want]
    rows = []
    for d in dirs:
        for lg in sorted(glob.glob(os.path.join(d, "task-*.log"))):
            t = open(lg, encoding="utf-8", errors="ignore").read()
            files = sorted(set(PATH.findall(t)))
            landed = [f for f in files if os.path.exists(f)]
            rows.append({"unit": os.path.basename(d), "task": os.path.basename(lg)[:-4],
                         "status": classify(t), "bytes": len(t),
                         "files_claimed": len(files), "files_on_disk": len(landed),
                         "landed": [os.path.basename(f) for f in landed][:8]})
    counts = dict(collections.Counter(r["status"] for r in rows))
    payload = {"schema": "subagent-delivery-audit-raw/v1",
               "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "units": len(dirs), "tasks": len(rows), "counts": counts,
               "pct_completed": round(100 * counts.get("completed", 0) / len(rows), 1) if rows else 0.0,
               "rows": rows}
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: payload[k] for k in ("units", "tasks", "counts", "pct_completed")}, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
