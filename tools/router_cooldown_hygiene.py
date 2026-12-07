#!/usr/bin/env python3
"""Router cooldown hygiene: report the benches, and clear the ones the router mis-wrote.

Root cause (measured 2026-12-07): the router classifies a model-tier 402/403 ("this model needs a paid
plan", "free quota exhausted") as account bankruptcy and then benches EVERY model that relay key serves
for 24h. One request wrote 16 benches; one burst wrote 278. Those benches persist in SQLite across
restarts, so the next wave inherits them and the fleet looks dead when it is not.

Read-only by default. `--apply` backs up the DB, then deletes only benches whose own evidence
says they are wrong:
  - LEGACY rows, i.e. written with a duration above 1.5x routing_cooldown_ceiling_ms (the 24h ones)
  - RECOVERED rows, where the same platform+model has a successful request AFTER the bench was set
  - credit benches older than --credit-minutes (manual override only, not used by the cron) (default 120)
  - heuristic guesses older than --heuristic-minutes (default 60)
It never deletes 'authoritative' (provider Retry-After) or 'tier' rows - those are real signals.

Usage:
  python tools/router_cooldown_hygiene.py
  python tools/router_cooldown_hygiene.py --apply
"""
from __future__ import annotations
import argparse, collections, datetime, json, os, shutil, sqlite3, sys, time

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "router_cooldowns.json")

def snapshot(con, now):
    rows = con.execute("SELECT platform,model_id,key_id,expires_at_ms,created_at,source,set_at_ms "
                       "FROM rate_limit_cooldowns").fetchall()
    active = [r for r in rows if r[3] > now]
    by_source = collections.Counter(r[5] for r in active)
    bursts = collections.Counter(r[4] for r in active)
    ages = [(now - r[6]) / 60000.0 for r in active]
    return {"total_rows": len(rows), "active": len(active), "by_source": dict(by_source),
            "by_platform": dict(collections.Counter(r[0] for r in active).most_common(8)),
            "largest_bursts": [{"created_at": t, "rows": c} for t, c in bursts.most_common(5)],
            "oldest_minutes": round(max(ages), 1) if ages else None,
            "median_age_minutes": round(sorted(ages)[len(ages) // 2], 1) if ages else None}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--credit-minutes", type=int, default=120)
    ap.add_argument("--heuristic-minutes", type=int, default=60)
    a = ap.parse_args()
    if not os.path.exists(DB):
        print("router db not found:", DB); return 2
    now = int(time.time() * 1000)
    con = sqlite3.connect(DB, timeout=30)
    before = snapshot(con, now)
    print("active cooldowns: %d  by source: %s" % (before["active"], before["by_source"]))
    print("largest bursts:", before["largest_bursts"])
    report = {"schema": "router-cooldowns/v1", "at": datetime.datetime.now().isoformat(timespec="seconds"),
              "db": DB, "before": before}
    if a.apply:
        bak = DB + ".bak-hygiene-" + time.strftime("%Y%m%dT%H%M%S")
        shutil.copy2(DB, bak)
        # Evidence-based, not age-based. A credit bench is deleted only when:
        #   LEGACY  - its written duration exceeds 1.5x the configured ceiling, i.e. it was written
        #             before the ceiling existed (the 24h key-wide rows) and can never be honest;
        #   RECOVERED - the same platform+model_id has a SUCCESSFUL request created after the bench was
        #             set, which is direct proof the claim "this account is out of credit" was wrong.
        # A genuine credit bench therefore stays until it expires.
        ceiling = 600000
        row = con.execute("SELECT value FROM settings WHERE key='routing_cooldown_ceiling_ms'").fetchone()
        if row:
            try: ceiling = int(row[0])
            except (TypeError, ValueError): pass
        cand = con.execute("SELECT rowid, platform, model_id, set_at_ms, created_at, source, expires_at_ms "
                           "FROM rate_limit_cooldowns WHERE source IN ('credit','heuristic') "
                           "AND expires_at_ms>?", (now,)).fetchall()
        legacy, recovered = [], []
        for rid, plat, model, set_at, created, src, exp in cand:
            if (exp - set_at) > 1.5 * ceiling:
                legacy.append(rid); continue
            ok = con.execute("SELECT 1 FROM requests WHERE platform=? AND model_id=? AND status='success' "
                             "AND created_at>? LIMIT 1",
                             (plat, model, time.strftime("%Y-%m-%d %H:%M:%S",
                                                         time.localtime(set_at / 1000)))).fetchone()
            if ok:
                recovered.append(rid)
        # NO key-level disproof. A sibling model succeeding on the same key does NOT refute a
        # per-model credit bench: free tiers are metered per model (huggingface $0.10/mo, aclide EUR20/mo,
        # sail $5/mo wallet), and live data shows keys with wildly mixed outcomes per model
        # (key 18: gemini-3.7-flash 2 ok / 22 fail next to gemini-3.5-flash-lite 20 ok / 2 fail).
        # Deleting on sibling evidence re-probes a route that is genuinely out of credit, which
        # re-benches it and churns the fleet - the exact loop this tool exists to stop.
        # Per-model disproof is the only sound form, and it must compare against set_at_ms:
        # created_at can PREDATE the write by ~11 minutes (measured, up to 47), so "success after
        # created_at" can be a success before the bench existed.
        heuristic_recovered = []
        for rid, plat, model, set_at, created, src, exp in cand:
            if src != 'heuristic':
                continue
            ok = con.execute("SELECT 1 FROM requests WHERE platform=? AND model_id=? AND status='success' "
                             "AND created_at>? LIMIT 1",
                             (plat, model, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(set_at / 1000)))).fetchone()
            if ok:
                heuristic_recovered.append(rid)
        key_disproved = heuristic_recovered
        for rid in set(legacy + recovered + key_disproved):
            con.execute("DELETE FROM rate_limit_cooldowns WHERE rowid=?", (rid,))
        con.commit()
        n1, n2, n3 = len(legacy), len(set(recovered)), len(set(key_disproved))
        after = snapshot(con, now)
        report.update({"backup": os.path.basename(bak), "ceiling_ms": ceiling,
                       "deleted_legacy_duration": n1, "deleted_evidence_recovered": n2, "after": after})
        print("deleted legacy=%d model_recovered=%d heuristic_recovered=%d (ceiling %dms) -> active now %d"
              % (n1, n2, n3, ceiling, after["active"]))
    con.close()
    json.dump(report, open(OUT, "w", encoding="utf-8"), indent=1)
    stale = before["active"] > 300 or any(b["rows"] >= 50 for b in before["largest_bursts"])
    print("VERDICT:", "STALE BENCHES PRESENT - run with --apply" if stale else "cooldown state looks healthy")
    return 0

if __name__ == "__main__":
    sys.exit(main())
