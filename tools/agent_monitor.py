#!/usr/bin/env python3
"""Monitor live agent work: my subagents, their artifacts, and COMS seat activity.

Three questions, answered from disk so the answer cannot be a self-report:
  1. Which delegation tasks are still writing? (transcript mtime + size)
  2. Which promised artifacts exist, and do they change? (mtime + size)
  3. Is anyone else active on COMS? (BOARD.md mtime + newest note topic age)

Usage:
  python tools/agent_monitor.py                     # human summary
  python tools/agent_monitor.py --json out.json     # machine summary
  python tools/agent_monitor.py --stall-minutes 8   # stall threshold (default 8)
"""
from __future__ import annotations
import argparse, datetime, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIVE = r"C:/Users/zerou/AppData/Local/hermes/cache/delegation/live"
BOARD = r"E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/BOARD.md"
OUT = os.path.join(ROOT, "docs", "agent_monitor.json")

# units worth watching; artifacts are what "delivered" means here
WATCH = {
    "deleg_433eb7fb": ["docs/convention_stats__equity_etf.json", "docs/convention_stats__crypto.json"],
    "deleg_8ecbbea2": ["docs/strategies_quality.json", "docs/convention_class_verdicts__b.json"],
    "deleg_5cfa5395": ["docs/convention_recompute__paid.json"],
}

def age_min(path):
    return (datetime.datetime.now().timestamp() - os.path.getmtime(path)) / 60.0

def unit_state(uid, artifacts, stall_minutes):
    d = os.path.join(LIVE, uid)
    tasks = []
    for log in sorted(glob.glob(os.path.join(d, "task-*.log"))):
        txt = open(log, encoding="utf-8", errors="ignore").read()
        tail = txt[-1200:].lower()
        if "http 429" in tail or "model_not_found" in tail or "all models exhausted" in tail or "http 404" in tail:
            state = "failed"
        elif "completed" in tail:
            state = "completed"
        elif age_min(log) < stall_minutes:
            state = "writing"
        else:
            state = "stalled"
        tasks.append({"task": os.path.basename(log)[:-4], "state": state,
                      "log_age_min": round(age_min(log), 1), "log_bytes": len(txt)})
    arts = []
    for a in artifacts:
        p = os.path.join(ROOT, a.replace("/", os.sep))
        arts.append({"path": a, "exists": os.path.exists(p),
                     "bytes": os.path.getsize(p) if os.path.exists(p) else 0,
                     "age_min": round(age_min(p), 1) if os.path.exists(p) else None})
    return {"unit": uid, "tasks": tasks, "artifacts": arts,
            "delivered": sum(1 for x in arts if x["exists"]), "expected": len(arts)}

def coms_state():
    if not os.path.exists(BOARD):
        return {"board": None}
    return {"board": {"age_min": round(age_min(BOARD), 1), "bytes": os.path.getsize(BOARD)}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--stall-minutes", type=int, default=8)
    a = ap.parse_args()
    units = [unit_state(u, arts, a.stall_minutes) for u, arts in WATCH.items()]
    payload = {"schema": "agent-monitor/v1",
               "at": datetime.datetime.now().isoformat(timespec="seconds"),
               "stall_minutes": a.stall_minutes,
               "units": units, "coms": coms_state(),
               "summary": {
                   "units_watched": len(units),
                   "tasks_writing": sum(1 for u in units for t in u["tasks"] if t["state"] == "writing"),
                   "tasks_stalled": sum(1 for u in units for t in u["tasks"] if t["state"] == "stalled"),
                   "tasks_failed": sum(1 for u in units for t in u["tasks"] if t["state"] == "failed"),
                   "artifacts_delivered": sum(u["delivered"] for u in units),
                   "artifacts_expected": sum(u["expected"] for u in units)},
               "alert": None}
    s = payload["summary"]
    if s["tasks_stalled"]:
        payload["alert"] = "%d task(s) stalled past %d min with no log growth" % (s["tasks_stalled"], a.stall_minutes)
    elif s["artifacts_delivered"] < s["artifacts_expected"] and s["tasks_writing"] == 0:
        payload["alert"] = "no task writing and %d artifact(s) missing" % (s["artifacts_expected"] - s["artifacts_delivered"])
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    if a.json:
        json.dump(payload, open(a.json, "w", encoding="utf-8"), indent=1)
    for u in units:
        print("%s  delivered %d/%d  %s" % (u["unit"], u["delivered"], u["expected"],
              ", ".join("%s:%s" % (t["task"], t["state"]) for t in u["tasks"])))
    print("coms board age: %s min" % ((payload["coms"].get("board") or {}).get("age_min")))
    print("summary:", json.dumps(s))
    print("ALERT:", payload["alert"] or "none")
    return 0

if __name__ == "__main__":
    sys.exit(main())
