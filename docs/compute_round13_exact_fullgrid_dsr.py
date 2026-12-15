"""Round 13: exact full-grid OOS trial family DSR for all 8 per-class champions.
Pre-registered in docs/PREREG_exact_fullgrid_family_20261214.md (repo commit 8505eae).
Measurement only: evaluates OOS Sharpe of EVERY grid config (not only IS-selected winners),
takes the full-grid dispersion (ddof=1) over measurable configs, and re-deflates the round-10
champion with N = total grid config count. Same 5 bps/side convention as round 10."""
import json, math, sys
import numpy as np
from scipy.stats import norm

LANE = "C:/Users/zerou/diag/strategy_lane/"
REPO = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/antigravity_review_repo/"
sys.path.insert(0, LANE)
import rank_multi, discover

EULER = 0.5772156649015329
IS_FRAC = 0.70
MIN_ACTIVE = 25
CLOSE_ONLY = ['ema_cross', 'rsi_mr', 'bollinger', 'momentum']
UNIFORM_COST = 5.0
CLASS_ORDER = ['equities', 'forex', 'commodities', 'futures', 'bonds', 'mutual_funds', 'crypto', 'etf']

def sr0_from_std(std, N):
    return std * ((1 - EULER) * norm.ppf(1 - 1 / N) + EULER * norm.ppf(1 - 1 / (N * math.e)))

def dsr_from(obs, T, skew, kurt, std, N):
    sr0 = sr0_from_std(std, N)
    den = math.sqrt(max(1e-12, 1 - skew * obs + (kurt - 1) / 4 * obs ** 2))
    return float(norm.cdf((obs - sr0) * math.sqrt(T - 1) / den)), float(sr0)

def mom_skew_kurt(rets):
    x = np.asarray(rets, float); m = x.mean(); s = x.std(ddof=1)
    return float(((x - m) ** 3).mean() / s ** 3), float(((x - m) ** 4).mean() / s ** 4)

def fullgrid_7classes(data, cost):
    out = {}
    for cls, syms in data.items():
        instances = []
        full = []
        for sym, rows in syms.items():
            c = [r[4] for r in rows]; h = [r[2] for r in rows]; l = [r[3] for r in rows]
            cut = int(len(c) * IS_FRAC)
            for fam, grid in rank_multi.GRID.items():
                best = None
                for params in grid:
                    pos = rank_multi.make_pos(fam, params, c, h, l)
                    st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost))
                    elig = st['active_bars'] >= MIN_ACTIVE
                    if elig and (best is None or st['ann_sharpe'] > best[0]):
                        best = (st['ann_sharpe'], params, pos, st)
                    oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
                    st_oos = discover.stats(oos)
                    full.append({'symbol': sym, 'family': fam, 'params': str(params),
                                 'is_eligible': bool(elig), 'is_sharpe': st_is_sharpe(st),
                                 'oos_sharpe': st_oos['ann_sharpe'], 'oos_active': st_oos['active_bars']})
                if best is None:
                    continue
                _, params, pos, st_is = best
                oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
                st_oos = discover.stats(oos)
                instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                                  'is_sharpe': st_is['ann_sharpe'], 'oos': st_oos, 'oos_rets': oos})
        instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
        out[cls] = {'instances': instances, 'full': full, 'cost_bps': cost}
    return out

def st_is_sharpe(st):
    return st['ann_sharpe']

def fullgrid_etf(data, cost):
    syms = sorted(data.keys())
    dates = [r[0] for r in data['SPY']]
    instances = []
    full = []
    for sym in syms:
        m = dict(data[sym]); rows = [(t, m[t]) for t in dates if t in m]
        c = [r[1] for r in rows]; cut = int(len(c) * IS_FRAC)
        for fam in CLOSE_ONLY:
            best = None
            for params in rank_multi.GRID[fam]:
                pos = rank_multi.make_pos(fam, params, c, c, c)
                st = discover.stats(discover.backtest(c[:cut], pos[:cut], cost_bps=cost))
                elig = st['active_bars'] >= MIN_ACTIVE
                if elig and (best is None or st['ann_sharpe'] > best[0]):
                    best = (st['ann_sharpe'], params, pos, st)
                oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
                st_oos = discover.stats(oos)
                full.append({'symbol': sym, 'family': fam, 'params': str(params),
                             'is_eligible': bool(elig), 'is_sharpe': st['ann_sharpe'],
                             'oos_sharpe': st_oos['ann_sharpe'], 'oos_active': st_oos['active_bars']})
            if best is None:
                continue
            _, params, pos, st_is = best
            oos = discover.backtest(c[cut:], pos[cut:], cost_bps=cost)
            st_oos = discover.stats(oos)
            instances.append({'symbol': sym, 'family': fam, 'params': str(params),
                              'is_sharpe': st_is['ann_sharpe'], 'oos': st_oos, 'oos_rets': oos})
    instances.sort(key=lambda x: x['oos']['ann_sharpe'], reverse=True)
    return {'instances': instances, 'full': full, 'cost_bps': cost}

