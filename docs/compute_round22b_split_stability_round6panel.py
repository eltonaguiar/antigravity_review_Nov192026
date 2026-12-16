"""Round 22: OOS-split stability of the round-6 PROVEN promotion.
Pre-registered in antigravity_review_repo/docs/PREREG_round22_split_stability_20261216.md (af356f3).
Fixed configs (base 20/50/100, champ 20/50), only the OOS split fraction varies. No tuning."""
import json, math
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
SYMS = ["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","NEARUSDT","BNBUSDT","ADAUSDT","DOGEUSDT"]
COST = 6e-4
raw = json.load(open(LANE+"daily_ohlcv.backup_20261214T010246.json"))

def build(legs, split):
    """Equal-weight 8-name portfolio OOS stream from split fraction. Same as round 6 but parametrised split."""
    out = {}
    for s in SYMS:
        c = np.array([r[4] for r in raw[s]], float); n = len(c); r = c[1:]/c[:-1]-1
        mom = np.zeros(n)
        for i in range(max(legs), n):
            mom[i] = np.mean([np.sign(c[i]/c[i-L]-1) for L in legs])
        w = mom.copy()
        k = int(n*split); prev = 0.0; p = []
        for i in range(k, n-1):
            p.append(w[i]*r[i] - abs(w[i]-prev)*COST); prev = w[i]
        out[s] = np.array(p)
    return np.mean(np.array([out[s] for s in SYMS]), axis=0)

def sr(x):
    x = np.asarray(x, float)
    return float(x.mean()/x.std(ddof=1)*math.sqrt(365))

def boot_ci(d, seed=20261214, draws=5000):
    rng = np.random.default_rng(seed); T = len(d)
    idx = rng.integers(0, T, size=(draws, T))
    m = d[idx].mean(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))

SPLITS = [0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85]
res = {"generated": "2026-12-16T15:23:00-05:00",
       "prereg": "PREREG_round22_split_stability_20261216.md (af356f3)",
       "definition": "equal-weight 8-name crypto portfolio, 6bps/side, flat start; base {20,50,100} vs champ {20,50}; only split fraction varies",
       "splits": {}}

for s in SPLITS:
    Pb = build([20,50,100], s); Pc = build([20,50], s)
    T = len(Pc); h = T//2; d = Pc - Pb
    lo, hi = boot_ci(d)
    row = {
        "n_oos_bars": T,
        "sr_base": round(sr(Pb),4), "sr_champ": round(sr(Pc),4), "sr_diff": round(sr(Pc)-sr(Pb),4),
        "sr_base_h1": round(sr(Pb[:h]),4), "sr_champ_h1": round(sr(Pc[:h]),4),
        "sr_base_h2": round(sr(Pb[h:]),4), "sr_champ_h2": round(sr(Pc[h:]),4),
        "boot_ci95_iid": [round(lo,6), round(hi,6)],
        "cond1_full_oos_better": bool(sr(Pc) > sr(Pb)),
        "cond2_both_halves_better": bool(sr(Pc[:h]) > sr(Pb[:h]) and sr(Pc[h:]) > sr(Pb[h:])),
        "cond3_boot_ci_excludes_zero": bool(lo > 0 or hi < 0),
        "cond4_n_oos_ge_100": bool(T >= 100),
    }
    row["all_conditions"] = bool(row["cond1_full_oos_better"] and row["cond2_both_halves_better"]
                                 and row["cond3_boot_ci_excludes_zero"] and row["cond4_n_oos_ge_100"])
    res["splits"][f"{s:.2f}"] = row

# validity: s=0.70 must reproduce round 6 (champ 1.560 +-0.02, base 0.803 +-0.02)
r70 = res["splits"]["0.70"]
res["validity_s070"] = {
    "champ_sr": r70["sr_champ"], "champ_expected_1560": abs(r70["sr_champ"]-1.560) <= 0.02,
    "base_sr": r70["sr_base"], "base_expected_0803": abs(r70["sr_base"]-0.803) <= 0.02,
}
res["validity_s070"]["valid"] = bool(res["validity_s070"]["champ_expected_1560"] and res["validity_s070"]["base_expected_0803"])

n_pass = sum(1 for k,v in res["splits"].items() if v["all_conditions"])
res["n_splits"] = len(SPLITS)
res["n_splits_all_conditions_pass"] = n_pass
res["verdict"] = "CONFIRMED_ROBUST" if (res["validity_s070"]["valid"] and n_pass == len(SPLITS)) else "NOT_ROBUST"
res["pass_rule"] = "CONFIRMED_ROBUST only if all 7 splits pass all 4 standing-gate conditions AND s=0.70 reproduces round 6"
json.dump(res, open(LANE+"round22b_split_stability_round6panel_20261216.json","w"), indent=1)

for k,v in res["splits"].items():
    print(f"s={k}: n={v['n_oos_bars']} base={v['sr_base']:.3f} champ={v['sr_champ']:.3f} "
          f"h1 {v['sr_base_h1']:.3f}/{v['sr_champ_h1']:.3f} h2 {v['sr_base_h2']:.3f}/{v['sr_champ_h2']:.3f} "
          f"CI[{v['boot_ci95_iid'][0]:.5f},{v['boot_ci95_iid'][1]:.5f}] pass={v['all_conditions']} "
          f"(c1={v['cond1_full_oos_better']} c2={v['cond2_both_halves_better']} c3={v['cond3_boot_ci_excludes_zero']})")
print("validity s0.70:", res["validity_s070"])
print("n pass:", n_pass, "/", len(SPLITS), "-> VERDICT:", res["verdict"])
