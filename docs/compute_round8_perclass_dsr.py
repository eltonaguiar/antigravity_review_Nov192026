"""Round 8: per-asset-class Deflated Sharpe, one trial family per class (never pooled).
Pre-registered in PREREG_perclass_dsr_20261214.md. Measurement only.
Families = the rank_multi discovery-sweep instances per class, reconstructed deterministically
from multi_ohlcv.json with rank_multi.py unchanged. ETF has only N=5 trials => NOT_TESTED.
"""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
sys.path.insert(0, LANE)
import rank_multi
import discover

EULER = 0.5772156649015329

def psr(obs, n, skew, kurt):
    den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
    return float(norm.cdf(obs * math.sqrt(n-1) / den))

def dsr(obs, n, skew, kurt, trials):
    t = [x for x in trials if np.isfinite(x)]
    var = float(np.var(t, ddof=1)); N = len(t)
    sr0 = math.sqrt(var) * ((1-EULER)*norm.ppf(1-1/N) + EULER*norm.ppf(1-1/(N*math.e)))
    den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
    return float(norm.cdf((obs-sr0)*math.sqrt(n-1)/den)), sr0, N, math.sqrt(var)

def run_with_streams(data, is_frac=0.7, min_active=25):
    results = {}
    for cls, syms in data.items():
        cost = rank_multi.CLASSES[cls]['cost_bps_side']
        instances = []
        for sym, rows in syms.items():
            c = [r[4] for r in rows]; h = [r[2] for r in rows]; l = [r[3] for r in rows]
            n = len(c); cut = int(n * is_frac)
            for fam, grid in rank_multi.GRID.items():
                best = None
                for params in grid:
                    pos = rank_multi.make_pos(fam, params, c, h, l)
                    st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost))
                    if st['active_bars'] < min_active:
                        continue
                    if best is None or st['ann_sharpe'] > best[0]:
                        best = (st['ann_sharpe'], params, pos, st)
                if best is None:
                    continue
                _, params, pos, st_is = best
                oos_rets = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
                st_oos = discover.stats(oos_rets)
                instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                                  'is': st_is, 'oos': st_oos, 'oos_rets': oos_rets})
        instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
        top5 = instances[:5]
        L = min(len(i['oos_rets']) for i in top5) if top5 else 0
        port = [sum(i['oos_rets'][len(i['oos_rets']) - L + t] for i in top5) / len(top5) for t in range(L)] if top5 else []
        results[cls] = {'instances': instances, 'top5': top5,
                        'portfolio_top5': discover.stats(port) if port else {}}
    return results

data = rank_multi.load_data()
stored = json.load(open(LANE + "multi_results_20261212T193914.json"))
re = run_with_streams(data)

# Reproduction clause
repro = {}; repro_ok = True
for cls in stored:
    s = stored[cls]; r = re[cls]
    n_ok = (len(r['instances']) == s['n_instances'])
    best_ok = abs(r['top5'][0]['oos']['ann_sharpe'] - s['top5'][0]['oos']['ann_sharpe']) <= 0.001
    top5_n = sum(1 for a, b in zip(r['top5'], s['top5']) if a['symbol'] == b['symbol'] and a['family'] == b['family'] and abs(a['oos']['ann_sharpe']-b['oos']['ann_sharpe']) <= 0.001)
    repro[cls] = {'n_instances_reproduced': len(r['instances']), 'n_instances_stored': s['n_instances'],
                  'n_ok': n_ok, 'top5_matches_of_5': top5_n,
                  'best_repro': r['top5'][0]['oos']['ann_sharpe'], 'best_stored': s['top5'][0]['oos']['ann_sharpe'],
                  'best_ok': bool(best_ok)}
    if not (n_ok and best_ok):
        repro_ok = False

out = {'generated': '2026-12-14T06:50:00', 'prereg': 'PREREG_perclass_dsr_20261214.md',
       'family_source': 'rank_multi.py discovery sweep on multi_ohlcv.json, reconstructed deterministically',
       'stored_artifact': 'multi_results_20261212T193914.json',
       'reproduction': {'per_class': repro, 'all_ok': bool(repro_ok)},
       'classes': {}, 'etf': None}

for cls, r in re.items():
    inst = r['instances']
    srs = [i['oos']['ann_sharpe'] for i in inst]
    champ = inst[0]  # max OOS ann_sharpe, same sort as rank_multi
    rets = np.array(champ['oos_rets'], float)
    T = len(rets); m = float(rets.mean()); sd = float(rets.std(ddof=1))
    skew = float(((rets-m)**3).mean()/sd**3); kurt = float(((rets-m)**4).mean()/sd**4)
    obs = float(champ['oos']['ann_sharpe'])
    N = len(srs)
    if N >= 12 and T >= 100:
        d, sr0, N2, tstd = dsr(obs, T, skew, kurt, srs)
        verdict = 'PROVEN' if (d >= 0.95 and repro_ok) else 'NOT_PROVEN'
        if not repro_ok: verdict = 'NOT_TESTED'
        out['classes'][cls] = {
            'n_trials': N, 'trial_sr_mean': round(float(np.mean(srs)), 3),
            'trial_sr_std': round(tstd, 3), 'trial_sr_min': round(min(srs), 3), 'trial_sr_max': round(max(srs), 3),
            'champion': {'symbol': champ['symbol'], 'family': champ['family'], 'params': champ['params'],
                         'oos_ann_sharpe': obs, 'active_bars': champ['oos']['active_bars'],
                         'total_ret': champ['oos']['total_ret'], 'max_dd': champ['oos']['max_dd']},
            'T': T, 'skew': round(skew, 3), 'kurt': round(kurt, 3),
            'sr0_expected_max_under_null': round(sr0, 3),
            'dsr': round(d, 4), 'psr_vs_zero': round(psr(obs, T, skew, kurt), 4),
            'verdict': verdict,
            'portfolio_top5_diag': round(r['portfolio_top5'].get('ann_sharpe', float('nan')), 3),
            'family_bests_diag': stored[cls].get('family_best_sharpe')}
    else:
        out['classes'][cls] = {'n_trials': N, 'verdict': 'NOT_TESTED', 'reason': 'N<12 or T<100'}

# ETF artifact
etf = json.load(open(LANE + "hyp_etf_xs_momentum_20261214.json"))
etf_srs = [etf['primary']['OOS']['sharpe']] + [v['OOS']['sharpe'] for v in etf.get('sensitivity_disclosed_not_selected', {}).values()]
out['etf'] = {'source': 'hyp_etf_xs_momentum_20261214.json', 'n_trials': len(etf_srs),
              'trial_oos_sharpes': etf_srs, 'verdict': 'NOT_TESTED',
              'reason': 'N=%d < 12 floor (round 5 rule); no DSR computed' % len(etf_srs)}

out['verdict'] = 'NO_CLASS_PROVEN' if not any(v.get('verdict') == 'PROVEN' for v in out['classes'].values()) else 'SEE_PER_CLASS'
json.dump(out, open(LANE + "round8_perclass_dsr_20261214.json", 'w'), indent=1)
print(json.dumps(out, indent=1))
