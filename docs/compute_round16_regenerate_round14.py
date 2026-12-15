"""Round 16: regenerate the lost round-14 script/artifact (equities accumulated trial family DSR)
and reconcile every round-14 table cell. Same deterministic harness as round 10.
Pre-registered in docs/PREREG_round16_regenerate_round14_20261215.md. Measurement only, no tuning."""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
sys.path.insert(0, LANE)
import rank_multi, discover

EULER = 0.5772156649015329
IS_FRAC = 0.70
MIN_ACTIVE = 25
CLS = "equities"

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

def sweep_equities(syms, cost):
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
    return {'N': N, 'T': T, 'obs': obs, 'dsr': d, 'sr0': sr0, 'trial_std': sd,
            'trial_mean': float(np.mean(trials)), 'trial_max': float(np.max(trials)),
            'skew': sk, 'kurt': ku, 'cost_bps': cost,
            'champion': {'symbol': ch['symbol'], 'family': ch['family'], 'params': ch['params'],
                         'active_bars': ch['oos']['active_bars'], 'max_dd': ch['oos']['max_dd'],
                         'is_sharpe': ch['is_sharpe']}}

data = rank_multi.load_data()[CLS]
ladder = {}
for cost in (2.5, 5.0, 10.0):
    r = sweep_equities(data, cost)
    ladder[f"{cost:.1f}"] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()
                             if k != 'champion'}
    ladder[f"{cost:.1f}"]['champion'] = {k: (round(v, 6) if isinstance(v, float) else v)
                                        for k, v in r['champion'].items()}

# ---- validation against stored artifacts (pass rule from the prereg) ----
r8 = json.load(open(LANE + "round8_perclass_dsr_20261214.json"))['classes'][CLS]
r10 = json.load(open(LANE + "round10_uniform5bps_dsr_20261214.json"))['classes'][CLS]
def close(a, b, tol=1e-4): return abs(float(a) - float(b)) <= tol
val = {
 'at_2p5bps_vs_round8': {
   'dsr': [r8['dsr'], ladder['2.5']['dsr'], close(r8['dsr'], ladder['2.5']['dsr'])],
   'obs': [r8['champion']['oos_ann_sharpe'], ladder['2.5']['obs'], close(r8['champion']['oos_ann_sharpe'], ladder['2.5']['obs'])],
   'N': [r8['n_trials'], ladder['2.5']['N'], r8['n_trials'] == ladder['2.5']['N']],
   'champion': [r8['champion']['symbol'], ladder['2.5']['champion']['symbol'], r8['champion']['symbol'] == ladder['2.5']['champion']['symbol']]},
 'at_5bps_vs_round10': {
   'dsr': [r10['dsr'], ladder['5.0']['dsr'], close(r10['dsr'], ladder['5.0']['dsr'])],
   'obs': [r10['champion']['oos_ann_sharpe'], ladder['5.0']['obs'], close(r10['champion']['oos_ann_sharpe'], ladder['5.0']['obs'])],
   'sr0': [r10['sr0_expected_max_under_null'], ladder['5.0']['sr0'], close(r10['sr0_expected_max_under_null'], ladder['5.0']['sr0'])],
   'trial_mean': [r10['trial_sr_mean'], ladder['5.0']['trial_mean'], close(r10['trial_sr_mean'], ladder['5.0']['trial_mean'])],
   'trial_std': [r10['trial_sr_std'], ladder['5.0']['trial_std'], close(r10['trial_sr_std'], ladder['5.0']['trial_std'])],
   'N': [r10['n_trials'], ladder['5.0']['N'], r10['n_trials'] == ladder['5.0']['N']],
   'T': [r10['T'], ladder['5.0']['T'], r10['T'] == ladder['5.0']['T']],
   'champion': [r10['champion']['symbol'], ladder['5.0']['champion']['symbol'], r10['champion']['symbol'] == ladder['5.0']['champion']['symbol']],
   'active_bars': [r10['champion']['active_bars'], ladder['5.0']['champion']['active_bars'], r10['champion']['active_bars'] == ladder['5.0']['champion']['active_bars']]},
}
val_ok = all(v[2] for g in val.values() for v in g.values())

