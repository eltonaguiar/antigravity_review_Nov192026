"""Round 19: 10 bps/side secondary ladder rung across all 7 classes.
Same deterministic harness as round 16 (which ran equities only).
Pre-registered in docs/PREREG_round19_10bps_ladder_20261215.md. Measurement only, no tuning."""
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
    sr0 = math.sqrt(var) * ((1-EULER)*norm.ppf(1-1/N) + EULER*norm.ppf(1-1/(N*math.e)))
    den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
    return float(norm.cdf((obs-sr0)*math.sqrt(n-1)/den)), sr0, N, math.sqrt(var)

def mom_skew_kurt(rets):
    x = np.asarray(rets, float); m = x.mean(); s = x.std(ddof=1)
    return float(((x-m)**3).mean()/s**3), float(((x-m)**4).mean()/s**4)

def sweep(syms, cost):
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
            instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                              'is_sharpe': st_is['ann_sharpe'], 'oos': discover.stats(oos), 'oos_rets': oos})
    instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
    ch = instances[0]
    trials = [i['oos']['ann_sharpe'] for i in instances]
    sk, ku = mom_skew_kurt(ch['oos_rets']); obs = ch['oos']['ann_sharpe']; T = len(ch['oos_rets'])
    d, sr0, N, sd = dsr(obs, T, sk, ku, trials)
    return {'N': N, 'T': T, 'obs': obs, 'dsr': d, 'sr0': sr0, 'trial_std': sd,
            'trial_mean': float(np.mean(trials)), 'skew': sk, 'kurt': ku, 'cost_bps': cost,
            'champion': {'symbol': ch['symbol'], 'family': ch['family'], 'params': ch['params'],
                         'active_bars': ch['oos']['active_bars'], 'is_sharpe': ch['is_sharpe']}}

def rnd(r):
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items() if k != 'champion'} | {
        'champion': {k: (round(v, 6) if isinstance(v, float) else v) for k, v in r['champion'].items()}}

data = rank_multi.load_data()
r10 = json.load(open(LANE + "round10_uniform5bps_dsr_20261214.json"))['classes']
out = {'generated': 'round19', 'prereg': 'docs/PREREG_round19_10bps_ladder_20261215.md',
       'pass_rule': 'DSR>=0.95 AND N>=12 AND T>=100 at 10 bps', 'classes': {}}
for cls, syms in data.items():
    v5 = sweep(syms, 5.0); v10 = sweep(syms, 10.0)
    val_ok = cls in r10 and abs(v5['dsr'] - float(r10[cls]['dsr'])) <= 1e-4
    verdict = 'INVALID' if not val_ok else ('PROVEN' if (v10['dsr'] >= 0.95 and v10['N'] >= 12 and v10['T'] >= 100) else 'NOT_PROVEN')
    out['classes'][cls] = {'validation_5bps': {'stored': r10[cls]['dsr'] if cls in r10 else None,
                                              'fresh': round(v5['dsr'], 6), 'pass': bool(val_ok)},
                           'at_10bps': rnd(v10), 'verdict': verdict}
    print(cls, out['classes'][cls]['validation_5bps'], '10bps DSR', round(v10['dsr'], 4), 'N', v10['N'], verdict, flush=True)

json.dump(out, open("docs/round19_10bps_ladder_20261215.json", "w"), indent=1)
print("ALL_VALID", all(v['validation_5bps']['pass'] for v in out['classes'].values()))
