"""Shared round-3 low-vol family helpers (HELPER REUSED: sharpe/total/maxdd/bootstrap/dsr patterns from equity_etf\\run.py, unmodified).
Sim convention identical to round 1: decision at close i (rebalance day), trade at close i+1, earn from i+2; cost = sum|dw| risky * cost."""
import math, os, hashlib
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))  # asset-class-strategies
if not os.path.exists(os.path.join(ROOT, "data_fred")): ROOT = os.path.abspath(os.path.join(HERE, ".."))

def load_dtb3():
    p = os.path.join(ROOT, "data_fred", "DTB3.csv")
    s = pd.read_csv(p, index_col=0, parse_dates=True).iloc[:, 0]
    return pd.to_numeric(s, errors="coerce")  # '.' -> NaN

def cash_returns(idx, per_year):
    """daily cash return = rate/100/per_year; ffill past data only; lagged one business day (rate known at t-1 used on t)."""
    r = load_dtb3().reindex(idx.union(load_dtb3().index)).ffill().reindex(idx)
    return (r.shift(1) / 100 / per_year).fillna(0.0)

def month_end_flags(idx, every=1):
    m = np.array(idx.month); f = np.zeros(len(idx), bool); f[:-1] = m[:-1] != m[1:]
    if every == 3: f &= np.isin(m, [3, 6, 9, 12])
    return f

def simulate(W, R, cashr, flags, cost):
    """W: DataFrame target weights (cols = assets + 'CASH'), R: asset returns DF (no CASH col). Returns net daily series, turnover series."""
    cols = list(R.columns); Rm = np.column_stack([R.fillna(0).values, cashr.values]); Wv = W[cols + ["CASH"]].fillna(0).values
    n = len(R); w = np.zeros(len(cols) + 1); w[-1] = 1.0; pend = None; out = np.zeros(n); turn = np.zeros(n)
    for j in range(n):
        pr = Rm[j]; g = w @ pr; out[j] = g
        w = w * (1 + pr) / (1 + g)
        if pend is not None:
            t = np.abs(pend[:-1] - w[:-1]).sum(); turn[j] = t; out[j] -= t * cost; w = pend.copy(); pend = None
        if flags[j]: pend = Wv[j].copy()
    return pd.Series(out, R.index), pd.Series(turn, R.index)

def mk_sharpe(per_year):
    def sharpe(r):
        r = np.asarray(r); sd = r.std(ddof=1); return float(r.mean() / sd * math.sqrt(per_year)) if sd > 0 else 0.0
    return sharpe
def total(r): return float(np.prod(1 + np.asarray(r)) - 1)
def maxdd(r): c = np.cumprod(1 + np.asarray(r)); return float((c / np.maximum.accumulate(c) - 1).min())

def boot(a, b, sharpe, B=2000, block=21, seed=7):
    rng = np.random.default_rng(seed); a = np.asarray(a); b = np.asarray(b); n = len(a); nb = -(-n // block); d = []
    for _ in range(B):
        st = rng.integers(0, n, nb); ix = ((st[:, None] + np.arange(block)) % n).ravel()[:n]
        d.append(sharpe(a[ix]) - sharpe(b[ix]))
    d = np.array(d); dif = float(sharpe(a) - sharpe(b)); se = float(d.std(ddof=1))
    return dict(diff=dif, ci95=[float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))], se=se, z=dif / se if se > 0 else 0.0)

