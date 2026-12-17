"""Round 24: cross-dataset family DSR for crypto on the restored Yahoo 5y panels.
Pre-registered in docs/PREREG_round24_yahoo_family_dsr_20261217.md. Measurement only.
Same machinery as rounds 8/10/13: rank_multi.GRID discovery sweep, IS-select per (symbol,family),
OOS measure, uniform 5.0 bps/side in IS and OOS, Bailey/Lopez de Prado DSR.
Validation first: reproduce round-10 crypto numbers (DSR 0.0057, N=48, obs 1.595, sr0 2.3513,
champion XRPUSDT trend_pullback 10/50/50) on the Binance multi_ohlcv.json crypto panel.
Then measure the family DSR on the Yahoo 5y crypto panels.
"""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
YF2 = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/yf2/"
sys.path.insert(0, LANE)
import rank_multi, discover

EULER = 0.5772156649015329
IS_FRAC = 0.70
MIN_ACTIVE = 25
UNIFORM_COST = 5.0
CLOSE_ONLY = ['ema_cross', 'rsi_mr', 'bollinger', 'momentum']
SYMS = ["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","NEARUSDT","BNBUSDT","ADAUSDT","DOGEUSDT"]
SYMS_YF = ["BTC","ETH","SOL","XRP","NEAR","BNB","ADA","DOGE"]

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

def sweep_crypto(syms_data, cost=UNIFORM_COST, families=None):
    """syms_data: dict sym->rows [[ts,o,h,l,c]]. families=None -> all 6; else close-only list."""
    instances = []
    if families is None:
        fam_grid = rank_multi.GRID
    else:
        fam_grid = {f: rank_multi.GRID[f] for f in families}
    for sym, rows in syms_data.items():
        c = [r[4] for r in rows]; h = [r[2] for r in rows]; l = [r[3] for r in rows]
        cut = int(len(c) * IS_FRAC)
        for fam, grid in fam_grid.items():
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
    return {'instances': instances, 'trials': trials, 'champion': ch, 'obs': obs, 'T': T,
            'skew': sk, 'kurt': ku, 'sr0': sr0, 'dsr': d, 'N': N, 'trial_std': sd,
            'trial_mean': float(np.mean(trials)), 'trial_max': float(np.max(trials))}

def load_yahoo_panels():
    data = {}
    for s in SYMS_YF:
        j = json.load(open(YF2 + s + "-USD.json"))["chart"]["result"][0]
        ts = j["timestamp"]; q = j["indicators"]["quote"][0]
        rows = []
        for i in range(len(ts)):
            c = q["close"][i]
            if c is None: continue
            rows.append([int(ts[i]), c, c, c, c])
        data[s] = rows
    return data

# ---- Validation: reproduce round-10 crypto on the Binance panel ----
binance = rank_multi.load_data()['crypto']
val = sweep_crypto(binance)
r10 = {'dsr':0.0057,'N':48,'obs':1.595,'sr0':2.3513,'trial_std':1.0401,
       'champ_sym':'XRPUSDT','champ_fam':'trend_pullback','champ_params':"{'fast': 10, 'slow': 50, 'lo': 50}"}
val_ok = (val['N']==r10['N'] and abs(val['obs']-r10['obs'])<=1e-3
          and abs(val['dsr']-r10['dsr'])<=1e-3 and abs(val['sr0']-r10['sr0'])<=1e-3
          and abs(val['trial_std']-r10['trial_std'])<=1e-3
          and val['champion']['symbol']==r10['champ_sym']
          and val['champion']['family']==r10['champ_fam'])

# ---- Measurement: Yahoo 5y crypto panels ----
yahoo = load_yahoo_panels()
n_bars = {s: len(rows) for s, rows in yahoo.items()}
res = {}
if val_ok:
    y = sweep_crypto(yahoo, families=CLOSE_ONLY)
    d, sr0, N, sd = y['dsr'], y['sr0'], y['N'], y['trial_std']
    res = {'n_trials': N, 'trial_sr_mean': round(y['trial_mean'],3),
           'trial_sr_std': round(sd,3), 'trial_sr_max': round(y['trial_max'],3),
           'champion': {'symbol': y['champion']['symbol'], 'family': y['champion']['family'],
                        'params': y['champion']['params'], 'oos_ann_sharpe': round(y['obs'],3),
                        'active_bars': y['champion']['oos']['active_bars'],
                        'total_ret': y['champion']['oos']['total_ret'],
                        'max_dd': y['champion']['oos']['max_dd']},
           'T': y['T'], 'skew': round(y['skew'],3), 'kurt': round(y['kurt'],3),
           'sr0_expected_max_under_null': round(sr0,3), 'dsr': round(d,4),
           'psr_vs_zero': round(psr(y['obs'], y['T'], y['skew'], y['kurt']),4),
           'verdict': 'PROVEN' if (d>=0.95 and N>=12 and y['T']>=100) else 'NOT_PROVEN'}

out = {'generated': '2026-12-17T01:20:00Z', 'prereg': 'docs/PREREG_round24_yahoo_family_dsr_20261217.md',
       'panel': 'Yahoo 5y daily crypto, 1827 bars/symbol 2021-12-16..2026-12-16 (restored round 21)',
       'definition': 'rank_multi.GRID family sweep, IS-select per (symbol,family), 70/30 split, uniform 5bps/side both sides, DSR Bailey/LdP',
       'validation_binance_reproduction': {'round10_dsr': r10['dsr'], 'recomputed_dsr': round(val['dsr'],4),
           'round10_N': r10['N'], 'recomputed_N': val['N'],
           'round10_obs': r10['obs'], 'recomputed_obs': round(val['obs'],4),
           'round10_sr0': r10['sr0'], 'recomputed_sr0': round(val['sr0'],4),
           'round10_trial_std': r10['trial_std'], 'recomputed_trial_std': round(val['trial_std'],4),
           'round10_champion': r10['champ_sym']+' '+r10['champ_fam']+' '+r10['champ_params'],
           'recomputed_champion': val['champion']['symbol']+' '+val['champion']['family']+' '+val['champion']['params'],
           'ok': bool(val_ok)},
       'yahoo_panel_bars': n_bars,
       'crypto': res if val_ok else {'verdict': 'NOT_TESTED', 'reason': 'validation failed'}}
json.dump(out, open(LANE + "round24_yahoo_family_dsr_20261217.json", 'w'), indent=1)
print(json.dumps(out, indent=1))
