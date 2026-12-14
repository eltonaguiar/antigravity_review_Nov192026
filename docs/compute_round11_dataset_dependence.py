"""Round 11 - consolidated dataset-dependence write-up: descriptive checks D1-D5.
Reads only stored artifacts; no strategy computation, no parameter estimation."""
import json, math, datetime

LANE = "C:/Users/zerou/diag/strategy_lane/"
REPO = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/antigravity_review_repo/"
YF2 = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/yf2/"

SYM = {"BTCUSDT":"BTC-USD","ETHUSDT":"ETH-USD","SOLUSDT":"SOL-USD","XRPUSDT":"XRP-USD",
       "NEARUSDT":"NEAR-USD","BNBUSDT":"BNB-USD","ADAUSDT":"ADA-USD","DOGEUSDT":"DOGE-USD"}

def day(ms):
    return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime("%Y-%m-%d")

# --- round 6 panel (1000-bar 2026 crypto, multi_ohlcv.json) ---
m = json.load(open(LANE + "multi_ohlcv.json"))["crypto"]
# --- round 7 panel (Yahoo 5y) ---
yf = {}
for s, f in SYM.items():
    r = json.load(open(YF2 + f + ".json"))["chart"]["result"][0]
    ts = [int(t) for t in r["timestamp"]]
    cl = [float(c) for c in r["indicators"]["quote"][0]["close"]]
    yf[s] = (ts, cl)

n6 = len(m["BTCUSDT"]); oos6_start = int(0.70 * n6)
dates6 = [day(b[0]) for b in m["BTCUSDT"]]
d1 = {"bars": n6, "first": dates6[0], "last": dates6[-1],
      "oos_start_idx": oos6_start, "oos_end_idx": n6-2, "oos_bars": n6-2-oos6_start+1,
      "oos_first": dates6[oos6_start], "oos_last": dates6[n6-2],
      "h1_first": dates6[oos6_start], "h1_last": dates6[oos6_start+148],
      "h2_first": dates6[oos6_start+149], "h2_last": dates6[n6-2]}

