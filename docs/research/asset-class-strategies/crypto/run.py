import sys, json, hashlib, time, os, urllib.request
import numpy as np, pandas as pd
D = os.path.dirname(os.path.abspath(__file__))
SYMS = ["BTC","ETH","BNB","XRP","ADA","LTC","LINK","TRX","DOGE","SOL"]
BASES = ("https://api.binance.com/api/v3/klines", "https://data-api.binance.vision/api/v3/klines")
START, END = "2020-09-01", "2026-12-12"

def fetch(sym):
    p = os.path.join(D, f"{sym}USDT_1d.csv")
    start = int(pd.Timestamp(START, tz="UTC").timestamp()*1000)
    end = int(pd.Timestamp(END, tz="UTC").timestamp()*1000) + 86400000
    rows = []; cur = start
    while cur < end:
        got = None
        for b in BASES:
            try:
                u = f"{b}?symbol={sym}USDT&interval=1d&startTime={cur}&limit=1000"
                got = json.load(urllib.request.urlopen(u, timeout=30)); break
            except Exception as e:
                last = e
        if got is None: raise RuntimeError(f"fetch failed {sym}: {last}")
        if not got: break
        rows += got; cur = got[-1][0] + 86400000
        if len(got) < 1000: break
        time.sleep(0.2)
    df = pd.DataFrame([[pd.Timestamp(r[0], unit="ms").strftime("%Y-%m-%d"), float(r[4])] for r in rows], columns=["date","close"])
    df.drop_duplicates("date").to_csv(p, index=False)

def load(offline):
    cl = {}; sha = {}
    for s in SYMS:
        p = os.path.join(D, f"{s}USDT_1d.csv")
        if not (offline and os.path.exists(p)): fetch(s)
        sha[s] = hashlib.sha256(open(p,"rb").read()).hexdigest()
        df = pd.read_csv(p); cl[s] = df.set_index("date")["close"]
    c = pd.DataFrame(cl); c.index = pd.to_datetime(c.index)
    return c.loc[START:END].dropna(), sha

# ---------- weights (causal: row t uses data <= t) ----------
def sma(c, L): return c.rolling(L).mean()
def w_trend(c, L): return (c > sma(c, L)).astype(float) / c.shape[1]
def w_ema(c, f, s):
    return (c.ewm(span=f, adjust=False).mean() > c.ewm(span=s, adjust=False).mean()).astype(float) / c.shape[1]
def w_don(c, n, m):
    hi = c.rolling(n).max().shift(1); lo = c.rolling(m).min().shift(1)
    out = pd.DataFrame(0.0, index=c.index, columns=c.columns); st = np.zeros(c.shape[1])
    for i in range(len(c)):
        x = c.iloc[i].values
        enter = x > np.nan_to_num(hi.iloc[i].values, nan=np.inf)
        exit_ = x < np.nan_to_num(lo.iloc[i].values, nan=-np.inf)
        st = np.where(enter, 1.0, np.where(exit_, 0.0, st)); out.iloc[i] = st
    return out / c.shape[1]
def ew_index(c):
    r = c.pct_change().mean(axis=1).fillna(0); return (1+r).cumprod(), r
def w_vt(c, tgt):
    _, r = ew_index(c); vol = r.rolling(30).std()*np.sqrt(365)
    lev = (tgt/vol).clip(upper=1.0).fillna(0)
    return pd.DataFrame(np.outer(lev.values, np.ones(c.shape[1])/c.shape[1]), index=c.index, columns=c.columns)
def w_dd(c, X):
    idx, _ = ew_index(c); dd = idx/idx.rolling(180, min_periods=1).max() - 1
    st = 1.0; v = []
    for d in dd.values:
        if st == 1.0 and d < -X: st = 0.0
        elif st == 0.0 and d > -X/2: st = 1.0
        v.append(st)
    return pd.DataFrame(np.outer(v, np.ones(c.shape[1])/c.shape[1]), index=c.index, columns=c.columns)
def w_btc(c, L):
    on = (c["BTC"] > sma(c["BTC"], L)).astype(float)
    return pd.DataFrame(np.outer(on.values, np.ones(c.shape[1])/c.shape[1]), index=c.index, columns=c.columns)
def w_xs(c, lb, k, trend=False):
    mom = c.pct_change(lb); out = pd.DataFrame(0.0, index=c.index, columns=c.columns)
    cur = np.zeros(c.shape[1]); s100 = sma(c, 100)
    for i in range(len(c)):
        if c.index[i].weekday() == 0 and not np.isnan(mom.iloc[i]).any():
            top = mom.iloc[i].rank(ascending=False) <= k
            if trend: top = top & (c.iloc[i] > s100.iloc[i])
            cur = top.values.astype(float) / k
        out.iloc[i] = cur
    return out

