#!/usr/bin/env python3
"""Attribute a wave to (platform, key, model) using the router's own tables.

Gap this closes: the router's response does not tell the caller which provider/key served a request, so a
client cannot compute its own cooldown cost. The router does record it, per attempt, in request_attempts
joined to requests. This reads the window after a wave and prints:

  requested -> served pairs (where the router substituted)
  attempts / ok / failures per (platform, key, model)
  cooldown rows written in the window, per key and source

Usage: python tools/wave_attribution.py --minutes 15 [--json out.json]
"""
from __future__ import annotations
import argparse, collections, datetime as dt, json, os, sqlite3, time

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=15)
    ap.add_argument("--json", default=os.path.join(REPO, "docs", "wave_attribution.json"))
    a = ap.parse_args()
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - a.minutes * 60))
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=25)
    rows = con.execute("""SELECT r.requested_model, r.model_id, r.served_model, r.platform, r.key_id,
                                 a.outcome, r.status
                          FROM request_attempts a JOIN requests r ON r.id=a.request_id
                          WHERE r.created_at > ?""", (since,)).fetchall()
    subs = collections.Counter()
    per = collections.defaultdict(lambda: {"attempts": 0, "ok": 0, "fail": collections.Counter()})
    for requested, model, served, platform, key_id, outcome, status in rows:
        if requested and served and requested != served:
            subs[(requested, served)] += 1
        k = (platform, key_id, model)
        per[k]["attempts"] += 1
        if outcome == "ok":
            per[k]["ok"] += 1
        else:
            per[k]["fail"][outcome or status or "?"] += 1
    cooldowns = con.execute("""SELECT key_id, source, count(*) FROM rate_limit_cooldowns
                               WHERE created_at > ? GROUP BY key_id, source ORDER BY 3 DESC""", (since,)).fetchall()
    con.close()
    out = {"schema": "wave-attribution/v1", "at": dt.datetime.now().isoformat(timespec="seconds"),
           "window_minutes": a.minutes, "attempts": len(rows),
           "substitutions": [{"requested": r, "served": s, "n": n} for (r, s), n in subs.most_common(20)],
           "by_backend": [{"platform": p, "key_id": k, "model": m, "attempts": v["attempts"], "ok": v["ok"],
                           "failures": dict(v["fail"])} for (p, k, m), v in
                          sorted(per.items(), key=lambda x: -x[1]["attempts"])[:30]],
           "cooldown_rows_by_key": [{"key_id": k, "source": s, "rows": n} for k, s, n in cooldowns]}
    json.dump(out, open(a.json, "w", encoding="utf-8"), indent=1)
    print(f"window {a.minutes}m | attempts {len(rows)} | backends touched {len(per)} | keys with new rows {len(cooldowns)}")
    if subs:
        print("substitutions (requested -> served):")
        for (r, s), n in subs.most_common(5):
            print(f"   {r[:34]:34s} -> {s[:34]:34s} x{n}")
    print("top backends:")
    for (p, k, m), v in sorted(per.items(), key=lambda x: -x[1]["attempts"])[:6]:
        fail = ",".join(f"{k2}:{n2}" for k2, n2 in v["fail"].most_common(2)) or "-"
        print(f"   {p[:12]:12s} key {str(k)[:4]:4s} {m[:30]:30s} {v['ok']}/{v['attempts']} ok  {fail}")
    print("cooldown rows:", cooldowns[:6] or "none")
    print("written:", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
