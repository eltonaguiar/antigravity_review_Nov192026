#!/usr/bin/env python3
"""Keep the active-pick list honest: validate every pick and close the ones the market closed.

Why: a pick was carried three days past a breached stop because nothing enforced the
bracket. This tool is the enforcement point.

Rules
  * a pick must have entry_px, or it is a SCHEMA_VIOLATION and cannot be marked at all
  * a pick with a stop and a mark below that stop closes at the stop (assumed fill, flagged)
  * a pick with a target and a mark above it closes at the target (assumed fill, flagged)
  * a pick past its expiry closes at the mark (assumed fill, flagged)
  * anything else stays OPEN
Nothing here is a real fill: every close records assumed_fill=true so nobody mistakes a
paper close for an observed execution.

Exit codes: 0 = list is valid, 1 = schema violations present (pick with no entry price).
"""
from __future__ import annotations

import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "docs", "data", "live_picks_tracker.json")
NOW = datetime.datetime.now(datetime.timezone.utc)


def load(path=PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def classify(pick):
    mark = pick.get("mark_px")
    entry = pick.get("entry_px")
    if not isinstance(entry, (int, float)):
        return "SCHEMA_VIOLATION", None, "entry_px missing: the pick cannot be marked or stopped"
    if not isinstance(mark, (int, float)):
        return pick.get("status") or "UNMARKED", None, "no mark available"
    stop = pick.get("stop_px") or pick.get("sl_px") or pick.get("sl")
    target = pick.get("target_px") or pick.get("tp_px") or pick.get("tp")
    if isinstance(stop, (int, float)) and mark <= stop:
        return "CLOSED_STOP_ASSUMED", stop, f"mark {mark} at or below stop {stop}"
    if isinstance(target, (int, float)) and mark >= target:
        return "CLOSED_TARGET_ASSUMED", target, f"mark {mark} at or above target {target}"
    exp = pick.get("expires_ts") or pick.get("expiry")
    if exp:
        try:
            when = datetime.datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
            if NOW > when:
                return "CLOSED_EXPIRY_ASSUMED", mark, f"expired {exp}"
        except ValueError:
            pass
    return "OPEN", None, "within brackets"


def main():
    data = load()
    violations, closed, open_ = [], [], []
    for pick in data.get("picks", []):
        status, fill, why = classify(pick)
        if status == "SCHEMA_VIOLATION":
            violations.append({"symbol": pick.get("symbol"), "strategy": pick.get("strategy"), "why": why})
            pick["status"] = status
            pick["action_note"] = why
            continue
        if status.startswith("CLOSED"):
            pick["status"] = status
            pick["exit_px"] = fill
            pick["exit_note"] = why
            pick["assumed_fill"] = True
            pick["closed_utc"] = NOW.isoformat(timespec="seconds")
            closed.append(pick.get("symbol"))
        else:
            # respect a reviewed status (e.g. CLOSE_SUGGESTED on a trend break) instead of
            # silently resetting it to OPEN just because the pick has no bracket
            prior = pick.get("status")
            if prior in ("CLOSE_SUGGESTED", "STOP_BREACHED", "SCHEMA_DEFECT"):
                pick["status"] = prior
            else:
                pick["status"] = "OPEN"
            pick["action_note"] = pick.get("action_note") or why
            open_.append(pick.get("symbol"))
    data["checked_utc"] = NOW.isoformat(timespec="seconds")
    data["check_summary"] = {"open": len(open_), "closed_this_run": len(closed),
                             "schema_violations": len(violations),
                             "rule": "stop and target closes are assumed fills at the bracket price; expiry closes at the mark"}
    data["schema_violations"] = violations
    with open(PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1)
    print("open=%d closed=%d violations=%d" % (len(open_), len(closed), len(violations)))
    for v in violations:
        print("  VIOLATION:", v)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
