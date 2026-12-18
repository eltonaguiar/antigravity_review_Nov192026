"""Round 28: independent recompute of the ETF trial-family moments at 5 bps/side.
Pre-registered in docs/PREREG_round28_etf_family_moments_20261217.md.
Adjudicates round-10 artifact (std 0.9025, sr0 2.2708) vs round-27 table (std 0.8783, sr0 2.2655)."""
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

def sr0_of(trials):
    t = [x for x in trials if np.isfinite(x)]
    var = float(np.var(t, ddof=1)); N = len(t)
    return math.sqrt(var) * ((1-EULER)*norm.ppf(1-1/N) + EULER*norm.ppf(1-1/(N*math.e))), math.sqrt(var), N

def sweep_etf(data, cost_bps):
    syms = sorted(data.keys())
    ref_dates = [r[0] for r in data[syms[0]]]
    instances = []
    for sym in syms:
        m = {r[0]: r[1] for r in data[sym]}
        rows = [(t, m[t]) for t in ref_dates if t in m]
        c = [r[1] for r in rows]
        if len(c) < 100: continue
        cut = int(len(c) * IS_FRAC)
        for fam in CLOSE_ONLY:
            best = None
            for params in rank_multi.GRID[fam]:
                pos = rank_multi.make_pos(fam, params, c, c, c)
                st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost_bps))
                if st['active_bars'] < MIN_ACTIVE: continue
                if best is None or st['ann_sharpe'] > best[0]:
                    best = (st['ann_sharpe'], params, pos, st)
            if best is None: continue
            _, params, pos, st_is = best
            oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost_bps)
            st_oos = discover.stats(oos)
            instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                              'is_sharpe': st_is['ann_sharpe'], 'oos': st_oos})
    instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
    trials = [i['oos']['ann_sharpe'] for i in instances]
    sr0, sd, N = sr0_of(trials)
    return {'N': N, 'trial_std': sd, 'trial_mean': float(np.mean(trials)), 'sr0': sr0,
            'trial_max': max(trials), 'trial_min': min(trials),
            'champion': instances[0] if instances else None, 'trials': trials}

etf = json.load(open(LANE + "etf_daily_20261214.json"))
syms = sorted(etf.keys())
print(f"ETF panel: {len(etf)} symbols, {len(etf[syms[0]])} bars each")

r5 = sweep_etf(etf, 5.0)
ch = r5['champion']
T = ch['oos']['active_bars'] if False else ch['oos']['active_bars']
# recompute DSR exactly as round 27 code path
obs = ch['oos']['ann_sharpe']
oos_rets = None
print(f"Recomputed 5bps: N={r5['N']} trial_mean={r5['trial_mean']:.4f} trial_std={r5['trial_std']:.4f} sr0={r5['sr0']:.4f} max={r5['trial_max']:.4f} min={r5['trial_min']:.4f}")
print(f"Champion: {ch['symbol']} {ch['family']} {ch['params']} OOS SR={obs:.4f} active_bars={ch['oos']['active_bars']}")

# DSR needs T, skew, kurt of champion OOS returns -> redo champion backtest returns
syms_ref = [r[0] for r in etf[sorted(etf)[0]]]
m = {r[0]: r[1] for r in etf[ch['symbol']]}
rows = [(t, m[t]) for t in syms_ref if t in m]
c = [r[1] for r in rows]
cut = int(len(c)*IS_FRAC)
pos = rank_multi.make_pos(ch['family'], eval(ch['params']), c, c, c)
oos = discover.backtest(c[cut:], pos[cut:], cost_bps=5.0)
x = np.asarray(oos, float); mm = x.mean(); s = x.std(ddof=1)
skew = float(((x-mm)**3).mean()/s**3); kurt = float(((x-mm)**4).mean()/s**4)
Tlen = len(oos)
den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
dsr = float(norm.cdf((obs - r5['sr0'])*math.sqrt(Tlen-1)/den))
print(f"T={Tlen} skew={skew:.4f} kurt={kurt:.4f} DSR={dsr:.4f}")

# Adjudication
rec10 = {'std': 0.9025, 'sr0': 2.2708, 'dsr': 0.0129}
rec27 = {'std': 0.8783, 'sr0': 2.2655, 'dsr': 0.0129}
tol = 1e-3
match10 = abs(r5['trial_std']-rec10['std'])<tol and abs(r5['sr0']-rec10['sr0'])<tol
match27 = abs(r5['trial_std']-rec27['std'])<tol and abs(r5['sr0']-rec27['sr0'])<tol
dsr_ok = abs(dsr-rec10['dsr'])<tol
print(f"match round10 record: {match10}; match round27/26 table: {match27}; DSR reproduces 0.0129: {dsr_ok}")

if match10 and not match27:
    verdict_rec = "ROUND10_ARTIFACT_CORRECT__ROUND27_TABLE_DEFECT"
elif match27 and not match10:
    verdict_rec = "ROUND27_TABLE_CORRECT__ROUND10_ARTIFACT_DEFECT"
elif match10 and match27:
    verdict_rec = "BOTH_MATCH (indeterminate)"
else:
    verdict_rec = "NEITHER_MATCHES (new independent values; both records flagged)"

out = {
  'generated': '2026-12-17 20:18 EST',
  'prereg': 'docs/PREREG_round28_etf_family_moments_20261217.md',
  'recomputed_5bps': {'N': r5['N'], 'trial_mean': round(r5['trial_mean'],4), 'trial_std': round(r5['trial_std'],4),
                      'sr0': round(r5['sr0'],4), 'trial_max': round(r5['trial_max'],4), 'trial_min': round(r5['trial_min'],4),
                      'champion': {'symbol': ch['symbol'], 'family': ch['family'], 'params': ch['params'],
                                   'oos_sr': round(obs,4), 'active_bars': ch['oos']['active_bars']},
                      'T': Tlen, 'skew': round(skew,4), 'kurt': round(kurt,4), 'dsr': round(dsr,4)},
  'records': {'round10_artifact': rec10, 'round27_table': rec27, 'round26_accumulated_N115': {'std':0.8783,'sr0':2.2655,'dsr':0.0134}},
  'match_round10': bool(match10), 'match_round27': bool(match27), 'dsr_reproduces': bool(dsr_ok),
  'record_verdict': verdict_rec,
  'dsr_verdict': 'NOT_PROVEN' if not (dsr>=0.95 and r5['N']>=12 and Tlen>=100) else 'PROVEN'
}
json.dump(out, open(LANE+'round28_etf_family_moments_20261217.json','w'), indent=1)
print("RECORD VERDICT:", verdict_rec)
print("DSR VERDICT:", out['dsr_verdict'])
