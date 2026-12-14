"""Round 10: uniform 5 bps/side robustness re-check of all 8 per-class DSRs.
Pre-registered in docs/PREREG_uniform5bps_dsr_20261214.md (repo commit 89f2933). Measurement only.
Same construction as compute_round8_perclass_dsr.py (7 classes) + compute_round9_etf_dsr.py (ETF),
with every class's cost_bps_side overridden to 5.0 in both IS selection and OOS measurement.
Validation: cost_override=None must reproduce the stored round-8 and round-9 numbers first.
"""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
sys.path.insert(0, LANE)
import rank_multi, discover

EULER = 0.5772156649015329
IS_FRAC = 0.70
MIN_ACTIVE = 25
CLOSE_ONLY = ['ema_cross', 'rsi_mr', 'bollinger', 'momentum']
UNIFORM_COST = 5.0

def psr(obs, n, skew, kurt):
    den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
    return float(norm.cdf(obs * math.sqrt(n-1) / den))

def dsr(obs, n, skew, kurt, trials):
    t = [x for x in trials if np.isfinite(x)]
    var = float(np.var(t, ddof=1)); N = len(t)
    sr0 = math.sqrt(var) * ((1-EULER)*norm.ppf(1-1/N) + EULER*norm.ppf(1-1/(N*math.e)))
    den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
    return float(norm.cdf((obs-sr0)*math.sqrt(n-1)/den)), sr0, N, math.sqrt(var)

def mom_skew_kurt(rets):
    x = np.asarray(rets, float); m = x.mean(); s = x.std(ddof=1)
    return float(((x-m)**3).mean()/s**3), float(((x-m)**4).mean()/s**4)

def sweep_7classes(data, cost_override):
    out = {}
    for cls, syms in data.items():
        cost = rank_multi.CLASSES[cls]['cost_bps_side'] if cost_override is None else cost_override
        instances = []
        for sym, rows in syms.items():
            c = [r[4] for r in rows]; h = [r[2] for r in rows]; l = [r[3] for r in rows]
            cut = int(len(c) * IS_FRAC)
            for fam, grid in rank_multi.GRID.items():
                best = None
                for params in grid:
                    pos = rank_multi.make_pos(fam, params, c, h, l)
                    st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost))
                    if st['active_bars'] < MIN_ACTIVE: continue
                    if best is None or st['ann_sharpe'] > best[0]:
                        best = (st['ann_sharpe'], params, pos, st)
                if best is None: continue
                _, params, pos, st_is = best
                oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
                st_oos = discover.stats(oos)
                instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                                  'is_sharpe': st_is['ann_sharpe'], 'oos': st_oos, 'oos_rets': oos})
        instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
        ch = instances[0]
        trials = [i['oos']['ann_sharpe'] for i in instances]
        sk, ku = mom_skew_kurt(ch['oos_rets']); obs = ch['oos']['ann_sharpe']; T = len(ch['oos_rets'])
        d, sr0, N, sd = dsr(obs, T, sk, ku, trials)
        out[cls] = {'instances': instances, 'trials': trials, 'champion': ch, 'obs': obs, 'T': T,
                    'skew': sk, 'kurt': ku, 'sr0': sr0, 'dsr': d, 'N': N, 'trial_std': sd,
                    'trial_mean': float(np.mean(trials)), 'trial_max': float(np.max(trials)),
                    'cost_bps': cost}
    return out

