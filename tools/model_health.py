#!/usr/bin/env python3
"""Model health from the router's own tables: what is stale, what is failing, what to retire.

The router tombstones a model only when an upstream answers 410 explicitly (measured: 4 such rows), so a
model that disappears as a 404 keeps enabled=1 and keeps being routed. Until the vendor schedules
discovery and widens tombstoning, this tool computes the same facts locally from request_attempts:

  - last success per model, and days since it
  - consecutive model_not_found / upstream_error failures at the TAIL of that model's history
  - tombstone candidates (N consecutive failures, no success after them)

Read-only by default. `--disable-after N` writes models.enabled=0 for candidates (backup taken first) and
records the previous value in docs/model_health_disabled.json so `--reenable` can reverse it after a TTL.
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, shutil, sqlite3, sys, time

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "docs", "model_health.json")
STATE = os.path.join(REPO, "docs", "model_health_disabled.json")
FATAL = ("model_not_found", "upstream_error", "forbidden", "out_of_credits")


def load(con):
    rows = con.execute("""SELECT model_id, platform,
                                 max(CASE WHEN outcome='ok' THEN ts END) last_ok,
                                 count(CASE WHEN outcome='ok' THEN 1 END) oks,
                                 count(*) attempts
                          FROM (SELECT a.model_id, a.platform, a.outcome, r.created_at ts
                                FROM request_attempts a JOIN requests r ON r.id=a.request_id)
                          GROUP BY model_id, platform""").fetchall()
    return rows


def tail_failures(con, model, platform, limit=50):
    """Consecutive failures at the end of this (model, platform) history."""
    seq = con.execute("""SELECT a.outcome FROM request_attempts a JOIN requests r ON r.id=a.request_id
                         WHERE a.model_id=? AND a.platform=? ORDER BY r.created_at DESC, a.id DESC LIMIT ?""",
                      (model, platform, limit)).fetchall()
    n = 0
    for (outcome,) in seq:
        if outcome == "ok":
            break
        if outcome in FATAL or outcome == "rate_limited":
            n += 1
        else:
            break
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stale-days", type=int, default=7, help="flag enabled models with no success in N days")
    ap.add_argument("--disable-after", type=int, default=0, help="consecutive failures before disabling (0 = report only)")
    ap.add_argument("--reenable", action="store_true", help="re-enable models this tool previously disabled")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(DB):
        print("router db not found:", DB); return 2
    con = sqlite3.connect(DB, timeout=25)
    now = time.time()
    rows = load(con)
    enabled = {(m, p): 1 for m, p in con.execute("SELECT model_id, platform FROM models WHERE enabled=1")}
    report, candidates = [], []
    for model, platform, last_ok, oks, attempts in rows:
        if (model, platform) not in enabled:
            continue
        days = None
        if last_ok:
            try:
                days = round((now - dt.datetime.strptime(last_ok, "%Y-%m-%d %H:%M:%S").timestamp()) / 86400, 1)
            except ValueError:
                days = None
        streak = tail_failures(con, model, platform)
        rec = {"model": model, "platform": platform, "attempts": attempts, "ok": oks,
               "days_since_success": days, "consecutive_failures": streak}
        report.append(rec)
        if streak >= (a.disable_after or 3) and (days is None or days >= 0):
            candidates.append(rec)
    stale = [r for r in report if r["days_since_success"] is None or (r["days_since_success"] or 0) >= a.stale_days]
    out = {"schema": "model-health/v1", "at": dt.datetime.now().isoformat(timespec="seconds"),
           "enabled_models_with_history": len(report), "stale": len(stale),
           "tombstone_candidates": len(candidates), "candidates": candidates[:40],
           "stale_sample": sorted(stale, key=lambda r: -(r["days_since_success"] or 9999))[:25]}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1)
    print(f"enabled models with attempt history: {len(report)}")
    print(f"stale (no success in {a.stale_days}d, or never): {len(stale)}")
    print(f"tombstone candidates (>= {a.disable_after or 3} consecutive failures): {len(candidates)}")
    for r in candidates[:8]:
        print(f"   {r['model'][:40]:40s} {r['platform'][:12]:12s} streak={r['consecutive_failures']:2d} last_ok={r['days_since_success']}d")
    print("report:", OUT)

    if a.reenable:
        state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
        n = 0
        for key in list(state):
            model, platform = key.split("|", 1)
            con.execute("UPDATE models SET enabled=1 WHERE model_id=? AND platform=?", (model, platform))
            state.pop(key); n += 1
        con.commit(); json.dump(state, open(STATE, "w", encoding="utf-8"))
        print(f"re-enabled {n} models previously disabled by this tool"); return 0

    if a.disable_after and candidates:
        if a.dry_run:
            print("dry run: would disable", len(candidates)); return 0
        bak = DB + ".bak-modelhealth-" + time.strftime("%Y%m%dT%H%M%S")
        shutil.copy2(DB, bak)
        state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
        n = 0
        for r in candidates:
            key = f"{r['model']}|{r['platform']}"
            cur = con.execute("SELECT enabled FROM models WHERE model_id=? AND platform=?",
                               (r["model"], r["platform"])).fetchone()
            if cur and cur[0] == 1:
                con.execute("UPDATE models SET enabled=0 WHERE model_id=? AND platform=?", (r["model"], r["platform"]))
                state[key] = {"disabled_at": dt.datetime.now().isoformat(timespec="seconds"),
                              "reason": f"{r['consecutive_failures']} consecutive failures",
                              "last_success": r["days_since_success"]}
                n += 1
        con.commit(); json.dump(state, open(STATE, "w", encoding="utf-8"), indent=1)
        print(f"disabled {n} models (backup {os.path.basename(bak)}); re-enable with --reenable")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
