#!/usr/bin/env python3
"""Router cooldown hygiene: report the benches, and clear ONLY the ones whose own evidence disproves them.

There is no age-based deletion. A credit or heuristic row is removed for exactly two reasons:
  RECOVERED  the same platform+model_id has a SUCCESSFUL request created after set_at_ms, which is direct
             proof the claim was false.
`authoritative` and `tier` rows are never touched: they describe something real.

FLAGS: --credit-minutes and --heuristic-minutes were REMOVED. Age is not evidence, and after router
0.16.67 every credit/tier row is written at the ceiling anyway, so a duration test can never fire.

Read-only by default; `--apply` backs the database up first.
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
        # Exactly one rule: a credit/heuristic row is deleted when the SAME platform+model has a
        # successful request created AFTER set_at_ms. That is direct proof the claim was false.
        # There is no age rule and no duration rule: after router 0.16.67 every credit/tier row is
        # written at the ceiling (measured 10.0 min), so a duration test can never fire; and age alone
        # was never evidence. There is also no key-level rule: free tiers are metered per model, so a
        # sibling model succeeding says nothing about this one.
        ceiling = 600000
        row = con.execute("SELECT value FROM settings WHERE key='routing_cooldown_ceiling_ms'").fetchone()
        if row:
            try:
                ceiling = int(row[0])
            except (TypeError, ValueError):
                pass
        cand = con.execute("SELECT rowid, platform, model_id, set_at_ms, created_at, source, expires_at_ms "
                           "FROM rate_limit_cooldowns WHERE source IN ('credit','heuristic') "
                           "AND expires_at_ms>?", (now,)).fetchall()
        recovered = []
        for rid, plat, model, set_at, created, src, exp in cand:
            after_ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(set_at / 1000))
            ok = con.execute("SELECT 1 FROM requests WHERE platform=? AND model_id=? AND status='success' "
                             "AND created_at>? LIMIT 1", (plat, model, after_ts)).fetchone()
            if ok:
                recovered.append(rid)
        for rid in set(recovered):
            con.execute("DELETE FROM rate_limit_cooldowns WHERE rowid=?", (rid,))
        con.commit()
        n_recovered = len(set(recovered))
        after = snapshot(con, now)
        report.update({"backup": os.path.basename(bak), "ceiling_ms": ceiling,
                       "deleted_evidence_recovered": n_recovered, "after": after})
        print("deleted evidence_recovered=%d (ceiling %dms) -> active now %d"
              % (n_recovered, ceiling, after["active"]))
    con.close()
    json.dump(report, open(OUT, "w", encoding="utf-8"), indent=1)
    stale = before["active"] > 300 or any(b["rows"] >= 50 for b in before["largest_bursts"])
    print("VERDICT:", "STALE BENCHES PRESENT - run with --apply" if stale else "cooldown state looks healthy")
    return 0

if __name__ == "__main__":
    sys.exit(main())