def sweep_etf(data, cost_override):
    cost = 6.0 if cost_override is None else cost_override
    syms = sorted(data.keys())
    dates = [r[0] for r in data['SPY']]
    instances = []
    for sym in syms:
        m = dict(data[sym]); rows = [(t, m[t]) for t in dates if t in m]
        c = [r[1] for r in rows]; cut = int(len(c) * IS_FRAC)
        for fam in CLOSE_ONLY:
            best = None
            for params in rank_multi.GRID[fam]:
                pos = rank_multi.make_pos(fam, params, c, c, c)
                st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost))
                if st['active_bars'] < MIN_ACTIVE: continue
                if best is None or st['ann_sharpe'] > best[0]:
                    best = (st['ann_sharpe'], params, pos, st)
            if best is None: continue
            _, params, pos, st_is = best
            oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
            st_oos = discover.stats(oos)
            instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                              'is_sharpe': st_is['ann_sharpe'], 'oos': st_oos, 'oos_rets': oos})
    instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
    ch = instances[0]
    trials = [i['oos']['ann_sharpe'] for i in instances]
    sk, ku = mom_skew_kurt(ch['oos_rets']); obs = ch['oos']['ann_sharpe']; T = len(ch['oos_rets'])
    d, sr0, N, sd = dsr(obs, T, sk, ku, trials)
    return {'instances': instances, 'trials': trials, 'champion': ch, 'obs': obs, 'T': T,
            'skew': sk, 'kurt': ku, 'sr0': sr0, 'dsr': d, 'N': N, 'trial_std': sd,
            'trial_mean': float(np.mean(trials)), 'trial_max': float(np.max(trials)),
            'cost_bps': cost}

data7 = rank_multi.load_data()
etf = json.load(open(LANE + "etf_daily_20261214.json"))
r8 = json.load(open(LANE + "round8_perclass_dsr_20261214.json"))
r9 = json.load(open(LANE + "round9_etf_dsr_20261214.json"))

# ---- Stage 1: validation (original class costs) ----
print("stage 1: validation at original class costs ...", flush=True)
orig7 = sweep_7classes(data7, None)
orig_etf = sweep_etf(etf, None)
repro = {}; repro_ok = True
for cls, r in orig7.items():
    s = r8['classes'][cls]
    ok = (r['N'] == s['n_trials'] and abs(r['obs'] - s['champion']['oos_ann_sharpe']) <= 1e-3
          and abs(r['dsr'] - s['dsr']) <= 1e-3 and abs(r['sr0'] - s['sr0_expected_max_under_null']) <= 1e-3
          and abs(r['trial_std'] - s['trial_sr_std']) <= 1e-3
          and abs(r['skew'] - s['skew']) < 0.002 and abs(r['kurt'] - s['kurt']) < 0.01
          and r['champion']['symbol'] == s['champion']['symbol'])
    repro[cls] = {'stored_dsr': s['dsr'], 'recomputed_dsr': round(r['dsr'], 4),
                  'stored_obs': s['champion']['oos_ann_sharpe'], 'recomputed_obs': round(r['obs'], 4),
                  'stored_N': s['n_trials'], 'recomputed_N': r['N'], 'ok': bool(ok)}
    repro_ok = repro_ok and ok
ok_etf = (orig_etf['N'] == r9['N'] and abs(orig_etf['obs'] - r9['champion']['oos_sharpe']) <= 1e-3
          and abs(orig_etf['dsr'] - r9['dsr']) <= 1e-3 and abs(orig_etf['sr0'] - r9['sr0']) <= 1e-3
          and orig_etf['champion']['symbol'] == r9['champion']['symbol'])
repro['etf'] = {'stored_dsr': r9['dsr'], 'recomputed_dsr': round(orig_etf['dsr'], 4),
                'stored_obs': r9['champion']['oos_sharpe'], 'recomputed_obs': round(orig_etf['obs'], 4),
                'stored_N': r9['N'], 'recomputed_N': orig_etf['N'], 'ok': bool(ok_etf)}
repro_ok = repro_ok and ok_etf
print("reproduction all_ok =", repro_ok, flush=True)

# ---- Stage 2: uniform 5 bps/side ----
print("stage 2: uniform 5 bps/side sweeps ...", flush=True)
u7 = sweep_7classes(data7, UNIFORM_COST)
u_etf = sweep_etf(etf, UNIFORM_COST)
allu = dict(u7); allu['etf'] = u_etf