def instance_dsr(r):
    ch = r['instances'][0]
    trials = [i['oos']['ann_sharpe'] for i in r['instances']]
    sk, ku = mom_skew_kurt(ch['oos_rets']); obs = ch['oos']['ann_sharpe']; T = len(ch['oos_rets'])
    std = float(np.var(trials, ddof=1) ** 0.5)
    d, sr0 = dsr_from(obs, T, sk, ku, std, len(trials))
    return {'champion': ch, 'obs': obs, 'T': T, 'skew': sk, 'kurt': ku,
            'trial_std': std, 'N': len(trials), 'dsr': d, 'sr0': sr0}

print("sweeping full grid at uniform 5 bps/side ...", flush=True)
data7 = rank_multi.load_data()
etf = json.load(open(LANE + "etf_daily_20261214.json"))
r10 = json.load(open(LANE + "round10_uniform5bps_dsr_20261214.json"))

sw = fullgrid_7classes(data7, UNIFORM_COST)
sw['etf'] = fullgrid_etf(etf, UNIFORM_COST)

# ---- Validation 1: reproduce round-10 IS-selected sweep quantities ----
validation = {'round10_reproduction': {}, 'counts': {}}
val_ok = True
for cls in CLASS_ORDER:
    s10 = r10['classes'][cls]
    r = sw[cls]
    d = instance_dsr(r)
    ok = (d['N'] == int(s10['n_trials'])
          and abs(d['trial_std'] - float(s10['trial_sr_std'])) <= 1e-3
          and abs(d['obs'] - float(s10['champion']['oos_ann_sharpe'])) <= 1e-3
          and abs(d['dsr'] - float(s10['dsr'])) <= 1e-3
          and abs(d['sr0'] - float(s10['sr0_expected_max_under_null'])) <= 1e-3
          and d['champion']['symbol'] == s10['champion']['symbol']
          and d['champion']['family'] == s10['champion']['family']
          and d['champion']['params'] == s10['champion']['params'])
    val_ok = val_ok and ok
    validation['round10_reproduction'][cls] = {
        'stored_N': int(s10['n_trials']), 'recomputed_N': d['N'],
        'stored_trial_std': s10['trial_sr_std'], 'recomputed_trial_std': round(d['trial_std'], 4),
        'stored_obs': s10['champion']['oos_ann_sharpe'], 'recomputed_obs': round(d['obs'], 4),
        'stored_dsr': s10['dsr'], 'recomputed_dsr': round(d['dsr'], 4),
        'champion_match': bool(d['champion']['symbol'] == s10['champion']['symbol'] and
                               d['champion']['family'] == s10['champion']['family'] and
                               d['champion']['params'] == s10['champion']['params']),
        'ok': bool(ok)}
    print(f"validate {cls:13s} N {d['N']} std {d['trial_std']:.4f} obs {d['obs']:.3f} "
          f"DSR {d['dsr']:.4f} ok={ok}", flush=True)

