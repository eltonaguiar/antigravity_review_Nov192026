"""Round 12: full-grid multiplicity DSR robustness bound for all 8 per-class bests.
Pre-registered in docs/PREREG_fullgrid_multiplicity_20261214.md (repo commit b2bf0e3).
Measurement only: takes round-10 stored per-class quantities unchanged and replaces only N
with the full grid-config evaluation count N_full."""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
REPO = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/antigravity_review_repo/"
sys.path.insert(0, LANE)
import rank_multi

EULER = 0.5772156649015329
CLASSES = ['equities', 'forex', 'commodities', 'futures', 'bonds', 'mutual_funds', 'crypto', 'etf']
CLOSE_ONLY = ['ema_cross', 'rsi_mr', 'bollinger', 'momentum']

def sr0_from_std(std, N):
    return std * ((1 - EULER) * norm.ppf(1 - 1 / N) + EULER * norm.ppf(1 - 1 / (N * math.e)))

def dsr_from(obs, T, skew, kurt, std, N):
    sr0 = sr0_from_std(std, N)
    den = math.sqrt(max(1e-12, 1 - skew * obs + (kurt - 1) / 4 * obs ** 2))
    return float(norm.cdf((obs - sr0) * math.sqrt(T - 1) / den)), float(sr0)

r10 = json.load(open(LANE + "round10_uniform5bps_dsr_20261214.json"))
data7 = rank_multi.load_data()
etf = json.load(open(LANE + "etf_daily_20261214.json"))

# Expected grid config counts
n_cfg_7 = sum(len(g) for g in rank_multi.GRID.values())
n_cfg_etf = sum(len(rank_multi.GRID[f]) for f in CLOSE_ONLY)
n_syms = {c: len(data7[c]) for c in data7}
n_syms['etf'] = len(etf)

out_classes = {}
repro_ok = True
counts_ok = (n_cfg_7 == 44 and n_cfg_etf == 28)
for cls in CLASSES:
    s = r10['classes'][cls]
    obs = float(s['champion']['oos_ann_sharpe'])
    T = int(s['T'])
    skew = float(s['skew']); kurt = float(s['kurt'])
    std = float(s['trial_sr_std'])
    N10 = int(s['n_trials'])
    # validation: reproduce stored round-10 DSR and sr0 from stored inputs
    d10, sr10 = dsr_from(obs, T, skew, kurt, std, N10)
    ok = (abs(d10 - s['dsr']) <= 1e-3 and abs(sr10 - s['sr0_expected_max_under_null']) <= 1e-3)
    repro_ok = repro_ok and ok
    N_full = n_cfg_7 * n_syms[cls] if cls != 'etf' else n_cfg_etf * n_syms[cls]
    d_full, sr_full = dsr_from(obs, T, skew, kurt, std, N_full)
    verdict = 'PROVEN' if (d_full >= 0.95 and N_full >= 12 and T >= 100) else 'NOT_PROVEN'
    out_classes[cls] = {
        'n_symbols': n_syms[cls], 'grid_configs_per_symbol': n_cfg_7 if cls != 'etf' else n_cfg_etf,
        'N_round10': N10, 'N_full': N_full, 'trial_sr_std': round(std, 4),
        'observed_sr': round(obs, 4), 'T': T, 'skew': round(skew, 3), 'kurt': round(kurt, 3),
        'sr0_round10': round(sr10, 4), 'sr0_full': round(sr_full, 4),
        'dsr_round10': round(s['dsr'], 4), 'dsr_full': round(d_full, 4),
        'delta_dsr': round(d_full - s['dsr'], 4), 'verdict': verdict,
        'reproduction_ok': bool(ok),
    }
    print(f"{cls:13s} N10={N10:3d} N_full={N_full:4d} sr0 {sr10:.3f}->{sr_full:.3f} "
          f"DSR {s['dsr']:.4f}->{d_full:.4f} repro_ok={ok} {verdict}", flush=True)

any_proven = any(v['verdict'] == 'PROVEN' for v in out_classes.values())
overall = ('NOT_TESTED' if not (repro_ok and counts_ok) else
           ('ROBUST_NO_CLASS_PROVEN' if not any_proven else 'SEE_PER_CLASS'))
out = {
    'generated': '2026-12-14T18:55:00-05:00',
    'prereg': 'docs/PREREG_fullgrid_multiplicity_20261214.md',
    'source_artifact': 'round10_uniform5bps_dsr_20261214.json',
    'definition': 'N_full = total grid configs evaluated = sum over symbols of sum over families len(GRID[family]); '
                  'all round-10 champion quantities (obs, T, skew, kurt, trial_sr_std) unchanged; only N replaced',
    'grid_configs_per_symbol_7classes': n_cfg_7,
    'grid_configs_per_symbol_etf': n_cfg_etf,
    'validation': {'reproduction_all_ok': bool(repro_ok), 'counts_ok': bool(counts_ok)},
    'classes': out_classes,
    'verdict': overall,
}
json.dump(out, open(LANE + "round12_fullgrid_multiplicity_dsr_20261214.json", 'w'), indent=1)
json.dump(out, open(REPO + "docs/round12_fullgrid_multiplicity_dsr_20261214.json", 'w'), indent=1)
print("repro_all_ok =", repro_ok, "counts_ok =", counts_ok, "VERDICT:", overall)