# ---- reconcile the round-14 table cells (verbatim from the log) ----
c14 = {'N': 48, 'T': 300, 'champion_symbol': 'SPY', 'champion_family': 'trend_pullback',
       'params': "{'fast': 20, 'slow': 50, 'lo': 50}", 'active_bars': 16,
       'oos_sr': 2.050, 'trial_mean': -0.095, 'trial_std': 0.786, 'sr0': 1.777, 'dsr': 0.7026}
u = ladder['5.0']; o = ladder['2.5']
recon = {}
def cell(name, claimed, fresh5, fresh2):
    recon[name] = {'claimed': claimed, 'fresh_5bps': float(fresh5), 'match_5bps': bool(close(claimed, fresh5)),
                   'fresh_2p5bps': float(fresh2), 'match_2p5bps': bool(close(claimed, fresh2)),
                   'match_2p5bps_rounded3': bool(abs(claimed - round(fresh2, 3)) <= 1e-9),
                   'convention_matched': ('5bps' if close(claimed, fresh5) else ('2.5bps' if close(claimed, fresh2) else ('2.5bps@3dp' if abs(claimed - round(fresh2, 3)) <= 1e-9 else 'none')))}
cell('N', c14['N'], u['N'], o['N']); cell('T', c14['T'], u['T'], o['T'])
cell('dsr', c14['dsr'], u['dsr'], o['dsr'])
cell('active_bars', c14['active_bars'], u['champion']['active_bars'], o['champion']['active_bars'])
cell('trial_mean', c14['trial_mean'], u['trial_mean'], o['trial_mean'])
cell('trial_std', c14['trial_std'], u['trial_std'], o['trial_std'])
cell('sr0', c14['sr0'], u['sr0'], o['sr0'])
cell('oos_sr', c14['oos_sr'], u['obs'], o['obs'])
recon['champion_symbol'] = {'claimed': c14['champion_symbol'], 'fresh_5bps': u['champion']['symbol'],
                            'match_5bps': c14['champion_symbol'] == u['champion']['symbol']}
recon['champion_family'] = {'claimed': c14['champion_family'], 'fresh_5bps': u['champion']['family'],
                            'match_5bps': c14['champion_family'] == u['champion']['family']}
recon['params'] = {'claimed': c14['params'], 'fresh_5bps': u['champion']['params'],
                   'match_5bps': c14['params'] == u['champion']['params']}

verdicts = {k: ('PROVEN' if (v['dsr'] >= 0.95 and v['N'] >= 12 and v['T'] >= 100) else 'NOT_PROVEN')
            for k, v in ladder.items()}
out = {'generated': '2026-12-15T13:50:00-05:00',
       'prereg': 'docs/PREREG_round16_regenerate_round14_20261215.md',
       'item': 'regenerate the lost round-14 script/artifact (equities accumulated trial family DSR @5bps) + reconcile round-14 table cells',
       'definition': 'multi_ohlcv.json equities, 8 symbols x 1000 bars, 70/30 split, rank_multi.GRID, MIN_ACTIVE=25, DSR with sr0 Euler-Mascheroni formula',
       'validation': val, 'validation_all_ok': bool(val_ok),
       'cost_ladder': ladder, 'verdicts': verdicts,
       'round14_cell_reconciliation': recon}
json.dump(out, open(LANE + 'round16_regenerated_round14_20261215.json', 'w'), indent=1)
json.dump(out, open('C:/Users/zerou/AppData/Local/hermes/cache/scratch/antigravity_review_repo/docs/round16_regenerated_round14_20261215.json', 'w'), indent=1)

print("validation_all_ok =", val_ok)
for k, v in ladder.items():
    print(f"cost {k} bps: N={v['N']} T={v['T']} obs={v['obs']:.4f} sr0={v['sr0']:.4f} mean={v['trial_mean']:.4f} std={v['trial_std']:.4f} DSR={v['dsr']:.4f} {verdicts[k]} champ={v['champion']['symbol']} {v['champion']['family']} {v['champion']['params']} active={v['champion']['active_bars']}")
for k, v in recon.items():
    print(k, v)