def variants(c):
    V = {}
    for L in (50,100,200): V[f"V{len(V)+1:02d}_trendEW_SMA{L}"] = w_trend(c, L)
    for f,s in ((10,50),(20,100),(50,200)): V[f"V{len(V)+1:02d}_EMA{f}_{s}"] = w_ema(c, f, s)
    for n,m in ((55,20),(100,50)): V[f"V{len(V)+1:02d}_Donchian{n}_{m}"] = w_don(c, n, m)
    for t in (.4,.6,.8): V[f"V{len(V)+1:02d}_volTarget{int(t*100)}"] = w_vt(c, t)
    for lb in (30,60,90):
        for k in (3,5): V[f"V{len(V)+1:02d}_XSmom{lb}_top{k}"] = w_xs(c, lb, k)
    for X in (.2,.3,.4): V[f"V{len(V)+1:02d}_ddDerisk{int(X*100)}"] = w_dd(c, X)
    for L in (100,200): V[f"V{len(V)+1:02d}_BTCregime{L}"] = w_btc(c, L)
    for lb in (60,90): V[f"V{len(V)+1:02d}_momTrend{lb}_top5"] = w_xs(c, lb, 5, True)
    return V

# ---------- portfolio ----------
def port_returns(c, w, cost_bp):
    """net daily returns. w[t] decided at close t, earns ret t->t+1."""
    r = c.pct_change().shift(-1).fillna(0).values; W = w.fillna(0).values
    net = np.zeros(len(c)); gross = np.zeros(len(c)); prev = np.zeros(W.shape[1]); turn = np.zeros(len(c))
    for t in range(len(c)):
        tv = np.abs(W[t]-prev).sum(); turn[t] = tv
        g = (W[t]*r[t]).sum(); gross[t] = g; net[t] = g - tv*cost_bp/1e4
        pr = W[t]*(1+r[t]); prev = pr/(1+g) if (1+g) != 0 else pr
    return pd.Series(net, c.index), pd.Series(gross, c.index), pd.Series(turn, c.index)
def bh_returns(c, cost_bp=20):
    r = c.pct_change().shift(-1).fillna(0); n = c.shape[1]; w = np.ones(n)/n; out = []
    for t in range(len(c)):
        g = (w*r.iloc[t].values).sum(); out.append(g); w = w*(1+r.iloc[t].values)/(1+g)
    s = pd.Series(out, c.index); s.iloc[0] -= cost_bp/1e4; return s

def sharpe(x): x = np.asarray(x); return float(x.mean()/x.std(ddof=1)*np.sqrt(365)) if x.std() > 0 else 0.0
def tot(x): return float(np.prod(1+np.asarray(x))-1)
def mdd(x): e = np.cumprod(1+np.asarray(x)); return float((e/np.maximum.accumulate(e)-1).min())
def boot_diff(a, b, B=2000, blk=10, seed=7):
    rng = np.random.default_rng(seed); d = np.asarray(a)-np.asarray(b); n = len(d); out = []
    a = np.asarray(a); b = np.asarray(b); nb = int(np.ceil(n/blk))
    for _ in range(B):
        idx = (rng.integers(0, n-blk+1, nb)[:,None] + np.arange(blk)).ravel()[:n]
        out.append(sharpe(a[idx]) - sharpe(b[idx]))
    return np.percentile(out, [2.5, 97.5]).tolist()
def dsr(x, N):
    from math import sqrt
    from statistics import NormalDist
    x = np.asarray(x); n = len(x); sr = x.mean()/x.std(ddof=1)
    sk = ((x-x.mean())**3).mean()/x.std()**3; ku = ((x-x.mean())**4).mean()/x.std()**4
    nd = NormalDist(); g = 0.5772
    sr0 = sqrt(1/n*0+ (1/ (n-1)) ) * ((1-g)*nd.inv_cdf(1-1/N) + g*nd.inv_cdf(1-1/(N*2.718281828)))  # trials var ~ 1/(n-1) (iid SR est. var)
    z = (sr-sr0)*sqrt(n-1)/sqrt(1-sk*sr+(ku-1)/4*sr**2)
    return float(nd.cdf(z)), float(sr0*np.sqrt(365))

