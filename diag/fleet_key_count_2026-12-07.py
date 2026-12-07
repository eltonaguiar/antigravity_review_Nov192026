"""Read-only fleet census v2: configured keys vs actually usable quota.

Answers: did we run out of keys, or out of *funded free-tier quota* on keys that
are still valid? Opens freeapi.db mode=ro, never dispatches.
"""
import os
import sqlite3
import time
from collections import Counter, defaultdict

DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
URI = "file:" + DB.replace(os.sep, "/") + "?mode=ro"


def main():
    con = sqlite3.connect(URI, uri=True)
    cur = con.cursor()

    # ---- key inventory
    keys = list(cur.execute(
        "select id, platform, label, status, enabled, last_checked_at, "
        "last_healthy_at, last_health_error, verification_basis from api_keys"))
    print("== api_keys: %d rows, %d platforms" % (len(keys), len({k[1] for k in keys})))
    print("status/enabled:", dict(Counter((k[3], k[4]) for k in keys)))
    bad = [k for k in keys if k[3] == "invalid" or k[4] == 0]
    print("invalid-or-disabled keys:", [(k[0], k[1], k[3], k[4]) for k in bad])
    print("keys with a last_health_error:", sum(1 for k in keys if k[7]))
    errs = Counter((k[7] or "")[:60] for k in keys if k[7])
    for e, n in errs.most_common(8):
        print("   %3d  %s" % (n, e))

    # ---- quota state
    rows = list(cur.execute(
        "select platform, key_id, quota_pool_key, metric, limit_value, remaining_value, "
        "reset_at, reset_strategy, source, confidence, notes, observed_at from provider_quota_state"))
    print("\n== provider_quota_state: %d rows" % len(rows))
    print("metrics:", dict(Counter(r[3] for r in rows).most_common()))
    rem = [r[5] for r in rows]
    print("remaining_value types:", dict(Counter(type(x).__name__ for x in rem)))
    num = [x for x in rem if isinstance(x, (int, float))]
    if num:
        print("remaining<=0 rows: %d of %d   >0 rows: %d   >10 rows: %d" % (
            sum(1 for x in num if x <= 0), len(num),
            sum(1 for x in num if x > 0), sum(1 for x in num if x > 10)))

    per_key = defaultdict(list)
    for r in rows:
        per_key[(r[0], r[1])].append(r[5])
    dead = {k: v for k, v in per_key.items()
            if v and all(isinstance(x, (int, float)) and x <= 0 for x in v)}
    anylive = {k: v for k, v in per_key.items()
               if any(isinstance(x, (int, float)) and x > 0 for x in v)}
    print("keys with quota rows: %d | all-rows-zero: %d | has >=1 live row: %d" % (
        len(per_key), len(dead), len(anylive)))
    byp = defaultdict(lambda: [0, 0, 0])
    for k in per_key:
        byp[k[0]][0] += 1
        if k in dead:
            byp[k[0]][1] += 1
        if k in anylive:
            byp[k[0]][2] += 1
    print("per-platform (quota keys / all-zero / has-live):")
    for p in sorted(byp, key=lambda x: (-byp[x][1], -byp[x][0])):
        a, d, l = byp[p]
        print("   %-14s %3d / %3d / %3d" % (p, a, d, l))

    # ---- when does quota come back?
    now_ms = int(time.time() * 1000)
    strata = Counter()
    soonest = None
    for r in rows:
        reset = r[6]
        strategy = r[7]
        if not isinstance(reset, (int, float)) or reset <= 0:
            strata["no reset recorded (%s)" % strategy] += 1
            continue
        ms = reset if reset > 1e12 else reset * 1000
        if ms <= now_ms:
            strata["reset already passed (%s)" % strategy] += 1
        else:
            strata["reset in future (%s)" % strategy] += 1
            soonest = ms if soonest is None else min(soonest, ms)
    print("\nreset stratigraphy:", dict(strata))
    if soonest:
        print("soonest quota reset: %.1f h from now" % ((soonest - now_ms) / 3.6e6))

    # ---- how many models are actually enabled/servable
    m = list(cur.execute("select platform, count(*), sum(enabled), sum(supports_tools) "
                         "from models group by platform"))
    tot = sum(r[1] for r in m)
    en = sum(r[2] or 0 for r in m)
    tool = sum(r[3] or 0 for r in m)
    print("\n== models: %d rows, %d enabled, %d tool-capable (across %d platforms)" % (
        tot, en, tool, len(m)))
    for p, n, e, t in sorted(m, key=lambda r: -(r[2] or 0))[:12]:
        print("   %-14s %5d rows  %5d enabled  %4d tools" % (p, n, e or 0, t or 0))

    con.close()


if __name__ == "__main__":
    main()
