#!/usr/bin/env python3
"""30-minute worker check-in: find IDLE tab chats and hand them a kanban task.

Deterministic (no LLM here). For each allowlisted session:
  * read state.db read-only for last activity and message count;
  * a session counts as IDLE only if BOTH are true:
      - last_activity_at is older than --idle-min minutes (default 25), AND
      - no new message rows appeared since the previous run's snapshot;
  * never touch the orchestrator's own session;
  * at most --max-per-run sessions are prompted per run (default 1).

Prompt asks for 3 short lines: what it is doing / is it blocked / if idle claim one ready
kanban task. A session that is mid-turn will simply not answer inside the timeout; that is
recorded as 'timeout' and it is NOT retried until the next run.

State: %LOCALAPPDATA%/hermes/cache/scratch/tab_checkins/
  state.json   {session_id: {"rows": n, "last_prompt_at": iso}}
  log.jsonl    one line per attempt

Exit 0 always (a cron job that fails noisily is worse than one that logs).
"""
import argparse, json, os, sqlite3, subprocess, sys, time

HOME = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DB = os.path.join(HOME, "hermes", "state.db")
STATE_DIR = os.path.join(HOME, "hermes", "cache", "scratch", "tab_checkins")
STATE = os.path.join(STATE_DIR, "state.json")
LOG = os.path.join(STATE_DIR, "log.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, "acp_checkin.py")

ORCHESTRATOR = "local-faf8a9bb53e96a16a602bc27d4ffc7420f8266ce2dced641f27111e0baaac711"

TITLES = ["Bot Chat", "WHATSAPP", "Hello response", "hey i had a question",
          "Re-dispatch failed", "Create skill for COMS"]

PROMPT = (
    "Check-in from the orchestrator (automated, every 30 min). Answer in AT MOST 3 short lines. "
    "Do not start new work unless you are idle.\n"
    "1) What you are working on right now, or the single word 'idle'.\n"
    "2) Whether you are blocked, and on what.\n"
    "3) If idle: run `hermes kanban list`, name ONE ready task that matches what you can do, "
    "claim it with `hermes kanban claim <id>`, and say which one you took."
)


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def save_state(s):
    os.makedirs(STATE_DIR, exist_ok=True)
    json.dump(s, open(STATE, "w", encoding="utf-8"), indent=1)


def candidates():
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True, timeout=25)
    rows = con.execute(
        "SELECT id, title, message_count, last_activity_at FROM sessions "
        "ORDER BY last_activity_at DESC LIMIT 500").fetchall()
    con.close()
    out = []
    for sid, title, mc, la in rows:
        if sid == ORCHESTRATOR:
            continue
        t = (title or "")
        hit = next((w for w in TITLES if w.lower() in t.lower()), None)
        if not hit:
            continue
        age_min = (time.time() - la) / 60.0 if isinstance(la, (int, float)) else 1e9
        out.append({"id": sid, "title": t, "rows": mc or 0, "idle_min": age_min, "matched": hit})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idle-min", type=int, default=25)
    ap.add_argument("--max-per-run", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    os.makedirs(STATE_DIR, exist_ok=True)
    state = load_state()
    cands = candidates()
    idle = []
    for c in cands:
        prev = state.get(c["id"]) or {}
        grew = c["rows"] > (prev.get("rows") or 0)
        if grew:
            state.setdefault(c["id"], {})["rows"] = c["rows"]
        if c["idle_min"] >= a.idle_min and not grew:
            idle.append(c)
    save_state(state)

    print("tab chats watched: %d | idle (>=%dm, no growth): %d" % (len(cands), a.idle_min, len(idle)))
    for c in cands:
        flag = "IDLE" if c in idle else "busy"
        print("  %-6s %-34s idle=%5.1fm rows=%d" % (flag, c["title"][:34], c["idle_min"], c["rows"]))
    if not idle:
        print("nothing to do: no idle tab chat this run")
        return 0
    if a.dry_run:
        print("dry-run: would prompt %d session(s)" % min(len(idle), a.max_per_run))
        return 0

    done = 0
    for c in idle[: a.max_per_run]:
        r = subprocess.run([sys.executable, HELPER, "--session", c["id"], "--prompt", PROMPT,
                            "--timeout", str(a.timeout), "--json"],
                           capture_output=True, text=True, timeout=a.timeout + 120)
        entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "session": c["id"],
                 "title": c["title"], "rc": r.returncode,
                 "out": (r.stdout or r.stderr)[:2000]}
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        st = state.setdefault(c["id"], {})
        st["rows"] = c["rows"]; st["last_prompt_at"] = entry["at"]; st["last_rc"] = r.returncode
        done += 1
        first = ""
        try:
            first = (json.loads(r.stdout).get("reply") or "").strip().splitlines()[0][:120]
        except Exception:
            first = "(no parseable reply)"
        print("prompted %s -> rc=%d %s" % (c["title"][:30], r.returncode, first))
    save_state(state)
    print("prompted %d session(s); log: %s" % (done, LOG))
    return 0


if __name__ == "__main__":
    sys.exit(main())