def walk(c, V, cost_bp, bench, bh_idx_cost):
    n = len(c); first = 730; emb = 5; nf = 5; edges = np.linspace(first, n, nf+1).astype(int)
    R = {k: port_returns(c, w, cost_bp) for k, w in V.items()}
    folds = []; oos = []; bo = []
    for f in range(nf):
        a, b = edges[f], edges[f+1]; trn_end = a - emb
        sc = {k: sharpe(R[k][0].iloc[:trn_end].values) for k in V}
        best = max(sc, key=sc.get)
        te = R[best][0].iloc[a:b]; be = bench.iloc[a:b]
        folds.append(dict(fold=f+1, test=[str(c.index[a].date()), str(c.index[b-1].date())], selected=best,
            train_sharpe=sc[best], test_net_sharpe=sharpe(te), test_net_ret=tot(te), test_gross_ret=tot(R[best][1].iloc[a:b]),
            ew_ret=tot(be), ew_sharpe=sharpe(be), excess_ret=tot(te)-tot(be)))
        oos.append(te); bo.append(be)
    O = pd.concat(oos); B = pd.concat(bo)
    ci = boot_diff(O.values, B.values)
    d, sr0 = dsr(O.values, len(V))
    return dict(cost_bp=cost_bp, folds=folds, oos_days=len(O), oos_net_sharpe=sharpe(O), ew_sharpe=sharpe(B),
        sharpe_diff=sharpe(O)-sharpe(B), sharpe_diff_ci95=ci, oos_net_ret=tot(O), ew_ret=tot(B), oos_mdd=mdd(O), ew_mdd=mdd(B),
        folds_positive=sum(1 for x in folds if x["excess_ret"] > 0), dsr_prob=d, dsr_sr0_annual=sr0,
        n_position_changes=int(sum((R[f_["selected"]][2].iloc[edges[f_["fold"]-1]:edges[f_["fold"]]] > 1e-9).sum() for f_ in folds))), R

def main():
    off = "--offline" in sys.argv
    c, sha = load(off); V = variants(c); N = len(V); assert N == 24, N
    out = dict(N=N, bonferroni_alpha=0.05/N, universe=SYMS, window=[str(c.index[0].date()), str(c.index[-1].date())], days=len(c), data_sha256=sha, variants={})
    bench = bh_returns(c)
    rb = c.pct_change().mean(axis=1).shift(-1).fillna(0)
    out["benchmarks_full_window"] = dict(
        EW_buyhold=dict(sharpe=sharpe(bench), ret=tot(bench), mdd=mdd(bench)),
        EW_daily_rebal_gross=dict(sharpe=sharpe(rb), ret=tot(rb), mdd=mdd(rb)),
        BTC_buyhold=dict(sharpe=sharpe(c["BTC"].pct_change().shift(-1).fillna(0)), ret=float(c["BTC"].iloc[-1]/c["BTC"].iloc[0]-1), mdd=mdd(c["BTC"].pct_change().shift(-1).fillna(0))))
    for k, w in V.items():
        nt, gr, tn = port_returns(c, w, 20); n2, _, _ = port_returns(c, w, 40)
        out["variants"][k] = dict(full_window_info_only=dict(gross_sharpe=sharpe(gr), net_sharpe=sharpe(nt), net2x_sharpe=sharpe(n2),
            gross_ret=tot(gr), net_ret=tot(nt), net2x_ret=tot(n2), net_mdd=mdd(nt), annual_turnover=float(tn.sum()/len(c)*365)))
    out["walkforward_1x"], _ = walk(c, V, 20, bench, 20)
    out["walkforward_2x"], _ = walk(c, V, 40, bench, 20)
    w1, w2 = out["walkforward_1x"], out["walkforward_2x"]
    def ok(w): return w["sharpe_diff_ci95"][0] > 0 and w["oos_net_ret"] >= w["ew_ret"] and w["oos_mdd"] >= w["ew_mdd"] - 0.05 and w["folds_positive"] >= 3
    out["pass_checks"] = dict(ok_1x=bool(ok(w1)), ok_2x=bool(ok(w2)), decisions_ge_100=w1["n_position_changes"] >= 100)
    out["verdict"] = "PASS" if (ok(w1) and ok(w2) and w1["n_position_changes"] >= 100) else "NO-IMPROVEMENT"
    json.dump(out, open(os.path.join(D, "results.json"), "w"), indent=1)
    for k, v in out["variants"].items(): print(k, {a: round(b, 3) for a, b in v["full_window_info_only"].items()})
    print("BENCH", out["benchmarks_full_window"])
    for key in ("walkforward_1x", "walkforward_2x"):
        w = out[key]; print(key, {a: (round(b, 4) if isinstance(b, float) else b) for a, b in w.items() if a != "folds"})
        for f in w["folds"]: print("  ", {a: (round(b, 3) if isinstance(b, float) else b) for a, b in f.items()})
    print("VERDICT", out["verdict"], out["pass_checks"])
if __name__ == "__main__": main()
