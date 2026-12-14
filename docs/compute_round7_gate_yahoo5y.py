"""Round 6: full standing promotion gate for the crypto 20/50 champion at the
equal-weight portfolio definition. Pre-registered in PREREG_champion_gate_portfolio_20261214.md."""
import json, math
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
YF2 = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/yf2/"
SYMS = ["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","NEARUSDT","BNBUSDT","ADAUSDT","DOGEUSDT"]
COST = 6e-4
raw = {}
for s in SYMS:
    r0 = json.load(open(YF2 + s.replace("USDT","") + "-USD.json"))["chart"]["result"][0]
    c = r0["indicators"]["quote"][0]["close"]
    ts = r0["timestamp"]
    raw[s] = [[0,0,0,0,float(cc)] for cc in c]
    print(s, len(c), ts[0], ts[-1])

def build(legs, voltarget=None, cap=2.0):
    out, wts, to = {}, {}, {}
    for s in SYMS:
        c = np.array([r[4] for r in raw[s]], float); n = len(c); r = c[1:]/c[:-1]-1
        vol = np.full(n, np.nan)
        for i in range(20, n): vol[i] = np.std(r[i-20:i], ddof=1)
        mom = np.zeros(n)
        for i in range(max(legs), n):
            mom[i] = np.mean([np.sign(c[i]/c[i-L]-1) for L in legs])
        w = mom.copy()
        if voltarget is not None:
            w = np.where((vol > 0) & np.isfinite(vol), mom*np.minimum(cap, (voltarget/math.sqrt(365))/np.where(vol>0,vol,1)), 0.0)
        k = int(n*0.70); prev = 0.0; p = []; ww = []; tt = []
        for i in range(k, n-1):
            p.append(w[i]*r[i] - abs(w[i]-prev)*COST); ww.append(w[i]); tt.append(abs(w[i]-prev)); prev = w[i]
        out[s] = np.array(p); wts[s] = np.array(ww); to[s] = np.array(tt)
    P = np.mean(np.array([out[s] for s in SYMS]), axis=0)
    W = np.mean(np.array([wts[s] for s in SYMS]), axis=0)
    T = np.mean(np.array([to[s] for s in SYMS]))
    return out, P, W, T

def sr(x):
    x = np.asarray(x, float)
    return float(x.mean()/x.std(ddof=1)*math.sqrt(365))

def boot_ci(d, seed=20261214, draws=5000):
    rng = np.random.default_rng(seed); T = len(d)
    idx = rng.integers(0, T, size=(draws, T))
    m = d[idx].mean(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)), float(m.mean())

def block_ci(d, seed=20261214, draws=5000, block=10):
    rng = np.random.default_rng(seed+1); T = len(d); nb = int(math.ceil(T/block)); out = np.empty(draws)
    for j in range(draws):
        starts = rng.integers(0, T, size=nb)
        seq = np.concatenate([np.take(d, np.arange(st, st+block), mode="wrap") for st in starts])[:T]
        out[j] = seq.mean()
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))

res = {"generated": "2026-12-14T03:45:00", "prereg": "PREREG_cross_dataset_gate_yahoo5y_20261214.md",
       "panel": "Yahoo 5y daily crypto, 1827 bars 2021-12-13..2026-12-13",
       "definition": "equal-weight 8-name portfolio, daily closes, OOS from 70% of 1827 bars, 6bps/side, flat start"}

