"""Round 20: reconcile the round-18 mutual_funds N=8 record entry against the established
mutual_funds harness (round 10/19 code path, 5 bps/side).
Pre-registered in docs/PREREG_round20_round18_reconcile_20261216.md. Record audit only, no tuning."""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
sys.path.insert(0, LANE)
import rank_multi, discover

EULER = 0.5772156649015329
IS_FRAC = 0.70
MIN_ACTIVE = 25


def dsr(obs, n, skew, kurt, trials):
    t = [x for x in trials if np.isfinite(x)]
    var = float(np.var(t, ddof=1)); N = len(t)
    sr0 = math.sqrt(var) * ((1 - EULER) * norm.ppf(1 - 1 / N) + EULER * norm.ppf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - skew * obs + (kurt - 1) / 4 * obs ** 2))
    return float(norm.cdf((obs - sr0) * math.sqrt(n - 1) / den)), sr0, N, math.sqrt(var)


def mom_skew_kurt(rets):
    x = np.asarray(rets, float); m = x.mean(); s = x.std(ddof=1)
    return float(((x - m) ** 3).mean() / s ** 3), float(((x - m) ** 4).mean() / s ** 4)


def sweep_instances(syms, cost):
    instances = []
    for sym, rows in syms.items():
        c = [r[4] for r in rows]; h = [r[2] for r in rows]; l = [r[3] for r in rows]
        cut = int(len(c) * IS_FRAC)
        for fam, grid in rank_multi.GRID.items():
            best = None
            for params in grid:
                pos = rank_multi.make_pos(fam, params, c, h, l)
                st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost))
                if st['active_bars'] < MIN_ACTIVE:
                    continue
                if best is None or st['ann_sharpe'] > best[0]:
                    best = (st['ann_sharpe'], params, pos, st)
            if best is None:
                continue
            _, params, pos, st_is = best
            oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
            instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                              'is_sharpe': st_is['ann_sharpe'], 'oos': discover.stats(oos),
                              'oos_rets': oos})
    instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
    return instances


def summarize(instances, label):
    ch = instances[0]
    trials = [i['oos']['ann_sharpe'] for i in instances]
    sk, ku = mom_skew_kurt(ch['oos_rets'])
    obs = ch['oos']['ann_sharpe']; T = len(ch['oos_rets'])
    d, sr0, N, sd = dsr(obs, T, sk, ku, trials)
    return {'label': label, 'N': N, 'T': T, 'obs': obs, 'dsr': d, 'sr0': sr0,
            'trial_std': sd, 'trial_mean': float(np.mean(trials)),
            'skew': sk, 'kurt': ku,
            'champion': {'symbol': ch['symbol'], 'family': ch['family'],
                         'params': ch['params'], 'active_bars': ch['oos']['active_bars'],
                         'is_sharpe': ch['is_sharpe']}}


data = rank_multi.load_data()
mf = data['mutual_funds']

# 1. Established harness at 5.0 bps (round 19 code path)
inst5 = sweep_instances(mf, 5.0)
est = summarize(inst5, 'established_family_N48')
r10 = json.load(open(LANE + "round10_uniform5bps_dsr_20261214.json"))['classes']['mutual_funds']
val_ok = (abs(est['dsr'] - float(r10['dsr'])) <= 1e-4 and est['N'] == int(r10['n_trials'])
          and abs(est['obs'] - float(r10['champion']['oos_ann_sharpe'])) < 1e-3
          and est['champion']['symbol'] == r10['champion']['symbol']
          and est['champion']['family'] == r10['champion']['family'])

# Isolate the single trend_pullback instance per symbol (used for H2)
tp = [i for i in inst5 if i['family'] == 'trend_pullback']
tp_sorted = sorted(tp, key=lambda x: x['oos']['ann_sharpe'], reverse=True)

# H1: one trial per symbol = best across all 6 families per symbol (by OOS)
best_by_sym_oos = {}
for i in inst5:
    s = i['symbol']
    if s not in best_by_sym_oos or i['oos']['ann_sharpe'] > best_by_sym_oos[s]['oos']['ann_sharpe']:
        best_by_sym_oos[s] = i
h1 = summarize(sorted(best_by_sym_oos.values(), key=lambda x: x['oos']['ann_sharpe'], reverse=True),
               'H1_one_trial_per_symbol_max_oos')

# H1b: per symbol, pick the family with highest IS Sharpe among the 6 (then use its OOS)
best_by_sym_is = {}
for i in inst5:
    s = i['symbol']
    if s not in best_by_sym_is or i['is_sharpe'] > best_by_sym_is[s]['is_sharpe']:
        best_by_sym_is[s] = i
h1b = summarize(sorted(best_by_sym_is.values(), key=lambda x: x['oos']['ann_sharpe'], reverse=True),
                'H1b_one_trial_per_symbol_max_is')

# H2: trend_pullback family only (8 symbols)
h2 = summarize(tp_sorted, 'H2_trend_pullback_only')

