"""Read-only: do recorded zeros recover? Uses provider_quota_observations history."""
import os
import sqlite3
from collections import Counter, defaultdict

DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
con = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True)
cur = con.cursor()

rows = list(cur.execute(
    "select platform, key_id, model_id, metric, remaining_value, observed_at, source "
    "from provider_quota_observations order by observed_at"))
print("observations:", len(rows))

# For each (platform,key,model,metric) series in time order, count 0 -> >0 transitions.
series = defaultdict(list)
for r in rows:
    series[(r[0], r[1], r[2], r[3])].append((r[4], r[5], r[6]))

recovered = 0
still_zero = 0
transitions = []
for k, v in series.items():
    vals = [x[0] for x in v]
    num = [x for x in vals if isinstance(x, (int, float))]
    if any(x <= 0 for x in num) and any(x > 0 for x in num):
        # did a zero precede a positive?
        seen_zero = False
        for x in num:
            if x <= 0:
                seen_zero = True
            elif seen_zero:
                recovered += 1
                transitions.append((k, v[-1][1]))
                break
    elif num and all(x <= 0 for x in num):
        still_zero += 1

print("series where zero later became positive: %d" % recovered)
print("series still all-zero at last observation: %d" % still_zero)
print("distinct series:", len(series))

if transitions:
    print("\nexample recoveries (platform,key,model,metric) -> last observed:")
    for k, last in transitions[:10]:
        print("  %s  last=%s" % (k, last))

# how often does the same key flip back and forth?
flips = Counter()
for k, v in series.items():
    num = [x[0] for x in v if isinstance(x[0], (int, float))]
    z = [1 if x <= 0 else 0 for x in num]
    flips[(k[0], k[1])] += sum(1 for i in range(1, len(z)) if z[i] != z[i - 1])
top = flips.most_common(8)
print("\nkeys with most zero<->live flips:", top)

# recency of the observations overall
days = Counter(str(r[5])[:10] for r in rows)
print("\nobservations per day (last 8):", sorted(days.items())[-8:])

con.close()
