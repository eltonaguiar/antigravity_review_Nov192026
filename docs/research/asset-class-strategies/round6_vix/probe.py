import sys, json
sys.path.insert(0, r"..\tools")
from neo_ask import Neo, new_tab
neo = Neo()
p = new_tab(neo, "https://www.cboe.com/")
print("page", p)
import time; time.sleep(6)
print(neo.js(p, "return location.href+' '+document.title"))
js = """const r=await fetch('https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_2018-02-14.csv');const t=await r.text();return JSON.stringify({s:r.status,n:t.length,h:t.slice(0,400)})"""
print(neo.js(p, js))
open("page.txt","w").write(str(p))