classes_out = {}
for cls in ['equities', 'forex', 'commodities', 'futures', 'bonds', 'mutual_funds', 'crypto', 'etf']:
    r = allu[cls]
    stored = r8['classes'][cls] if cls in r8['classes'] else None
    stored_dsr = stored['dsr'] if stored else r9['dsr']
    stored_obs = stored['champion']['oos_ann_sharpe'] if stored else r9['champion']['oos_sharpe']
    stored_sym = stored['champion']['symbol'] if stored else r9['champion']['symbol']
    stored_fam = stored['champion']['family'] if stored else r9['champion']['family']
    verdict = 'NOT_TESTED' if r['N'] < 12 else ('PROVEN' if (r['dsr'] >= 0.95 and r['T'] >= 100 and repro_ok) else 'NOT_PROVEN')
    classes_out[cls] = {
        'cost_bps_side': UNIFORM_COST,
        'n_trials': r['N'],
        'trial_sr_mean': round(r['trial_mean'], 4), 'trial_sr_std': round(r['trial_std'], 4),
        'trial_sr_max': round(r['trial_max'], 4),
        'champion': {'symbol': r['champion']['symbol'], 'family': r['champion']['family'],
                     'params': r['champion']['params'],
                     'oos_ann_sharpe': round(r['obs'], 4), 'is_sharpe': round(r['champion']['is_sharpe'], 4),
                     'active_bars': r['champion']['oos']['active_bars'],
                     'max_dd': r['champion']['oos']['max_dd']},
        'champion_changed_vs_stored': bool(r['champion']['symbol'] != stored_sym or r['champion']['family'] != stored_fam),
        'T': r['T'], 'skew': round(r['skew'], 3), 'kurt': round(r['kurt'], 3),
        'sr0_expected_max_under_null': round(r['sr0'], 4),
        'dsr': round(r['dsr'], 4), 'psr_vs_zero': round(psr(r['obs'], r['T'], r['skew'], r['kurt']), 4),
        'stored_dsr_original_cost': stored_dsr, 'stored_obs_original_cost': stored_obs,
        'delta_dsr_vs_original_cost': round(r['dsr'] - stored_dsr, 4),
        'verdict': verdict,
    }
    print(f"{cls:13s} N={r['N']:3d} std={r['trial_std']:.3f} obs={r['obs']:.3f} sr0={r['sr0']:.3f} "
          f"DSR={r['dsr']:.4f} (was {stored_dsr}) {verdict} champ={r['champion']['symbol']} {r['champion']['family']}", flush=True)

# ETF secondary: with 19 prior ETF hypothesis trials
prior = []
for fn in ['hyp_etf_xs_momentum_20261214.json', 'hyp_etf_tsmom_longflat_20261214.json', 'hyp_etf_dual_momentum_20261214.json']:
    h = json.load(open(LANE + fn))
    prior.append(h['primary']['OOS']['sharpe'])
    for k, v in h.get('sensitivity_disclosed_not_selected', {}).items():
        prior.append(v['OOS']['sharpe'])
etf_plus_trials = u_etf['trials'] + prior
d_plus, sr0_plus, N_plus, sd_plus = dsr(u_etf['obs'], u_etf['T'], u_etf['skew'], u_etf['kurt'], etf_plus_trials)

any_proven = any(v['verdict'] == 'PROVEN' for v in classes_out.values())
overall = ('NOT_TESTED' if not repro_ok else ('ROBUST_NO_CLASS_PROVEN' if not any_proven else 'SEE_PER_CLASS'))
out = {
    'generated': '2026-12-14T12:55:00',
    'prereg': 'docs/PREREG_uniform5bps_dsr_20261214.md',
    'cost_convention': 'uniform 5.0 bps/side for every class, in IS selection and OOS measurement',
    'validation_reproduction': {'per_class': repro, 'all_ok': bool(repro_ok)},
    'classes': classes_out,
    'secondary_no_verdict_authority': {
        'etf_with_19_prior_hypothesis_trials': {'N': N_plus, 'trial_std': round(sd_plus, 4),
            'sr0': round(sr0_plus, 4), 'dsr': round(d_plus, 4)},
    },
    'verdict': overall,
}
json.dump(out, open(LANE + 'round10_uniform5bps_dsr_20261214.json', 'w'), indent=1)
print("VERDICT:", overall)
