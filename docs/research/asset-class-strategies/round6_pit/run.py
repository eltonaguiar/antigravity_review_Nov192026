import sys, json, csv, re, time, hashlib, random, collections, os
sys.path.insert(0, r"C:\Users\zerou\ar_meas_wt_20261213\docs\research\asset-class-strategies\tools")
from neo_ask import Neo, new_tab
H = os.path.dirname(os.path.abspath(__file__)); os.chdir(H)
RAW = "raw/S&P 500 Historical Components & Changes (Updated).csv"
CACHE = "yahoo_cache.json"
OFFLINE = "--offline" in sys.argv
def dec(d):
    y = int(d[:4]); return "1996-2004" if y <= 2004 else "2005-2012" if y <= 2012 else "2013-2019" if y <= 2019 else "2020-2026"
rows = list(csv.reader(open(RAW, encoding="utf-8")))[1:]
snaps = [(d, t.split(",")) for d, t in rows]
first, last, lastsnap = {}, {}, set(snaps[-1][1])
for i, (d, ts) in enumerate(snaps):
    for t in ts:
        first.setdefault(t, d); last[t] = (d, i)
removed = {}
for t in last:
    if t not in lastsnap:
        i = last[t][1]; removed[t] = dict(first=first[t], lastin=last[t][0], removal=snaps[i + 1][0])
random.seed(7)
by = collections.defaultdict(list)
for t, v in removed.items(): by[dec(v["removal"])].append(t)
sample = []
for k in sorted(by):
    n = round(400 * len(by[k]) / len(removed)); L = sorted(by[k]); random.shuffle(L); sample += L[:n]
sample = sample[:400]
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
JS = """const out={};const syms=%s;const sleep=ms=>new Promise(r=>setTimeout(r,ms));
for(const s of syms){try{const r=await fetch('https://query1.finance.yahoo.com/v8/finance/chart/'+encodeURIComponent(s)+'?period1=631152000&period2=1797206400&interval=1d',{credentials:'include'});
if(r.status==429){out[s]={status:429};break}
const j=await r.json();const res=j.chart&&j.chart.result&&j.chart.result[0];
if(!res||!res.timestamp){out[s]={status:r.status,rows:0,err:(j.chart&&j.chart.error&&j.chart.error.description)||'none'}}
else{const ts=res.timestamp;const c=(res.indicators.quote[0].close||[]);let n=0;for(const x of c)if(x!=null)n++;
out[s]={status:r.status,rows:n,first:new Date(ts[0]*1000).toISOString().slice(0,10),last:new Date(ts[ts.length-1]*1000).toISOString().slice(0,10)}}}catch(e){out[s]={status:-1,err:String(e)}}
await sleep(1000)}
return JSON.stringify(out)"""
stopped429 = False
if not OFFLINE:
    neo = Neo(); page = new_tab(neo, "https://finance.yahoo.com/quote/AAPL/"); time.sleep(8)
    try:
        todo = [t for t in sample if t not in cache]
        for i in range(0, len(todo), 40):
            b = todo[i:i + 40]
            res = json.loads(neo.js(page, JS % json.dumps(b)))
            cache.update(res); json.dump(cache, open(CACHE, "w"))
            if any(v.get("status") == 429 for v in res.values()): stopped429 = True; break
        # dash variants for dotted tickers (2nd attempt)
        dots = [t for t in sample if "." in t and t.replace(".", "-") not in cache and t in cache and cache[t].get("rows", 0) == 0]
        if dots and not stopped429:
            res = json.loads(neo.js(page, JS % json.dumps([t.replace(".", "-") for t in dots]))); cache.update(res); json.dump(cache, open(CACHE, "w"))
    finally:
        try: neo.call("tabs", {"action": "close", "page": page})
        except Exception: pass
from datetime import date, timedelta
def dd(s): return date.fromisoformat(s)
def flags(t):
    cands = [cache.get(t)] + ([cache.get(t.replace(".", "-"))] if "." in t else [])
    best = {"any": False, "usable": False, "loose": False}
    v = removed[t]
    for c in cands:
        if not c or not c.get("rows"): continue
        best["any"] = True
        ok = dd(c["first"]) <= dd(v["first"]) + timedelta(60) and dd(c["last"]) >= dd(v["removal"]) - timedelta(60)
        best["usable"] |= ok
        lo, hi = max(dd(c["first"]), dd(v["first"])), min(dd(c["last"]), dd(v["removal"]))
        best["loose"] |= (hi - lo).days * 252 / 365 >= 250 and c["rows"] >= 250
    return best
tested = [t for t in sample if t in cache and cache[t].get("status") != 429]
strat = {}
for k in sorted(by):
    ts = [t for t in tested if dec(removed[t]["removal"]) == k]; f = [flags(t) for t in ts]
    n = max(len(f), 1)
    strat[k] = dict(removed_total=len(by[k]), tested=len(ts), any=sum(x["any"] for x in f) / n,
                    usable=sum(x["usable"] for x in f) / n, loose=sum(x["loose"] for x in f) / n,
                    no_data=sum(1 for t in ts if not cache[t].get("rows") and not (("." in t) and cache.get(t.replace(".", "-"), {}).get("rows")))) 
ft = [flags(t) for t in tested]; n = max(len(ft), 1)
overall = {m: sum(x[m] for x in ft) / n for m in ("any", "usable", "loose")}
# membership-weighted coverage by year (end of year snapshot)
yearly = {}
for d, ts in snaps:
    y = d[:4]
    if d[5:7] != "12" and y != snaps[-1][0][:4]: continue
    tot = len(ts); cov = {"any": 0.0, "usable": 0.0}
    for t in ts:
        if t in removed:
            if t in tested and t in cache:
                f = flags(t)
            else:
                s = strat[dec(removed[t]["removal"])]; f = {"any": s["any"], "usable": s["usable"]}
            cov["any"] += f["any"]; cov["usable"] += f["usable"]
        else: cov["any"] += 1; cov["usable"] += 1
    yearly[y] = dict(members=tot, removed_names_in_index=sum(1 for t in ts if t in removed), any=round(cov["any"] / tot, 3), usable=round(cov["usable"] / tot, 3))
nc = lambda: sum(1 for t in sample if t in cache and cache[t].get("status") == 429)
out = dict(snapshot_file=RAW, sha256=hashlib.sha256(open(RAW, "rb").read()).hexdigest(), n_snapshots=len(snaps), first_snapshot=snaps[0][0], last_snapshot=snaps[-1][0],
           ever_present=len(first), removed_total=len(removed), sampled=len(sample), tested=len(tested), stopped_on_429=stopped429,
           overall=overall, by_decade=strat, yearly=yearly)
json.dump(out, open("results.json", "w"), indent=1)
print(json.dumps(dict(overall=overall, by_decade=strat, tested=len(tested), removed=len(removed), stopped=stopped429), indent=1))
