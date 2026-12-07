#!/usr/bin/env python3
"""Fleet driver: keep the desktop tab chats working on the board, indefinitely.

Every run:
  1. read the kanban board for READY tasks (unclaimed, no assignee);
  2. read state.db for the six tab sessions and their idleness;
  3. for each IDLE chat (not orchestrator, idle >= --idle-min), claim ONE ready task atomically
     with `hermes kanban claim <id>` (claim fails if someone else got it first) and dispatch a
     compact work order over ACP: the chat's standing goal, the task id, the acceptance test,
     and a 3-line report requirement;
  4. log every attempt to cache/scratch/fleet_driver/log.jsonl and print one line per chat.

Hard rules baked in (learned the hard way):
  * never dispatch to the orchestrator session (would nest turns into the caller);
  * 240 s cap per dispatch - a busy chat BLOCKS, a timeout means busy, never retried this run;
  * at most --max-per-run dispatches so a cron tick cannot fan out unbounded LLM cost;
  * a chat that grew since the last run is NOT idle, even if the clock says so.

Exit 0 always. `--dry-run` prints the plan and touches nothing.
"""
import argparse, json, os, sqlite3, subprocess, sys, time

HOME = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DB = os.path.join(HOME, "hermes", "state.db")
STATE_DIR = os.path.join(HOME, "hermes", "cache", "scratch", "fleet_driver")
STATE = os.path.join(STATE_DIR, "state.json")
LOG = os.path.join(STATE_DIR, "log.jsonl")
HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "acp_checkin.py")

ORCHESTRATOR = "local-faf8a9bb53e96a16a602bc27d4ffc7420f8266ce2dced641f27111e0baaac711"

# chat title fragment -> standing goal the chat should always be serving
GOALS = {
    "WHATSAPP": "PRIORITY 3 - GitHub Actions + open PRs on eltonaguiar/findtorontoevents_antigravity.ca: failing workflow streaks, PR review, fixture drift. You own the CI/PR truth.",
    "Re-dispatch failed": "PRIORITY 1 - financial prediction strategies and the forward-tested active picks: trial counts, price identity, recent-window capital tests. You own correctness of every number a pick rests on.",
    "Hello response": "PRIORITY 2 - the published site eltonaguiar.github.io/antigravity_review_Nov192026: does the live page match the repo, are the tabbed pages consistent, is any figure stale or unreconciled. You own what the operator sees.",
    "Create skill for COMS": "PRIORITY 2 - gate tooling behind the site: PBO/DSR policy, render-time gate, structural validators. You own that a bad row cannot ship.",
    "hey i had a question": "PRIORITY 1 support - evidence review of the picks and strategy pages: independent cross-checks, external-model review (/ask4ais, /askpollinationsandothers) where the artifact is too large to read whole - summarise per topic and batch it out.",
}
TITLES = ["Bot Chat", "WHATSAPP", "Hello response", "hey i had a question",
          "Re-dispatch failed", "Create skill for COMS"]

GOAL_PROMPT = """No unclaimed board task right now. START WORKING THIS TURN on your standing goal:
{goal}

Pick the single highest-value next action under that goal, do it NOW (tool calls in this turn, not a plan),
write the artifact under docs/ and verify it parses or passes. Then record it:
  hermes kanban create --body "<what you did + the artifact path>" "<one-line title>"
Do NOT push. Reply in at most 3 lines: what you did, how you verified it, the card id."""

PROMPT = """Job: {tid}. FIRST, before any tool call, reply with exactly one line: ACK {tid}
That line is what makes this show up in the operator's tab - do not skip it, do not merge it into the work.

Standing goal for this chat: {goal}

Then take the task:
  hermes kanban show {tid} && hermes kanban claim {tid}
  <the task body is the specification - follow it exactly>

Do the work, verify it (run the checker/test, quote the numbers), write any artifact under docs/ before claiming done.
Do NOT push. Finish with `hermes kanban complete {tid} --result "<one line>"` and a final reply of AT MOST 3 lines.
If you are blocked, say what you need in one line instead."""


def load_state():
    try: return json.load(open(STATE, encoding="utf-8"))
    except Exception: return {}


def save_state(s):
    os.makedirs(STATE_DIR, exist_ok=True)
    json.dump(s, open(STATE, "w", encoding="utf-8"), indent=1)


def ready_tasks():
    r = subprocess.run(["hermes", "kanban", "list"], capture_output=True, text=True, timeout=120)
    out = []
    for line in (r.stdout or "").splitlines():
        if "ready" not in line: continue
        parts = line.split()
        tid = next((p for p in parts if p.startswith("t_")), None)
        if tid and "(unassigned)" in line:
            title = " ".join(parts[parts.index("(unassigned)") + 1:])[:120]
            out.append({"id": tid, "title": title})
    return out