# ---- primary: plain sign vote ----
ob, Pb, Wb, Tb = build([20,50,100])
oc, Pc, Wc, Tc = build([20,50])
T = len(Pc); h = T//2
srb, src = sr(Pb), sr(Pc)
d = Pc - Pb
lo, hi, bmean = boot_ci(d)
lo_b, hi_b = block_ci(d)
res["primary"] = {
  "n_oos_bars": T, "abort_expected_sr": None,
  "sr_base_20_50_100": round(srb,3), "sr_champ_20_50": round(src,3),
  "sr_diff": round(src-srb,3), "repro_abs_diff_vs_round6": round(abs(src-1.566),3),
  "half1_bars": h, "sr_base_h1": round(sr(Pb[:h]),3), "sr_champ_h1": round(sr(Pc[:h]),3),
  "half2_bars": T-h, "sr_base_h2": round(sr(Pb[h:]),3), "sr_champ_h2": round(sr(Pc[h:]),3),
  "mean_daily_diff": round(float(d.mean()),6), "sd_daily_diff": round(float(d.std(ddof=1)),6),
  "boot_ci95_iid": [round(lo,6), round(hi,6)], "boot_mean": round(bmean,6),
  "boot_ci95_block10": [round(lo_b,6), round(hi_b,6)],
  "turnover_base": round(float(Tb),4), "turnover_champ": round(float(Tc),4),
}
# per-symbol deltas
res["per_symbol"] = {}
for s in SYMS:
    res["per_symbol"][s] = {"sr_base": round(sr(ob[s]),3), "sr_champ": round(sr(oc[s]),3),
                            "delta": round(sr(oc[s])-sr(ob[s]),3)}
# ---- secondary: live form (15% vol target, 2x cap) ----
obv, Pbv, _, Tbv = build([20,50,100], 0.15)
ocv, Pcv, _, Tcv = build([20,50], 0.15)
dv = Pcv - Pbv; lov, hiv, _ = boot_ci(dv, seed=20261214+7)
res["secondary_live_form"] = {
  "sr_base": round(sr(Pbv),3), "sr_champ": round(sr(Pcv),3), "sr_diff": round(sr(Pcv)-sr(Pbv),3),
  "sr_base_h1": round(sr(Pbv[:h]),3), "sr_champ_h1": round(sr(Pcv[:h]),3),
  "sr_base_h2": round(sr(Pbv[h:]),3), "sr_champ_h2": round(sr(Pcv[h:]),3),
  "boot_ci95_iid": [round(lov,6), round(hiv,6)],
  "turnover_base": round(float(Tbv),4), "turnover_champ": round(float(Tcv),4),
  "note": "diagnostic only; no verdict authority per pre-registration",
}
p1 = src > srb
p2 = (src_h1 := sr(Pc[:h])) > (srb_h1 := sr(Pb[:h])) and sr(Pc[h:]) > sr(Pb[h:])
p3 = (lo > 0) or (hi < 0)
p4 = T >= 100
res["gate"] = {"1_full_oos_better": bool(p1), "2_both_halves_better": bool(p2),
               "3_boot_ci_excludes_zero": bool(p3), "4_n_oos_ge_100": bool(p4),
               "verdict": "PROVEN" if all([p1,p2,p3,p4]) else "NOT_PROVEN"}
# skew/kurt of champion and base
for lab, P in (("champ", Pc), ("base", Pb)):
    m, sd = P.mean(), P.std(ddof=1); S = m/sd*math.sqrt(365)
    sk = float(((P-m)**3).mean()/sd**3); ku = float(((P-m)**4).mean()/sd**4)
    res.setdefault("moments", {})[lab] = {"skew": round(sk,3), "kurt": round(ku,3),
        "psr_vs_zero": round(float(norm.cdf(S*math.sqrt(T-1)/math.sqrt(max(1e-12,1-sk*S+(ku-1)/4*S**2)))),4)}
tstat = float(d.mean()/(d.std(ddof=1)/math.sqrt(len(d))))
res["primary"]["paired_t_stat"] = round(tstat,3)
res["primary"]["paired_p_two_sided"] = round(float(2*(1-norm.cdf(abs(tstat)))),4)
res["primary"]["boot_ci95_sr_units"] = [round(lo/d.std(ddof=1)*math.sqrt(365),3), round(hi/d.std(ddof=1)*math.sqrt(365),3)]
json.dump(res, open(LANE+"round7_gate_yahoo5y_20261214.json","w"), indent=1)
print(json.dumps(res, indent=1))