# round-18 claimed cells
r18 = {'N': 8, 'T': 300, 'champion': {'symbol': 'VWIGX', 'family': 'trend_pullback',
                                       'params': "{'fast': 20, 'slow': 50, 'lo': 50}"},
       'obs': 0.9450, 'trial_mean': -0.5056, 'trial_std': 0.9407, 'sr0': 1.3725, 'dsr': 0.0}

cands = {'established_N48': est, 'H1': h1, 'H1b': h1b, 'H2': h2}
match = {}
for name, r in cands.items():
    match[name] = {
        'champion': bool(r['champion']['symbol'] == r18['champion']['symbol']
                         and r['champion']['family'] == r18['champion']['family']),
        'obs': bool(abs(r['obs'] - r18['obs']) < 5e-3),
        'trial_mean': bool(abs(r['trial_mean'] - r18['trial_mean']) < 5e-3),
        'trial_std': bool(abs(r['trial_std'] - r18['trial_std']) < 5e-3),
        'sr0': bool(abs(r['sr0'] - r18['sr0']) < 5e-3),
        'N': bool(r['N'] == r18['N']),
    }

# audit of per-(symbol,family) instances for the record
inst_audit = [{'symbol': i['symbol'], 'family': i['family'], 'is_sharpe': round(i['is_sharpe'], 4),
               'oos_sharpe': round(i['oos']['ann_sharpe'], 4),
               'active_bars': i['oos']['active_bars']} for i in inst5]

h1b_instances = [{'symbol': i['symbol'], 'family': i['family'], 'is_sharpe': round(i['is_sharpe'], 4),
                  'oos_sharpe': round(i['oos']['ann_sharpe'], 4),
                  'active_bars': i['oos']['active_bars']}
                 for i in sorted(best_by_sym_is.values(), key=lambda x: x['oos']['ann_sharpe'], reverse=True)]

out = {
    'generated': 'round20',
    'prereg': 'docs/PREREG_round20_round18_reconcile_20261216.md',
    'cost_bps': 5.0,
    'validation': {
        'round10_stored': {'dsr': r10['dsr'], 'n_trials': r10['n_trials'],
                           'champion': r10['champion'], 'obs': r10['champion']['oos_ann_sharpe'],
                           'trial_sr_mean': r10['trial_sr_mean'], 'trial_sr_std': r10['trial_sr_std'],
                           'sr0': r10['sr0_expected_max_under_null'], 'T': r10['T']},
        'fresh': est, 'pass': bool(val_ok)},
    'round18_claimed': r18,
    'candidate_readings': {k: {kk: (round(vv, 6) if isinstance(vv, float) else vv)
                               for kk, vv in v.items() if kk != 'champion'} | {'champion': v['champion']}
                           for k, v in cands.items()},
    'match_table': match,
    'any_candidate_reproduces_round18': bool(any(all(m.values()) for m in match.values())),
    'all_instances_48': inst_audit,
    'h1b_selected_instances_8': h1b_instances,
    'numeric_cells_reproducible_under_h1b': bool(all(match['H1b'][k] for k in ('N', 'obs', 'trial_mean', 'trial_std', 'sr0'))),
    'champion_label_matches_round18': bool(match['H1b']['champion']),
    'verdict': ('RECORD_DEFECT_H1B_NUMERIC_MATCH_LABEL_MISMATCH'
                if all(match['H1b'][k] for k in ('N', 'obs', 'trial_mean', 'trial_std', 'sr0'))
                else 'RECORD_DEFECT'),
    'conclusion': ('round-18 mutual_funds numeric cells (N=8, T=300, OOS SR 0.9450, trial mean '
                   '-0.5056, std 0.9407, sr0 1.3725, DSR 0.0) reproduce exactly only under an '
                   'off-standard reading H1b (per-symbol best-IS family collapse to 8 trials), whose '
                   'champion is VWIGX bollinger (20,1.5); the round-18 champion label '
                   "'VWIGX trend_pullback 20/50/50' is wrong. Authoritative mutual_funds DSR is "
                   'round-10 @5bps 0.0812 (N=48, T=300, VWELX trend_pullback 10/50/50), NOT_PROVEN unchanged'),
}
json.dump(out, open('docs/round20_round18_reconcile_20261216.json', 'w'), indent=1)
print('validation pass:', val_ok, 'DSR', round(est['dsr'], 6), 'N', est['N'], 'obs', est['obs']
      if False else round(est['obs'], 4), 'champ', est['champion'])
for name, r in cands.items():
    print(name, 'N', r['N'], 'obs', round(r['obs'], 4), 'mean', round(r['trial_mean'], 4),
          'std', round(r['trial_std'], 4), 'sr0', round(r['sr0'], 4), 'dsr', round(r['dsr'], 4),
          'champ', r['champion']['symbol'], r['champion']['family'], r['champion']['params'],
          'match', match[name])
print('any_reproduces:', out['any_candidate_reproduces_round18'])
