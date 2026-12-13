import sys, os, json, hashlib, time, math, argparse, urllib.request
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(HERE, "cache"); os.makedirs(CACHE, exist_ok=True)
EQ = "AAPL MSFT AMZN GOOGL NVDA JPM BAC WFC C GS XOM CVX COP JNJ PFE MRK ABT UNH LLY PG KO PEP WMT COST HD MCD NKE DIS CAT BA GE HON UPS INTC CSCO ORCL T VZ".split()
ETF = "SPY QQQ IWM EFA EEM XLF XLE XLK XLV XLU XLP XLY TLT GLD".split()
FALL = "SHY"; START = "2005-01-03"; COST = 5e-4
VARIANTS = ["MOM_126_top33","MOM_252_top33","TREND_MA100_cash","TREND_MA200_cash","TREND_MA100_SHY","TREND_MA200_SHY",
            "VOL_10","VOL_15","DUAL_126","DUAL_252","MKT_MA150","MKT_MA200","DD_10","DD_15"]
N = len(VARIANTS)

def fetch(sym, offline, fetch_log):
    p = os.path.join(CACHE, sym + ".csv")
    if not os.path.exists(p):
        if offline: return None
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=1072915200&period2=2000000000&interval=1d&events=div,splits"
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"}), timeout=30).read())["chart"]["result"][0]
            s = pd.Series(d["indicators"]["adjclose"][0]["adjclose"], index=pd.to_datetime(d["timestamp"], unit="s").normalize(), name=sym)
            s.dropna().to_csv(p, header=True); fetch_log.append((sym, "ok"))
        except Exception as e:
            fetch_log.append((sym, "FAIL " + str(e)[:60])); return None
    return pd.read_csv(p, index_col=0, parse_dates=True).iloc[:, 0]

def load(offline):
    log = []; px = {}; fails = 0
    for s in sorted(set(EQ + ETF + [FALL])):
        x = fetch(s, offline, log)
        if x is None:
            fails += 1
            if fails >= 2 and not offline: print("2 fetch failures; stopping source", log[-2:]); break
        else: px[s] = x; fails = 0
    df = pd.DataFrame(px).sort_index()
    sha = {s: hashlib.sha256(open(os.path.join(CACHE, s + ".csv"), "rb").read()).hexdigest() for s in px}
    return df, sha, log

# ---------- causal features: every function uses only rows <= t ----------
def mom(px, lb, skip=21): return px.shift(skip) / px.shift(lb) - 1
def ma(px, n): return px.rolling(n).mean()

