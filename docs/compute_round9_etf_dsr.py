"""Round 9: ETF per-asset-class Deflated Sharpe over a deterministic ETF discovery-sweep family.
Pre-registered in PREREG_etf_perclass_dsr_20261214.md (repo commit 6c942f2). Measurement only.
Family: 24 ETFs x 4 close-only signal families from discover.GRID, IS-select params, measure OOS once
at 6 bps/side. DSR code path identical to round 8, validated by reproducing round-8 equities 0.7593.
"""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
sys.path.insert(0, LANE)
import rank_multi, discover

EULER = 0.5772156649015329
CLOSE_ONLY = ['ema_cross', 'rsi_mr', 'bollinger', 'momentum']
COST = 6.0          # bps/side, lane ETF protocol
IS_FRAC = 0.70
MIN_ACTIVE = 25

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
    x = np.asarray(rets, dtype=float)
    m = x.mean(); s = x.std(ddof=1)
    return float(((x-m)**3).mean()/s**3), float(((x-m)**4).mean()/s**4)

# ---------- 1. validation of the DSR code path against round 8 equities ----------
def round8_equities_validate():
    r8 = json.load(open(LANE + "round8_perclass_dsr_20261214.json"))
    stored = r8['classes']['equities']
    data = rank_multi.load_data()
    syms = data['equities']; cost = rank_multi.CLASSES['equities']['cost_bps_side']
    inst = []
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
                    best = (st['ann_sharpe'], params, pos)
            if best is None: continue
            _, params, pos = best
            oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
            inst.append(oos)
    trials = [discover.stats(o)['ann_sharpe'] for o in inst]
    ch = max(range(len(inst)), key=lambda i: trials[i])
    cobs = trials[ch]; sk, ku = mom_skew_kurt(inst[ch])
    d, sr0, N, sd = dsr(cobs, len(inst[ch]), sk, ku, trials)
    return {'stored_dsr': stored['dsr'], 'recomputed_dsr': round(d, 4),
            'recomputed_obs': cobs, 'stored_obs': stored['champion']['oos_ann_sharpe'],
            'N': N, 'stored_N': stored['n_trials'], 'sr0': round(sr0, 4),
            'stored_sr0': stored['sr0_expected_max_under_null'],
            'recomputed_skew': round(sk, 3), 'stored_skew': stored['skew'],
            'recomputed_kurt': round(ku, 3), 'stored_kurt': stored['kurt'],
            'ok': abs(d - stored['dsr']) <= 1e-4 and N == stored['n_trials'] and abs(sk - stored['skew']) < 0.002 and abs(ku - stored['kurt']) < 0.01}

val = round8_equities_validate()

# ---------- 2. ETF sweep ----------
data = json.load(open(LANE + "etf_daily_20261214.json"))
syms = sorted(data.keys())
dates = [r[0] for r in data['SPY']]
n = len(dates)
instances = []
dropped = []
for sym in syms:
    m = dict(data[sym])
    rows = [(t, m[t]) for t in dates if t in m]
    c = [r[1] for r in rows]
    cut = int(len(c) * IS_FRAC)
    for fam in CLOSE_ONLY:
        best = None
        for params in rank_multi.GRID[fam]:
            pos = rank_multi.make_pos(fam, params, c, c, c)
            st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=COST))
            if st['active_bars'] < MIN_ACTIVE: continue
            if best is None or st['ann_sharpe'] > best[0]:
                best = (st['ann_sharpe'], params, pos, st)
        if best is None:
            dropped.append({'symbol': sym, 'family': fam, 'reason': 'no config with IS active_bars>=25'})
            continue
        _, params, pos, st_is = best
        oos = discover.backtest(c[cut:], pos[cut:], cost_bps=COST)
        st_oos = discover.stats(oos)
        instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                          'is': st_is, 'oos': st_oos, 'oos_rets': oos,
                          'is_sharpe': st_is['ann_sharpe'], 'oos_sharpe': st_oos['ann_sharpe']})

