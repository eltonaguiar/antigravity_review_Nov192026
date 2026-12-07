"""Read-only: do cooldown rows name models that were actually attempted?

Reproduces ledger section 3b (live-traffic attribution) without dispatching anything.
Opens the live router DB with mode=ro so it can never take a write lock.

Usage: python diag/attribution_live_check.py [--since-minutes 45]
"""

import argparse
import datetime as dt
import os
import sqlite3
from collections import Counter, defaultdict


def db_path():
    return os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")


def connect(path):
    uri = "file:%s?mode=ro" % path.replace("\\", "/")
    return sqlite3.connect(uri, uri=True, timeout=25)


def utc(dtobj):
    return dtobj.strftime("%Y-%m-%d %H:%M:%S")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since-minutes", type=int, default=45)
    ap.add_argument("--quiet-after", default=None,
                    help="UTC HH:MM:SS; rows set after this are reported as foreign traffic")
    args = ap.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    since_ms = int((now - dt.timedelta(minutes=args.since_minutes)).timestamp() * 1000)
    req_cut = utc(now - dt.timedelta(minutes=args.since_minutes + 30))

    con = connect(db_path())
    cur = con.cursor()

    rows = cur.execute(
        "SELECT platform, key_id, model_id, source, set_at_ms "
        "FROM rate_limit_cooldowns WHERE set_at_ms >= ?", (since_ms,)
    ).fetchall()
    attempted = set(cur.execute(
        "SELECT platform, key_id, model_id FROM requests WHERE created_at >= ?", (req_cut,)
    ).fetchall())

    matched = sum(1 for p, k, m, _s, _t in rows if (p, k, m) in attempted)
    orphans = [r for r in rows if (r[0], r[1], r[2]) not in attempted]
    per_key = defaultdict(set)
    for p, k, m, _s, _t in rows:
        per_key[(p, k)].add(m)
    att_per_key = defaultdict(set)
    for p, k, m in attempted:
        att_per_key[(p, k)].add(m)
    fans = [(len(v), len(att_per_key.get(kk, set())), kk) for kk, v in per_key.items()]

    print("window: last %d min (requests from %sZ)" % (args.since_minutes, req_cut))
    print("cooldown rows: %d | keys: %d | max rows on one key: %d"
          % (len(rows), len(per_key), max([f[0] for f in fans] or [0])))
    print("attributed to an attempted (platform,key,model): %d/%d | orphans: %d"
          % (matched, len(rows), len(orphans)))
    print("keys where rows outnumber attempted models: %d"
          % sum(1 for r, a, _ in fans if a and r > a))
    print("source mix:", dict(Counter(r[3] for r in rows)))
    if args.quiet_after:
        hh, mm, ss = (int(x) for x in args.quiet_after.split(":"))
        cut = int(dt.datetime(now.year, now.month, now.day, hh, mm, ss,
                              tzinfo=dt.timezone.utc).timestamp() * 1000)
        foreign = [r for r in rows if r[4] >= cut]
        f_hit = sum(1 for p, k, m, _s, _t in foreign if (p, k, m) in attempted)
        print("foreign rows set after %sZ: %d | attributed %d | orphans %d"
              % (args.quiet_after, len(foreign), f_hit, len(foreign) - f_hit))
    for o in orphans[:10]:
        print("  ORPHAN", o[:4])
    con.close()


if __name__ == "__main__":
    main()