def dsr(sel_ret, trial_sh, nt):
    x = np.asarray(sel_ret); T = len(x); sr = x.mean() / x.std(ddof=1)
    z = pd.Series(x); sk = float(z.skew()); ku = float(z.kurt() + 3); g = 0.5772156649; nd = NormalDist()
    sr0 = math.sqrt(np.var(trial_sh, ddof=1)) * ((1 - g) * nd.inv_cdf(1 - 1 / nt) + g * nd.inv_cdf(1 - 1 / (nt * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr ** 2))
    return float(nd.cdf((sr - sr0) * math.sqrt(T - 1) / den))

def bonf_z(N, alpha=0.05): return NormalDist().inv_cdf(1 - alpha / N / 2)

def sample_start(px, warm, min_assets):
    cnt = (px.notna().cumsum() >= warm).sum(axis=1); ok = cnt[cnt >= min_assets]
    return ok.index[0]

def ew_weights(px):
    v = px.notna().astype(float); W = v.div(v.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0); W["CASH"] = (W.sum(axis=1) == 0).astype(float); return W

def sel_k(score, k):
    """lowest-score k per row (NaN excluded). k scalar or per-row Series. Deterministic tie-break by rank 'first'."""
    r = score.rank(axis=1, method="first", ascending=True)
    kk = k if hasattr(k, "reindex") else pd.Series(k, index=score.index)
    return r.le(kk, axis=0) & score.notna()

def run_class(name, px, variants, weight_fn, flags_fn, per_year, cost, warm, min_assets, embargo, train_frac=0.35, N_family=18, rf_cash=None):
    """variants: list of names; weight_fn(name, px)->W DF (assets+CASH); flags_fn(name, idx)->bool array; EW benchmark = monthly EW same universe."""
    sharpe = mk_sharpe(per_year); px = px.ffill(limit=5); idx = px.index; R = px.pct_change(); cashr = cash_returns(idx, per_year)
    start = sample_start(px, warm, min_assets); ix = idx[idx >= start]; n = len(ix); tr_end = int(train_frac * n); per = (n - tr_end) // 5
    fl = [(0, tr_end + k * per - embargo, tr_end + k * per, n if k == 4 else tr_end + (k + 1) * per) for k in range(5)]
    Wv = {v: weight_fn(v, px) for v in variants}; EWW = ew_weights(px)
    out = dict(name=name, sample=[str(ix[0].date()), str(ix[-1].date())], n_days=n, N_variants=len(variants), folds_def=[[str(ix[a].date()), str(ix[min(b, n) - 1].date())] for _, _, a, b in fl])
    for lab, mult in (("net", 1.0), ("net_2x", 2.0), ("gross", 0.0)):
        c = cost * mult
        bm, bt = simulate(EWW, R, cashr, month_end_flags(idx), c)
        rets = {}; turns = {}
        for v in variants: rets[v], turns[v] = simulate(Wv[v], R, cashr, flags_fn(v, idx), c)
        rets = {v: s.loc[ix] for v, s in rets.items()}; bm = bm.loc[ix]
        res = dict(folds=[], variants={}); S = []; M = []
        for k, (t0, t1, a, b) in enumerate(fl):
            tr = ix[t0:t1]; te = ix[a:b]; sh = {v: sharpe(rets[v].loc[tr]) for v in variants}; best = max(sh, key=sh.get)
            s = rets[best].loc[te]; m = bm.loc[te]; S.append(s); M.append(m)
            res["folds"].append(dict(fold=k + 1, train=[str(tr[0].date()), str(tr[-1].date())], test=[str(te[0].date()), str(te[-1].date())], selected=best,
                train_sharpe=sh[best], test_sharpe=sharpe(s), ew_test_sharpe=sharpe(m), test_return=total(s), ew_test_return=total(m), excess_return=total(s) - total(m)))
        S = pd.concat(S); M = pd.concat(M)
        for v in variants:
            r = rets[v].loc[M.index]
            res["variants"][v] = dict(sharpe=sharpe(r), total_return=total(r), maxdd=maxdd(r), turnover_per_year=float(turns[v].loc[M.index].sum() / (len(M) / per_year)),
                                      per_fold_excess=[total(rets[v].iloc[a - 0:b].values) if False else float(total(rets[v].loc[ix[a:b]]) - total(bm.loc[ix[a:b]])) for (_, _, a, b) in fl])
        res["sel"] = dict(sharpe=sharpe(S), total_return=total(S), maxdd=maxdd(S), turnover_per_year=float(np.nan))
        res["ew"] = dict(sharpe=sharpe(M), total_return=total(M), maxdd=maxdd(M))
        # selected-variant turnover: pull from the chosen variant per fold
        tv = pd.concat([turns[f["selected"]].loc[ix[a:b]] for f, (_, _, a, b) in zip(res["folds"], fl)]); res["sel"]["turnover_per_year"] = float(tv.sum() / (len(M) / per_year))
        res["ew"]["turnover_per_year"] = float(bt.loc[M.index].sum() / (len(M) / per_year))
        res["boot"] = boot(S.values, M.values, sharpe)
        res["dsr_N6"] = dsr(S.values, [rets[v].loc[M.index].mean() / rets[v].loc[M.index].std(ddof=1) for v in variants], len(variants))
        res["n_decisions"] = int(month_end_flags(M.index).sum()); res["folds_positive_excess"] = int(sum(f["excess_return"] > 0 for f in res["folds"]))
        # daily-free EW side number
        ewf = R.loc[M.index].mean(axis=1).fillna(0); res["ew_daily_free_sharpe"] = sharpe(ewf.values); res["ew_daily_free_return"] = total(ewf.values); res["ew_daily_free_maxdd"] = maxdd(ewf.values)
        res["_S"] = S; res["_M"] = M; res["_fold_bounds"] = [(ix[a], ix[min(b, n) - 1]) for (_, _, a, b) in fl]
        out[lab] = res
    return out

def verdict(out, dd_extra=None, z_prog=None):
    n, n2 = out["net"], out["net_2x"]
    chk = dict(sharpe_ci_excl0=n["boot"]["ci95"][0] > 0, ret_ge_ew=n["sel"]["total_return"] >= n["ew"]["total_return"],
               dd_ok=n["sel"]["maxdd"] >= n["ew"]["maxdd"] - 0.05, survives_2x=(n2["boot"]["ci95"][0] > 0 and n2["sel"]["total_return"] >= n["ew"]["total_return"]),
               folds_ge3=n["folds_positive_excess"] >= 3, decisions_ge100=n["n_decisions"] >= 100)
    prot = all(v for k, v in chk.items() if k != "decisions_ge100")
    kill = dict(sharpe_diff_lt_0p10=n["boot"]["diff"] < 0.10, maxdd_worse_by_5pp=not chk["dd_ok"], cost2x_ret_lt_ew=n2["sel"]["total_return"] < n["ew"]["total_return"])
    z = n["boot"]["z"]; zp = z_prog if z_prog is not None else bonf_z(209)
    lab = "PASS" if (prot and z >= zp) else ("CANDIDATE-EXPLORATORY" if prot else "NO-IMPROVEMENT")
    return dict(label=lab, protocol_bar_checks=chk, protocol_bar_pass=prot, kill=kill, killed=any(kill.values()), z=z, z_program=zp)
