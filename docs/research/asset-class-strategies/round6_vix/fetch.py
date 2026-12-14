import sys, json, datetime as dt, hashlib, os
sys.path.insert(0, r"..\tools")
from neo_ask import Neo
neo = Neo(); p = int(open("page.txt").read())
def third_friday(y, m):
    d = dt.date(y, m, 1); d += dt.timedelta((4 - d.weekday()) % 7); return d + dt.timedelta(14)
def est(y, m):  # expiry of contract month (y,m): 30 days before 3rd Friday of following month
    ny, nm = (y + (m == 12), m % 12 + 1)
    return third_friday(ny, nm) - dt.timedelta(30)
MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
base = "https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_%s.csv"
man = {"expiries": {}, "failed": [], "attempts": 0}
for y in range(2013, 2027):
    for m in range(1, 13):
        e = est(y, m); got = None
        for off in (0, -1, 1, -2, 2, -3, 3):
            d = e + dt.timedelta(off)
            if d.weekday() > 4: continue
            fn = f"data_cboe/VX_{d}.csv"
            if os.path.exists(fn):
                t = open(fn, encoding="utf8", newline="").read(); got = (d, t); break
            js = "const r=await fetch(%s);const t=r.status==200?await r.text():'';return JSON.stringify({s:r.status,t:t})" % json.dumps(base % d)
            man["attempts"] += 1
            try: r = json.loads(neo.js(p, js, 400000))
            except Exception as ex: r = {"s": -1, "t": ""}
            if r["s"] == 200 and f"({MON[m-1]} {y})" in r["t"][:600]:
                open(fn, "w", encoding="utf8", newline="").write(r["t"]); got = (d, r["t"]); break
        if got:
            d, t = got
            man["expiries"][f"{y}-{m:02d}"] = {"file": f"VX_{d}.csv", "expiry": str(d), "offset_from_estimate_days": (d - e).days,
                "sha256": hashlib.sha256(t.encode("utf8")).hexdigest(), "bytes": len(t)}
        else:
            man["failed"].append(f"{y}-{m:02d}"); print("FAIL", y, m, flush=True)
    print(y, len(man["expiries"]), flush=True)
json.dump(man, open("data_cboe/MANIFEST.json", "w"), indent=1)