instances.sort(key=lambda x: x['oos_sharpe'], reverse=True)
trials = [i['oos_sharpe'] for i in instances]
N = len(trials)
ch = instances[0]
sk, ku = mom_skew_kurt(ch['oos_rets'])
obs = ch['oos_sharpe']; T = len(ch['oos_rets'])
d, sr0, N2, sd = dsr(obs, T, sk, ku, trials)
verdict = 'PROVEN' if (d >= 0.95 and N >= 12 and T >= 100) else ('NOT_TESTED' if N < 12 else 'NOT_PROVEN')

# secondary diagnostics
prior = []
for fn in ['hyp_etf_xs_momentum_20261214.json', 'hyp_etf_tsmom_longflat_20261214.json', 'hyp_etf_dual_momentum_20261214.json']:
    h = json.load(open(LANE + fn))
    prior.append(h['primary']['OOS']['sharpe'])
    for k, v in h.get('sensitivity_disclosed_not_selected', {}).items():
        prior.append(v['OOS']['sharpe'])
trials_plus = trials + prior
d_plus, sr0_plus, N_plus, sd_plus = dsr(obs, T, sk, ku, trials_plus)

top5 = instances[:5]
L = min(len(i['oos_rets']) for i in top5)
port = [sum(i['oos_rets'][-L + t] for i in top5) / len(top5) for t in range(L)]

out = {
    'generated': '2026-12-14T09:50:00',
    'prereg': 'docs/PREREG_etf_perclass_dsr_20261214.md',
    'family_source': 'etf_daily_20261214.json; 24 ETFs x 4 close-only discover.GRID families; IS-select on 70%, OOS once; 6 bps/side',
    'data': {'symbols': len(syms), 'bars': n, 'split_bar': int(n * IS_FRAC), 'first_ts': dates[0], 'last_ts': dates[-1]},
    'validation_round8_equities': val,
    'N': N, 'N_slots': len(syms) * len(CLOSE_ONLY), 'n_dropped': len(dropped), 'dropped': dropped,
    'trial_SR': {'mean': round(float(np.mean(trials)), 4), 'std': round(sd, 4),
                 'min': float(np.min(trials)), 'max': float(np.max(trials))},
    'champion': {'symbol': ch['symbol'], 'family': ch['family'], 'params': ch['params'],
                 'oos_sharpe': obs, 'is_sharpe': ch['is_sharpe'], 'T': T,
                 'skew': round(sk, 3), 'kurt': round(ku, 3),
                 'oos_stats': ch['oos']},
    'sr0': round(sr0, 4), 'dsr': round(d, 4),
    'psr_vs_zero': round(psr(obs, T, sk, ku), 4),
    'verdict': verdict,
    'pass_rule': {'dsr_ge_0.95': d >= 0.95, 'N_ge_12': N >= 12, 'T_ge_100': T >= 100},
    'secondary_no_verdict_authority': {
        'with_prior_etf_hypothesis_trials': {'prior_trials': prior, 'N': N_plus,
            'trial_std': round(sd_plus, 4), 'sr0': round(sr0_plus, 4), 'dsr': round(d_plus, 4)},
        'portfolio_top5': discover.stats(port),
    },
    'trials': [{k: v for k, v in i.items() if k != 'oos_rets'} for i in instances],
}
json.dump(out, open(LANE + 'round9_etf_dsr_20261214.json', 'w'), indent=1)
print(json.dumps({k: out[k] for k in ['validation_round8_equities', 'N', 'N_slots', 'n_dropped',
                                      'trial_SR', 'champion', 'sr0', 'dsr', 'psr_vs_zero',
                                      'verdict', 'pass_rule', 'secondary_no_verdict_authority']}, indent=1, default=str))
print('\nTOP 10:')
for i in instances[:10]:
    print(f"{i['symbol']:5s} {i['family']:12s} IS {i['is_sharpe']:6.2f} OOS {i['oos_sharpe']:6.2f} act {i['oos']['active_bars']:4d} {i['params']}")