# ---- Full-grid exact family ----
classes_out = {}
any_proven = False
abort = False
for cls in CLASS_ORDER:
    s10 = r10['classes'][cls]
    r = sw[cls]
    full = r['full']
    N_exact = len(full)
    n_syms = len(data7[cls]) if cls != 'etf' else len(etf)
    exp_cfg = (sum(len(g) for g in rank_multi.GRID.values()) if cls != 'etf'
               else sum(len(rank_multi.GRID[f]) for f in CLOSE_ONLY))
    counts_ok = (N_exact == exp_cfg * n_syms)
    validation['counts'][cls] = {'N_exact': N_exact, 'expected': exp_cfg * n_syms,
                                 'configs_per_symbol': exp_cfg, 'n_symbols': n_syms,
                                 'ok': bool(counts_ok)}
    meas = [x for x in full if x['oos_active'] >= MIN_ACTIVE and np.isfinite(x['oos_sharpe'])]
    nonmeas = len(full) - len(meas)
    obs = float(s10['champion']['oos_ann_sharpe']); T = int(s10['T'])
    skew = float(s10['skew']); kurt = float(s10['kurt'])
    n_meas = len(meas)
    if n_meas < 12 or T < 100 or nonmeas > 0.5 * N_exact:
        abort = True
    std_exact = float(np.std([x['oos_sharpe'] for x in meas], ddof=1)) if n_meas > 1 else float('nan')
    d_exact, sr0_exact = dsr_from(obs, T, skew, kurt, std_exact, N_exact)
    d_stored_N, _ = dsr_from(obs, T, skew, kurt, std_exact, int(s10['n_trials']))
    proven = (d_exact >= 0.95 and N_exact >= 12 and T >= 100)
    any_proven = any_proven or proven
    sh = [x['oos_sharpe'] for x in meas]
    rank_of_champ = sum(1 for v in sh if v > obs) + 1
    classes_out[cls] = {
        'N_exact': N_exact, 'N_measurable': n_meas, 'N_nonmeasurable': nonmeas,
        'N_is_eligible_configs': sum(1 for x in full if x['is_eligible']),
        'std_exact': round(std_exact, 4),
        'std_round10': float(s10['trial_sr_std']),
        'trial_mean_exact': round(float(np.mean(sh)), 4),
        'trial_min_exact': round(float(np.min(sh)), 4),
        'trial_max_exact': round(float(np.max(sh)), 4),
        'observed_sr': obs, 'T': T, 'skew': round(skew, 3), 'kurt': round(kurt, 3),
        'sr0_exact': round(sr0_exact, 4), 'sr0_round10': float(s10['sr0_expected_max_under_null']),
        'dsr_exact': round(d_exact, 4), 'dsr_round10': float(s10['dsr']),
        'delta_dsr_vs_round10': round(d_exact - float(s10['dsr']), 4),
        'dsr_exact_at_round10_N_diagnostic': round(d_stored_N, 4),
        'champion_rank_in_fullgrid_measurable': int(rank_of_champ),
        'counts_ok': bool(counts_ok), 'verdict': 'PROVEN' if proven else 'NOT_PROVEN',
    }
    print(f"{cls:13s} N_exact={N_exact:4d} meas={n_meas:4d} nonmeas={nonmeas:3d} "
          f"std {s10['trial_sr_std']:.4f}->{std_exact:.4f} sr0 {s10['sr0_expected_max_under_null']:.3f}->{sr0_exact:.3f} "
          f"DSR {s10['dsr']:.4f}->{d_exact:.4f} rank {rank_of_champ} {'PROVEN' if proven else 'NOT_PROVEN'}",
          flush=True)

# validation 2: round-12 code path (stored inputs, stored std, N10) reproduces stored round-10 DSR
repro12 = True
for cls in CLASS_ORDER:
    s10 = r10['classes'][cls]
    d, sr0 = dsr_from(float(s10['champion']['oos_ann_sharpe']), int(s10['T']), float(s10['skew']),
                      float(s10['kurt']), float(s10['trial_sr_std']), int(s10['n_trials']))
    ok = abs(d - float(s10['dsr'])) <= 1e-3 and abs(sr0 - float(s10['sr0_expected_max_under_null'])) <= 1e-3
    repro12 = repro12 and ok
validation['round12_code_path_reproduction_all_ok'] = bool(repro12)
validation['all_ok'] = bool(val_ok and repro12 and all(v['ok'] for v in validation['counts'].values()))

overall = ('NOT_TESTED' if (abort or not validation['all_ok']) else
           ('FULLGRID_EXACT_NO_CLASS_PROVEN' if not any_proven else 'FULLGRID_EXACT_SEE_PER_CLASS'))

out = {
    'generated': '2026-12-14T22:10:00-05:00',
    'prereg': 'docs/PREREG_exact_fullgrid_family_20261214.md',
    'source_artifact': 'round10_uniform5bps_dsr_20261214.json',
    'cost_convention': 'uniform 5.0 bps/side both IS selection and OOS (round-10 convention)',
    'definition': 'full grid OOS family: every (symbol,family,params) config evaluated OOS; '
                  'measurable = OOS active_bars >= 25 and finite; N_exact = total configs; '
                  'std_exact = sample std (ddof=1) of measurable OOS ann_sharpe; champion inputs from round 10 unchanged',
    'validation': validation,
    'classes': classes_out,
    'abort': bool(abort),
    'verdict': overall,
}
json.dump(out, open(LANE + "round13_exact_fullgrid_dsr_20261214.json", 'w'), indent=1)
json.dump(out, open(REPO + "docs/round13_exact_fullgrid_dsr_20261214.json", 'w'), indent=1)
print("validation_all_ok =", validation['all_ok'], "abort =", abort, "VERDICT:", overall)