n7 = len(yf["BTCUSDT"][0]); oos7_start = int(0.70 * n7)
dates7 = [datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d") for t in yf["BTCUSDT"][0]]
d2 = {"bars": n7, "first": dates7[0], "last": dates7[-1],
      "oos_start_idx": oos7_start, "oos_end_idx": n7-2, "oos_bars": n7-2-oos7_start+1,
      "oos_first": dates7[oos7_start], "oos_last": dates7[n7-2],
      "h1_first": dates7[oos7_start], "h1_last": dates7[oos7_start+273],
      "h2_first": dates7[oos7_start+274], "h2_last": dates7[n7-2]}

# D3: fraction of round-6 OOS dates inside round-7 OOS date window
oos6_dates = dates6[oos6_start:n6-1]
inside = sum(1 for d in oos6_dates if d2["oos_first"] <= d <= d2["oos_last"])
d3 = {"r6_oos_dates": len(oos6_dates), "inside_r7_oos_window": inside,
      "fraction": round(inside/len(oos6_dates), 4)}

# D4: per-symbol daily return correlation over overlapping dates (full, all dates present in both)
def rets(ts, cl):
    out = {}
    for i in range(1, len(cl)):
        if cl[i] and cl[i-1]:
            out[ts[i]] = cl[i]/cl[i-1] - 1.0
    return out

d4 = {}
for s in SYM:
    r6 = rets([b[0]//1000 for b in m[s]], [float(b[4]) for b in m[s]])
    r7 = rets(yf[s][0], yf[s][1])
    common = sorted(set(r6) & set(r7))
    xs = [r6[t] for t in common]; ys = [r7[t] for t in common]
    mx = sum(xs)/len(xs); my = sum(ys)/len(ys)
    cov = sum((a-mx)*(b-my) for a,b in zip(xs,ys))
    vx = sum((a-mx)**2 for a in xs); vy = sum((b-my)**2 for b in ys)
    d4[s] = {"n_common_days": len(common), "corr": round(cov/math.sqrt(vx*vy), 4)}

# D5: restate stored round-6 and round-7 gate numbers and check against log text
r6 = json.load(open(LANE + "round6_gate_portfolio_20261214.json"))
r7 = json.load(open(LANE + "round7_gate_yahoo5y_20261214.json"))
# values as written in ROUND_PROGRESS_LOG_2026-12.md rounds 6 and 7
LOG = {
 6: {"n_oos_bars":299,"sr_base":0.803,"sr_champ":1.560,"sr_diff":0.757,"h1_base":-0.601,"h1_champ":-0.544,
     "h2_base":1.950,"h2_champ":3.069,"mean_diff":9.32e-4,"sd_diff":7.43e-3,"t":2.17,
     "ci_lo":1.41e-4,"ci_hi":1.77e-3,"turn_base":0.1106,"turn_champ":0.1446},
 7: {"n_oos_bars":548,"sr_base":0.835,"sr_champ":1.070,"sr_diff":0.235,"h1_base":0.573,"h1_champ":0.333,
     "h2_base":1.251,"h2_champ":2.077,"mean_diff":3.70e-4,"sd_diff":7.62e-3,"t":1.14,
     "ci_lo":-2.61e-4,"ci_hi":1.03e-3,"turn_base":0.1086,"turn_champ":0.1410},
}
chec = []
for rnd, p, txt in ((6, r6["primary"], LOG[6]), (7, r7["primary"], LOG[7])):
    got = {"n_oos_bars":p["n_oos_bars"],"sr_base":p["sr_base_20_50_100"],"sr_champ":p["sr_champ_20_50"],
           "sr_diff":p["sr_diff"],"h1_base":p["sr_base_h1"],"h1_champ":p["sr_champ_h1"],
           "h2_base":p["sr_base_h2"],"h2_champ":p["sr_champ_h2"],"mean_diff":p["mean_daily_diff"],
           "sd_diff":p["sd_daily_diff"],"t":p["paired_t_stat"],"ci_lo":p["boot_ci95_iid"][0],
           "ci_hi":p["boot_ci95_iid"][1],"turn_base":p["turnover_base"],"turn_champ":p["turnover_champ"]}
    for k,v in txt.items():
        chec.append({"round":rnd,"field":k,"log":v,"json":got[k],"ok":abs(got[k]-v)<=max(1e-3, abs(v)*0.005)})

d5 = {"all_ok": all(c["ok"] for c in chec), "checks": chec,
      "per_symbol_delta_mean": {
        "r6": round(sum(v["delta"] for v in r6["per_symbol"].values())/8, 4),
        "r7": round(sum(v["delta"] for v in r7["per_symbol"].values())/8, 4),
        "r6_positive": sum(1 for v in r6["per_symbol"].values() if v["delta"]>0),
        "r7_positive": sum(1 for v in r7["per_symbol"].values() if v["delta"]>0)}}

out = {"generated": "2026-12-14T15:55:00-05:00", "prereg": "PREREG_consolidated_dataset_dependence_20261214.md",
       "D1_round6_panel": d1, "D2_round7_panel": d2, "D3_overlap": d3, "D4_return_corr": d4, "D5_restatement": d5}
json.dump(out, open(LANE + "round11_dataset_dependence_20261214.json", "w"), indent=1)
json.dump(out, open(REPO + "docs/round11_dataset_dependence_20261214.json", "w"), indent=1)
print(json.dumps({k: out[k] for k in out if k != "D5_restatement"}, indent=1))
print("D5 all_ok:", d5["all_ok"], "| delta mean/symbol r6", d5["per_symbol_delta_mean"]["r6"], "r7", d5["per_symbol_delta_mean"]["r7"])
print("bad:", [c for c in chec if not c["ok"]])
