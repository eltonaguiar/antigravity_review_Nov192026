"""Read-only: freshness of quota data, reset_at format, cooldowns, dead-key model exposure."""
import os
import sqlite3
import time
from collections import Counter, defaultdict

DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
con = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True)
cur = con.cursor()
now_ms = int(time.time() * 1000)
now_s = now_ms / 1000.0


def age_h(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        ms = v if v > 1e12 else v * 1000
        return (now_ms - ms) / 3.6e6
    try:  # ISO text
        import datetime as dt
        s = str(v).replace("Z", "+00:00")
        d = dt.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return (dt.datetime.now(dt.timezone.utc) - d).total_seconds() / 3600.0
    except Exception:
        return None


rows = list(cur.execute("select platform, key_id, metric, remaining_value, reset_at, reset_strategy, "
                        "source, confidence, observed_at, updated_at from provider_quota_state"))
print("== sample reset_at / observed_at")
for r in rows[:4]:
    print("  ", r)

print("\nreset_at value types:", dict(Counter(type(r[4]).__name__ for r in rows)))
print("reset_strategy values:", dict(Counter(r[5] for r in rows)))
print("source values:", dict(Counter(r[6] for r in rows)))
print("confidence values:", dict(Counter(r[7] for r in rows)))

ages = [age_h(r[8]) for r in rows]
known = [a for a in ages if a is not None]
known.sort()
if known:
    print("\nobserved_at age (hours): n=%d min=%.2f p50=%.2f p90=%.2f max=%.2f" % (
        len(known), known[0], known[len(known) // 2], known[int(len(known) * .9)], known[-1]))
    print("observed within last 1h: %d | 6h: %d | 24h: %d | older: %d" % (
        sum(1 for a in known if a <= 1), sum(1 for a in known if a <= 6),
        sum(1 for a in known if a <= 24), sum(1 for a in known if a > 24)))

# cooldowns currently active
try:
    cd = list(cur.execute("select platform, model_id, key_id, expires_at_ms from rate_limit_cooldowns"))
    act = [c for c in cd if isinstance(c[3], (int, float)) and c[3] > now_ms]
    print("\n== rate_limit_cooldowns: %d rows, %d active now, %d distinct active models, %d keys" % (
        len(cd), len(act), len({(c[0], c[1]) for c in act}), len({c[2] for c in act})))
except sqlite3.Error as e:
    print("cooldowns:", e)

# dead keys from quota state
per_key = defaultdict(list)
for r in rows:
    per_key[(r[0], r[1])].append(r[3])
dead = {k for k, v in per_key.items() if v and all(isinstance(x, (int, float)) and x <= 0 for x in v)}
live = {k for k, v in per_key.items() if any(isinstance(x, (int, float)) and x > 0 for x in v)}

# how much enabled model catalogue depends on dead keys
models = list(cur.execute("select platform, model_id, key_id, enabled from models where enabled=1"))
print("\n== enabled models: %d" % len(models))
print("  on dead keys:", sum(1 for m in models if (m[0], m[2]) in dead))
print("  on live keys:", sum(1 for m in models if (m[0], m[2]) in live))
print("  on keys with no/unknown quota:", sum(
    1 for m in models if (m[0], m[2]) not in dead and (m[0], m[2]) not in live))

# keys never quota-tracked at all
keys = list(cur.execute("select id, platform, status, enabled, last_healthy_at, last_checked_at from api_keys"))
untracked = [k for k in keys if (k[1], k[0]) not in per_key]
print("\nkeys with no quota row at all: %d (of %d)" % (len(untracked), len(keys)))
print("  by status:", dict(Counter(k[2] for k in untracked)))
print("  example platforms:", sorted({k[1] for k in untracked})[:25])

recent_ok = 0
for k in keys:
    a = age_h(k[4])
    if a is not None and a <= 24:
        recent_ok += 1
print("keys with last_healthy_at within 24h: %d" % recent_ok)

con.close()
