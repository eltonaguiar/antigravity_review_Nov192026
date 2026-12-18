"""Round 29: family DSR on the Yahoo 10y US equity/ETF panels (hub_scan cache).
Pre-registered in docs/PREREG_round29_yahoo10y_family_dsr_20261217.md. Measurement only.
Harness: rank_multi.GRID sweep, IS-select per (symbol,family) on 70%, OOS once, 5 bps/side,
Bailey/Lopez de Prado DSR. Validation first: reproduce stored round-9 ETF sr0 2.2868 / DSR 0.0102.
"""
import json, math, sys, csv, os
import numpy as np
from scipy.stats import norm

HARNESS = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/lane_harness"
HUB = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/antigravity_review_repo/data/cache/hub_scan/"
REPO = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/antigravity_review_repo/docs/"
sys.path.insert(0, HARNESS)
import rank_multi, discover

EULER = 0.5772156649015329
IS_FRAC = 0.70
MIN_ACTIVE = 25
COST = 5.0
BARS = 2520

def dsr(obs, n, skew, kurt, trials):
    t = [x for x in trials if np.isfinite(x)]
    var = float(np.var(t, ddof=1)); N = len(t)
    sr0 = math.sqrt(var) * ((1-EULER)*norm.ppf(1-1/N) + EULER*norm.ppf(1-1/(N*math.e)))
    den = math.sqrt(max(1e-12, 1 - skew*obs + (kurt-1)/4*obs**2))
    return float(norm.cdf((obs-sr0)*math.sqrt(n-1)/den)), sr0, N, math.sqrt(var)

def mom_skew_kurt(rets):
    x = np.asarray(rets, float); m = x.mean(); s = x.std(ddof=1)
    return float(((x-m)**3).mean()/s**3), float(((x-m)**4).mean()/s**4)

def load_panel():
    data = {}
    for f in sorted(os.listdir(HUB)):
        if not f.endswith('_1d.csv'): continue
        s = f[:-7]; rows = []
        with open(HUB + f, newline='') as fh:
            for r in csv.DictReader(fh):
                c = r.get('close')
                if c in (None, '', 'null'): continue
                rows.append((r['date'], float(r['open']), float(r['high']), float(r['low']), float(c)))
        data[s] = rows[-BARS:]
    return data

def align(panel, syms):
    ref = [r[0] for r in panel[syms[0]]]
    maps = {s: {r[0]: r for r in panel[s]} for s in syms}
    out = {}
    for s in syms:
        out[s] = [maps[s][d] for d in ref if d in maps[s]]
    return out

def sweep(syms_data, cost=COST):
    instances = []
    for sym, rows in syms_data.items():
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
    return {'N': N, 'trial_mean': float(np.mean(trials)), 'trial_std': sd,
            'trial_max': float(np.max(trials)), 'trial_min': float(np.min(trials)),
            'champion': ch, 'obs': obs, 'T': T, 'skew': sk, 'kurt': ku,
            'sr0': sr0, 'dsr': d}

# ---- Validation: DSR math on the stored round-9 ETF family ----
r9 = json.load(open(REPO + 'round9_etf_dsr_20261214.json'))
v_trials = [t['oos_sharpe'] for t in r9['trials']]
v_ch = r9['champion']
v_dsr, v_sr0, v_N, v_sd = dsr(v_ch['oos_sharpe'], v_ch['T'], v_ch['skew'], v_ch['kurt'], v_trials)
val_ok = abs(v_sr0 - r9['sr0']) <= 1e-3 and abs(v_dsr - r9['dsr']) <= 1e-3 and v_N == r9['N']
print(f"VALIDATION round9 ETF: sr0 {v_sr0:.4f} vs {r9['sr0']} | DSR {v_dsr:.4f} vs {r9['dsr']} | N {v_N} vs {r9['N']} -> {'PASS' if val_ok else 'FAIL'}")

panel = load_panel()
CLASSES = {
    'equities': ['AAPL', 'MSFT', 'NVDA'],
    'etf': ['SPY', 'QQQ', 'IWM', 'GLD', 'IEF', 'BIL', 'XLB', 'XLE', 'XLF', 'XLI', 'XLK', 'XLP', 'XLU', 'XLV', 'XLY'],
}
res = {}
if val_ok:
    for cls, syms in CLASSES.items():
        aligned = align(panel, syms)
        bars = len(aligned[syms[0]])
        y = sweep(aligned)
        ch = y['champion']
        res[cls] = {
            'symbols': syms, 'bars_per_symbol': bars,
            'n_trials': y['N'], 'trial_sr_mean': round(y['trial_mean'], 4),
            'trial_sr_std': round(y['trial_std'], 4), 'trial_sr_max': round(y['trial_max'], 4),
            'trial_sr_min': round(y['trial_min'], 4),
            'champion': {'symbol': ch['symbol'], 'family': ch['family'], 'params': ch['params'],
                         'oos_ann_sharpe': round(y['obs'], 4), 'is_sharpe': round(ch['is_sharpe'], 4),
                         'active_bars': ch['oos']['active_bars'], 'total_ret': ch['oos']['total_ret'],
                         'max_dd': ch['oos']['max_dd'], 'pf': ch['oos']['pf']},
            'T': y['T'], 'skew': round(y['skew'], 4), 'kurt': round(y['kurt'], 4),
            'sr0_expected_max_under_null': round(y['sr0'], 4), 'dsr': round(y['dsr'], 4),
            'psr_vs_zero': round(float(norm.cdf(y['obs']*math.sqrt(y['T']-1)/math.sqrt(max(1e-12, 1 - y['skew']*y['obs'] + (y['kurt']-1)/4*y['obs']**2)))), 4),
            'verdict': 'PROVEN' if (y['dsr'] >= 0.95 and y['N'] >= 12 and y['T'] >= 100) else 'NOT_PROVEN',
        }
        print(cls, json.dumps(res[cls]))

out = {
    'generated': '2026-12-17 23:26 EST',
    'prereg': 'docs/PREREG_round29_yahoo10y_family_dsr_20261217.md',
    'panel': 'Yahoo daily OHLCV, hub_scan cache, last 2520 trading bars per symbol (2016-11-28..2026-12-07), dates intersected per class',
    'definition': 'rank_multi.GRID sweep (6 families), IS-select per (symbol,family), 70/30 split, MIN_ACTIVE=25, uniform 5.0 bps/side both sides, DSR Bailey/LdP sqrt(365)',
    'validation_round9_etf': {'stored_sr0': r9['sr0'], 'recomputed_sr0': round(v_sr0, 4),
                              'stored_dsr': r9['dsr'], 'recomputed_dsr': round(v_dsr, 4),
                              'stored_N': r9['N'], 'recomputed_N': v_N, 'ok': bool(val_ok)},
    'classes': res if val_ok else {'verdict': 'NOT_TESTED', 'reason': 'validation failed'},
}
json.dump(out, open(REPO + 'round29_yahoo10y_family_dsr_20261217.json', 'w'), indent=1)
print('written', REPO + 'round29_yahoo10y_family_dsr_20261217.json')