def last_work_age(sid, con=None):
    """REAL WORK signal: seconds since the last assistant/tool message. Cron deliveries and
    other seat injections write role='user' rows, so row growth alone falsely reads as 'busy'."""
    own = con is None
    if own: con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True, timeout=25)
    row = con.execute("SELECT max(timestamp) FROM messages WHERE session_id=? AND role IN ('assistant','tool')", (sid,)).fetchone()
    if own: con.close()
    return (time.time() - row[0]) / 60.0 if row and row[0] else 1e9


def sessions():
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True, timeout=25)
    rows = con.execute("SELECT id,title,message_count,last_activity_at FROM sessions "
                       "ORDER BY last_activity_at DESC LIMIT 500").fetchall()
    con.close()
    out = []
    now = time.time()
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True, timeout=25)
    new = []
    for sid, title, mc, la in rows:
        if sid == ORCHESTRATOR: continue
        t = title or ""
        frag = next((k for k in GOALS if k.lower() in t.lower()), None)
        if not frag: continue
        new.append({"id": sid, "title": t, "goal": GOALS[frag], "turns": mc or 0,
                    "idle_min": last_work_age(sid, con)})
    con.close()
    return new


def claim(tid):
    r = subprocess.run(["hermes", "kanban", "claim", tid], capture_output=True, text=True, timeout=120)
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or "")).strip()[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idle-min", type=int, default=1)
    ap.add_argument("--max-per-run", type=int, default=0)   # 0 = unlimited
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    state = load_state()
    chats = sessions()
    tasks = ready_tasks()
    idle = []
    for c in chats:
        prev = state.get(c["id"]) or {}
        # first sighting has no baseline: do NOT treat it as growth, or every chat looks busy forever
        grew = (prev.get("turns") is not None) and (c["turns"] > prev["turns"])
        state.setdefault(c["id"], {})["turns"] = c["turns"]
        if grew:
            state[c["id"]]["last_growth"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if c["idle_min"] >= a.idle_min and not grew:
            idle.append(c)
    idle.sort(key=lambda c: -c["idle_min"])   # longest-idle first, so the same chat is not picked twice running
    save_state(state)

    print("chats=%d idle=%d ready_tasks=%d" % (len(chats), len(idle), len(tasks)))
    for c in chats:
        print("  %-6s %-38s idle=%5.1fm turns=%d" % ("IDLE" if c in idle else "busy", c["title"][:38], c["idle_min"], c["turns"]))
    if not idle:
        print("nothing to do: no idle chat"); return 0
    if not tasks:
        print("board empty -> goal-driven mode for idle chats")

    pairs = [(c, t) for c, t in zip(idle, tasks)]   # 0 means unlimited per run
    if len(pairs) < len(idle):
        used = {c["id"] for c, _ in pairs}
        for c in idle:
            if a.max_per_run > 0 and len(pairs) >= a.max_per_run: break
            if c["id"] not in used: pairs.append((c, None))
    plan = pairs if a.max_per_run <= 0 else pairs[: a.max_per_run]
    if a.dry_run:
        for c, t in plan: print("PLAN %s <- %s" % (c["title"][:30], (t["id"] + " " + t["title"][:50]) if t else "(goal-driven)"))
        return 0

    os.makedirs(STATE_DIR, exist_ok=True)
    for c, t in plan:
        if t is None:
            prompt = GOAL_PROMPT.format(goal=c["goal"])
            r = subprocess.run([sys.executable, HELPER, "--session", c["id"], "--prompt", prompt,
                                "--timeout", str(a.timeout), "--json"],
                               capture_output=True, text=True, timeout=a.timeout + 120)
            with open(LOG, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                     "chat": c["title"], "session": c["id"], "task": "(goal-driven)",
                                     "rc": r.returncode, "out": (r.stdout or r.stderr)[:1500]}) + "\n")
            print("dispatched %s <- goal-driven rc=%d" % (c["title"][:26], r.returncode))
            continue
        ok, msg = claim(t["id"])
        if not ok:
            print("skip %s: claim failed for %s (%s)" % (c["title"][:24], t["id"], msg[:80])); continue
        prompt = PROMPT.format(goal=c["goal"], tid=t["id"])
        r = subprocess.run([sys.executable, HELPER, "--session", c["id"], "--prompt", prompt,
                            "--timeout", str(a.timeout), "--json"],
                           capture_output=True, text=True, timeout=a.timeout + 120)
        entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "chat": c["title"],
                 "session": c["id"], "task": t["id"], "task_title": t["title"], "rc": r.returncode,
                 "out": (r.stdout or r.stderr)[:1500]}
        with open(LOG, "a", encoding="utf-8") as fh: fh.write(json.dumps(entry) + "\n")
        st = state.setdefault(c["id"], {}); st["last_task"] = t["id"]; st["last_rc"] = r.returncode
        first = ""
        try: first = (json.loads(r.stdout).get("reply") or "").strip().splitlines()[0][:110]
        except Exception: first = "(no parseable reply)"
        print("dispatched %s <- %s rc=%d %s" % (c["title"][:26], t["id"], r.returncode, first))
    save_state(state)
    print("log:", LOG)
    return 0


if __name__ == "__main__":
    sys.exit(main())