def target_weights(name, px, cols):
    """daily target weights (DataFrame cols + SHY), row t uses data <= t only. Rebalance sampling happens in the sim."""
    P = px[cols]; n = len(cols); W = pd.DataFrame(0.0, index=px.index, columns=cols + [FALL])
    ew_ret = P.pct_change().mean(axis=1); ew_idx = (1 + ew_ret.fillna(0)).cumprod()
    valid = P.notna()
    if name.startswith("MOM"):
        m = mom(P, int(name.split("_")[1])); r = m.rank(axis=1, ascending=False)
        k = np.floor(m.notna().sum(axis=1) / 3).clip(lower=1)
        sel = r.le(k, axis=0) & m.notna(); W[cols] = sel.div(sel.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    elif name.startswith("TREND"):
        _, n_ma, fb = name.split("_"); n_ma = int(n_ma[2:])
        up = (P > ma(P, n_ma)) & valid; cnt = valid.sum(axis=1).replace(0, np.nan)
        W[cols] = up.div(cnt, axis=0).fillna(0)
        if fb == "SHY": W[FALL] = (valid & ~up).sum(axis=1).div(cnt).fillna(0)
    elif name.startswith("VOL"):
        tgt = int(name.split("_")[1]) / 100; vol = ew_ret.rolling(60).std() * math.sqrt(252)
        s = (tgt / vol).clip(upper=1).fillna(0); base = valid.div(valid.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
        W[cols] = base.mul(s, axis=0)
    elif name.startswith("DUAL"):
        m = mom(P, int(name.split("_")[1])); r = m.rank(axis=1, ascending=False)
        k = np.floor(m.notna().sum(axis=1) / 2).clip(lower=1)
        sel = r.le(k, axis=0) & (m > 0); W[cols] = sel.div(m.notna().sum(axis=1).replace(0, np.nan), axis=0).fillna(0) * 0 + \
            sel.astype(float).div(np.maximum(k, 1), axis=0)
    elif name.startswith("MKT"):
        on = (ew_idx > ma(ew_idx, int(name[6:]))).astype(float)
        W[cols] = valid.div(valid.sum(axis=1).replace(0, np.nan), axis=0).fillna(0).mul(on, axis=0)
    elif name.startswith("DD"):
        thr = int(name.split("_")[1]) / 100; dd = ew_idx / ew_idx.cummax() - 1; ok = ew_idx > ma(ew_idx, 100)
        month_end = rebal_flags(px.index); state = 1.0; st = np.ones(len(px))
        for i in range(len(px)):
            if month_end[i]:
                if state == 1.0 and dd.iloc[i] < -thr: state = 0.0
                elif state == 0.0 and ok.iloc[i]: state = 1.0
            st[i] = state
        W[cols] = valid.div(valid.sum(axis=1).replace(0, np.nan), axis=0).fillna(0).mul(st, axis=0)
    else: raise ValueError(name)
    return W

def rebal_flags(idx):
    m = np.array(idx.month); f = np.zeros(len(idx), bool); f[:-1] = m[:-1] != m[1:]; return f  # calendar-only

def simulate(W, px, cols, cost, start=START):
    """decision at close i (month-end) -> trade at close i+1 -> earns from i+2. costs on |dw|*cost."""
    allc = cols + [FALL]; R = px[allc].pct_change().fillna(0).values; Wv = W[allc].values
    idx = px.index; flags = rebal_flags(idx); w = np.zeros(len(allc)); pend = None
    out = np.zeros(len(idx)); turn = np.zeros(len(idx))
    for j in range(len(idx)):
        pr = R[j]; g = w @ pr; out[j] = g
        if g != 0 or w.sum() > 0:
            w = w * (1 + pr) / (1 + g)
        if pend is not None:
            tw = pend; turn[j] = np.abs(tw - w).sum(); out[j] -= turn[j] * cost; w = tw.copy(); pend = None
        if flags[j]: pend = np.nan_to_num(Wv[j])
    s = pd.Series(out, idx); return s[s.index >= start], pd.Series(turn, idx)[s.index >= start]

def sharpe(r): r = np.asarray(r); sd = r.std(ddof=1); return float(r.mean() / sd * math.sqrt(252)) if sd > 0 else 0.0
def total(r): return float(np.prod(1 + np.asarray(r)) - 1)
def maxdd(r): c = np.cumprod(1 + np.asarray(r)); return float((c / np.maximum.accumulate(c) - 1).min())
def stats(r): return dict(sharpe=sharpe(r), total_return=total(r), maxdd=maxdd(r), ann_ret=float((1 + total(r)) ** (252 / len(r)) - 1))

def bootstrap_sharpe_diff(a, b, B=2000, block=21, seed=7):
    rng = np.random.default_rng(seed); a = np.asarray(a); b = np.asarray(b); n = len(a); nb = -(-n // block); d = []
    for _ in range(B):
        st = rng.integers(0, n, nb); ix = ((st[:, None] + np.arange(block)) % n).ravel()[:n]
        d.append(sharpe(a[ix]) - sharpe(b[ix]))
    d = np.array(d); return [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))], float(sharpe(a) - sharpe(b))

def dsr(sel_ret, trial_sharpes_daily, nt):
    x = np.asarray(sel_ret); T = len(x); sr = x.mean() / x.std(ddof=1)
    z = pd.Series(x); sk = float(z.skew()); ku = float(z.kurt() + 3); g = 0.5772156649; nd = NormalDist()
    sr0 = math.sqrt(np.var(trial_sharpes_daily, ddof=1)) * ((1 - g) * nd.inv_cdf(1 - 1 / nt) + g * nd.inv_cdf(1 - 1 / (nt * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr ** 2))
    return float(nd.cdf((sr - sr0) * math.sqrt(T - 1) / den))

def folds(idx):
    ix = idx[idx >= START]; n = len(ix); tr_end = ix[ix < pd.Timestamp("2010-01-01")].size
    per = (n - tr_end) // 5; out = []
    for k in range(5):
        a = tr_end + k * per; b = n if k == 4 else a + per
        out.append((0, a - 21, a, b))  # train [0,a-21) purge/embargo 21d, test [a,b)
    return ix, out

def run_universe(name, cols, px, cost_mult):
    cost = COST * cost_mult
    ew = pd.DataFrame(0.0, index=px.index, columns=cols + [FALL]); v = px[cols].notna()
    ew[cols] = v.div(v.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    bm, bm_turn = simulate(ew, px, cols, cost)
    rets = {}; turns = {}
    for vn in VARIANTS:
        rets[vn], turns[vn] = simulate(target_weights(vn, px, cols), px, cols, cost)
    ix, fl = folds(px.index); res = dict(folds=[], variants={}); sel_parts = []; bm_parts = []
    for k, (t0, t1, a, b) in enumerate(fl):
        tr = ix[t0:t1]; te = ix[a:b]
        tr_sh = {vn: sharpe(rets[vn].loc[tr]) for vn in VARIANTS}; best = max(tr_sh, key=tr_sh.get)
        s = rets[best].loc[te]; m = bm.loc[te]; sel_parts.append(s); bm_parts.append(m)
        res["folds"].append(dict(fold=k + 1, train=[str(tr[0].date()), str(tr[-1].date())], test=[str(te[0].date()), str(te[-1].date())],
            selected=best, train_sharpe=tr_sh[best], test_sharpe=sharpe(s), ew_test_sharpe=sharpe(m),
            test_return=total(s), ew_test_return=total(m), excess_return=total(s) - total(m)))
    S = pd.concat(sel_parts); M = pd.concat(bm_parts)
    for vn in VARIANTS:
        te_all = rets[vn].loc[M.index]
        res["variants"][vn] = dict(stats=stats(te_all), per_fold_excess=[total(rets[vn].loc[ix[a:b]]) - total(bm.loc[ix[a:b]]) for (_, _, a, b) in fl],
            avg_monthly_turnover=float(turns[vn].loc[M.index].sum() / (len(M) / 21)))
    res["wf_selected"] = stats(S); res["ew"] = stats(M)
    ci, dif = bootstrap_sharpe_diff(S.values, M.values)
    res["sharpe_diff"] = dif; res["sharpe_diff_ci95"] = ci
    res["dsr"] = dsr(S.values, [rets[vn].loc[M.index].mean() / rets[vn].loc[M.index].std(ddof=1) for vn in VARIANTS], N)
    res["n_decisions"] = int(rebal_flags(M.index).sum()); res["n_days"] = len(M)
    res["folds_positive_excess"] = int(sum(f["excess_return"] > 0 for f in res["folds"]))
    return res

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    px, sha, log = load(a.offline); px = px.ffill(limit=5)
    out = dict(N_trials=N, bonferroni_alpha=0.05 / N, cost_bp_per_side=5, data_sha256=sha, fetch_log=log, universes={})
    for nm, cols in (("EQUITY", EQ), ("ETF", ETF)):
        have = [c for c in cols if c in px.columns and px[c].first_valid_index() is not None and px[c].first_valid_index() <= pd.Timestamp("2005-01-04")]
        dropped = [c for c in cols if c not in have]; u = {}
        for lab, mult in (("net_5bp", 1), ("net_10bp_2x", 2), ("gross_0bp", 0)):
            u[lab] = run_universe(nm, have, px, mult)
        u["tickers_used"] = have; u["tickers_dropped"] = dropped
        spy, _ = simulate(pd.DataFrame({**{c: 0.0 for c in have}, FALL: 0.0, }, index=px.index).assign(), px, have, 0) if False else (None, None)
        sp = px["SPY"].pct_change().loc[u["net_5bp"]["folds"][0]["test"][0]:]
        u["spy_buyhold_same_test_window"] = stats(sp.dropna().values)
        n5, n10 = u["net_5bp"], u["net_10bp_2x"]
        def ok(r): return (r["sharpe_diff_ci95"][0] > 0 and r["wf_selected"]["total_return"] >= r["ew"]["total_return"]
                           and r["wf_selected"]["maxdd"] >= r["ew"]["maxdd"] - 0.05)
        u["pass_checks"] = dict(sharpe_ci_excl0_5bp=n5["sharpe_diff_ci95"][0] > 0, ret_ge_ew_5bp=n5["wf_selected"]["total_return"] >= n5["ew"]["total_return"],
            dd_ok_5bp=n5["wf_selected"]["maxdd"] >= n5["ew"]["maxdd"] - 0.05, survives_2x=ok(n10),
            folds_ge3_positive=n5["folds_positive_excess"] >= 3, decisions_ge100=n5["n_decisions"] >= 100)
        u["VERDICT"] = "PASS" if all(u["pass_checks"].values()) else "NO-IMPROVEMENT"
        out["universes"][nm] = u
        print(nm, u["VERDICT"], u["pass_checks"], "| WF sel", {k: round(v, 3) for k, v in n5["wf_selected"].items()},
              "| EW", {k: round(v, 3) for k, v in n5["ew"].items()}, "| dSharpe", round(n5["sharpe_diff"], 3), n5["sharpe_diff_ci95"], "DSR", round(n5["dsr"], 3))
        for f in n5["folds"]: print("  fold", f["fold"], f["test"], f["selected"], "ex_ret=%.3f" % f["excess_return"])
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)

if __name__ == "__main__": main()
