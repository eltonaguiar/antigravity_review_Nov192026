import sys, os, json, hashlib, argparse, urllib.request, math
import numpy as np, pandas as pd
from math import erf
HERE = os.path.dirname(os.path.abspath(__file__))
ETF = ["GLD","SLV","USO","UNG","DBA","DBB","CPER","PDBC"]
FUT = ["CL=F","GC=F","SI=F","NG=F","HG=F","ZC=F","ZW=F","ZS=F","ES=F","NQ=F","ZN=F"]
BPS = 5e-4
LOG = []

def fetch(sym):
    path = os.path.join(HERE, "cache_" + sym.replace("=", "_") + ".csv")
    return path

def download(sym, path):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=0&period2=1797000000&interval=1d"
    for k in range(2):
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            r = d["chart"]["result"][0]
            ts = pd.to_datetime(r["timestamp"], unit="s").normalize()
            adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
            df = pd.DataFrame({"date": ts, "close": r["indicators"]["quote"][0]["close"], "adjclose": adj}).dropna()
            df = df.drop_duplicates("date", keep="last")
            df.to_csv(path, index=False); return
        except Exception as e:
            LOG.append(f"{sym} attempt{k+1} fail {e}")
    raise RuntimeError(f"source failed twice for {sym}")

def load(symbols, offline, use_adj):
    cols = {}; sha = {}
    for s in symbols:
        p = fetch(s)
        if not (offline and os.path.exists(p)):
            if not os.path.exists(p) or not offline: download(s, p)
        df = pd.read_csv(p, parse_dates=["date"]).set_index("date")
        sha[s] = hashlib.sha256(open(p, "rb").read()).hexdigest()
        cols[s] = df["adjclose" if use_adj else "close"]
    px = pd.DataFrame(cols).sort_index()
    return px, sha

def returns(px):
    r = px.pct_change()
    bad = (px <= 0) | (px.shift(1) <= 0)
    r = r.mask(bad, 0.0)
    return r

# ---------- causal weight functions: w[t] uses prices <= t ----------
def month_start(idx):
    m = pd.Series(idx.to_period("M"), index=idx)
    return (m != m.shift(1)).values

def hold_monthly(w, idx):
    ms = month_start(idx)
    out = w.where(pd.Series(ms, index=idx), np.nan).ffill()
    return out

def ew(px):
    n = px.shape[1]
    w = pd.DataFrame(1.0 / n, index=px.index, columns=px.columns)
    return hold_monthly(w, px.index)

def tsmom(px, L, ls):
    s = np.sign(px / px.shift(L) - 1.0)
    if not ls: s = s.clip(lower=0)
    return (s / px.shape[1]).fillna(0.0)

def ma(px, L):
    return ((px > px.rolling(L).mean()).astype(float) / px.shape[1]).where(px.rolling(L).mean().notna(), 0.0)

def csmom(px, L):
    ret = px / px.shift(L) - 1.0
    n = px.shape[1]; k = n // 2
    rk = ret.rank(axis=1, ascending=False)
    w = ((rk <= k) & ret.notna()).astype(float) / k
    return hold_monthly(w, px.index)

def voltarget(px, rets, tgt):
    base = ew(px)
    pr = (base.shift(1) * rets).sum(axis=1)
    vol = pr.rolling(60).std() * np.sqrt(252)
    sc = (tgt / vol).clip(upper=1.0).fillna(0.0)
    return base.mul(sc, axis=0)

def donchian(px, N):
    hi = px.rolling(N).max().shift(1); lo = px.rolling(max(N // 2, 2)).min().shift(1)
    A = px.values; H = hi.values; Lo = lo.values
    pos = np.zeros(A.shape); 
    for t in range(1, A.shape[0]):
        prev = pos[t-1]
        up = A[t] > H[t]; dn = A[t] < Lo[t]
        pos[t] = np.where(up, 1.0, np.where(dn, 0.0, prev))
    return pd.DataFrame(pos / px.shape[1], index=px.index, columns=px.columns)

def invvol(px, rets):
    iv = 1.0 / (rets.rolling(60).std())
    w = iv.div(iv.sum(axis=1), axis=0).fillna(0.0)
    return hold_monthly(w, px.index)

def variants(px, rets):
    V = {}
    for L in (21, 63, 252): V[f"tsmom_lf_{L}"] = tsmom(px, L, False)
    for L in (21, 63, 252): V[f"tsmom_ls_{L}"] = tsmom(px, L, True)
    for L in (100, 200): V[f"ma_{L}"] = ma(px, L)
    for L in (63, 252): V[f"csmom_{L}"] = csmom(px, L).fillna(0.0)
    for t in (0.10, 0.15): V[f"voltgt_{int(t*100)}"] = voltarget(px, rets, t)
    for N in (55, 100, 200): V[f"donchian_{N}"] = donchian(px, N)
    V["invvol"] = invvol(px, rets)
    assert len(V) == 16
    return V

# ---------- simulation ----------
def simulate(w, rets, cost):
    W = w.fillna(0.0).values; R = rets.fillna(0.0).values
    T = W.shape[0]
    gross = np.zeros(T); net = np.zeros(T); turn = np.zeros(T)
    held = np.zeros(W.shape[1])  # weights actually held entering day t (signal from t-1)
    prev_tgt = np.zeros(W.shape[1])
    for t in range(T):
        # trade at close t-1 to target W[t-1]; earn R[t]
        tgt = W[t-1] if t > 0 else np.zeros(W.shape[1])
        to = np.abs(tgt - held).sum()
        g = (tgt * R[t]).sum()
        gross[t] = g; turn[t] = to; net[t] = g - to * cost
        # drift
        v = 1.0 + g
        held = tgt * (1.0 + R[t]) / v if v > 0 else np.zeros_like(tgt)
    idx = w.index
    return pd.Series(gross, idx), pd.Series(net, idx), pd.Series(turn, idx)

def sharpe(r):
    s = r.std()
    return float(r.mean() / s * np.sqrt(252)) if s > 0 else 0.0
def total(r): return float((1 + r).prod() - 1)
def maxdd(r):
    c = (1 + r).cumprod(); return float((c / c.cummax() - 1).min())
def stats(r):
    return dict(sharpe=sharpe(r), total_return=total(r), ann_return=float((1+r).prod()**(252/len(r))-1) if len(r) else 0, maxdd=maxdd(r), ann_vol=float(r.std()*np.sqrt(252)))

def boot_ci(a, b, B=2000, block=21, seed=7, alphas=(0.05, 0.05/16)):
    rng = np.random.default_rng(seed)
    x = a.values; y = b.values; n = len(x); nb = int(math.ceil(n / block))
    diffs = np.empty(B)
    for i in range(B):
        st = rng.integers(0, n - block + 1, nb)
        ix = (st[:, None] + np.arange(block)).ravel()[:n]
        xs, ys = x[ix], y[ix]
        diffs[i] = xs.mean()/xs.std()*np.sqrt(252) - ys.mean()/ys.std()*np.sqrt(252)
    out = {}
    for al in alphas:
        out[f"{(1-al)*100:.2f}%"] = [float(np.quantile(diffs, al/2)), float(np.quantile(diffs, 1-al/2))]
    return out

def ncdf(x): return 0.5 * (1 + erf(x / math.sqrt(2)))
def dsr(r, N, srs):
    # Bailey & Lopez de Prado deflated Sharpe, daily units
    T = len(r); sr = r.mean() / r.std()
    sk = float(((r - r.mean())**3).mean() / r.std()**3); ku = float(((r - r.mean())**4).mean() / r.std()**4)
    v = np.var(srs) if len(srs) > 1 else 0.0
    g = 0.5772156649
    from statistics import NormalDist
    nd = NormalDist()
    emax = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1/N) + g * nd.inv_cdf(1 - 1/(N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr**2))
    return float(ncdf((sr - emax) * math.sqrt(T - 1) / den)), float(emax * math.sqrt(252))

def run_class(name, symbols, offline, use_adj, single):
    px, sha = load(symbols, offline, use_adj)
    px = px.dropna()  # common window
    rets = returns(px)
    V = variants(px, rets)
    bw = ew(px)
    out = dict(class_=name, symbols=symbols, window=[str(px.index[0].date()), str(px.index[-1].date())], n_days=len(px), sha256=sha, N=16)
    sims = {}
    for c, tag in ((BPS, "1x"), (2*BPS, "2x")):
        for k, w in V.items():
            sims[(k, tag)] = simulate(w, rets, c)
        sims[("EW", tag)] = simulate(bw, rets, c)
    n = len(px); i0 = int(n * 0.4); fold_edges = [i0 + int(round((n - i0) * j / 5)) for j in range(6)]
    emb = 21
    folds = []
    oos = {"strat1": [], "strat2": [], "ew1": [], "ew2": [], "gross": []}
    trades = 0
    for f in range(5):
        a, b = fold_edges[f], fold_edges[f+1]
        tr_end = a - emb
        sel = max(V, key=lambda k: sharpe(sims[(k, "1x")][1].iloc[:tr_end]))
        sl = slice(a, b)
        s1 = sims[(sel, "1x")][1].iloc[sl]; s2 = sims[(sel, "2x")][1].iloc[sl]; gg = sims[(sel, "1x")][0].iloc[sl]
        e1 = sims[("EW", "1x")][1].iloc[sl]; e2 = sims[("EW", "2x")][1].iloc[sl]
        trades += int((sims[(sel, "1x")][2].iloc[sl] > 1e-6).sum())
        for key, v in zip(("strat1","strat2","ew1","ew2","gross"), (s1, s2, e1, e2, gg)): oos[key].append(v)
        folds.append(dict(fold=f+1, test=[str(px.index[a].date()), str(px.index[b-1].date())], selected=sel,
                          strat_net=stats(s1), ew_net=stats(e1), excess_return=total(s1) - total(e1), sharpe_diff=sharpe(s1) - sharpe(e1)))
    O = {k: pd.concat(v) for k, v in oos.items()}
    ci = boot_ci(O["strat1"], O["ew1"])
    srs = [sharpe(sims[(k, "1x")][1].iloc[fold_edges[0]:]) / np.sqrt(252) for k in V]
    d, emax = dsr(O["strat1"], 16, srs)
    st1, ste1, st2, ste2 = stats(O["strat1"]), stats(O["ew1"]), stats(O["strat2"]), stats(O["ew2"])
    crit = dict(
        a_ci_excludes0=ci["95.00%"][0] > 0,
        b_return_ge_ew=st1["total_return"] >= ste1["total_return"],
        c_dd_ok=abs(st1["maxdd"]) <= abs(ste1["maxdd"]) + 0.05,
        d_survives_2x=(st2["sharpe"] > ste2["sharpe"]) and (st2["total_return"] >= ste2["total_return"]),
        e_folds_pos=sum(1 for x in folds if x["excess_return"] > 0) >= 3,
        f_decisions_ge_100=trades >= 100)
    full_tbl = {}
    for k in V:
        g, nn, tt = sims[(k, "1x")]; n2 = sims[(k, "2x")][1]
        full_tbl[k] = dict(gross=stats(g.iloc[i0:]), net=stats(nn.iloc[i0:]), net_2x=stats(n2.iloc[i0:]), ann_turnover=float(tt.iloc[i0:].mean()*252))
    full_tbl["EW"] = dict(net=stats(sims[("EW","1x")][1].iloc[i0:]), net_2x=stats(sims[("EW","2x")][1].iloc[i0:]), gross=stats(sims[("EW","1x")][0].iloc[i0:]))
    single_r = rets[single].iloc[fold_edges[0]:fold_edges[-1]]
    out.update(oos_window=[str(O["strat1"].index[0].date()), str(O["strat1"].index[-1].date())],
        folds=folds, oos_strategy_net=st1, oos_strategy_gross=stats(O["gross"]), oos_strategy_net_2x=st2,
        oos_ew_net=ste1, oos_ew_net_2x=ste2, single_index=dict(sym=single, **stats(single_r)),
        sharpe_diff=st1["sharpe"] - ste1["sharpe"], bootstrap_ci_sharpe_diff=ci,
        dsr_prob=d, expected_max_sharpe_null_ann=emax, bonferroni_alpha=0.05/16,
        oos_decisions=trades, criteria=crit, PASS=all(crit.values()), all_variants_oos_window=full_tbl)
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    res = {"stooq": "gc.f via stooq.com returned JS-gated HTML, not CSV (fail); dropped", "fetch_log": LOG}
    res["commodity_etf"] = run_class("COMMODITY_ETF", ETF, a.offline, True, "GLD")
    res["futures"] = run_class("FUTURES", FUT, a.offline, False, "ES=F")
    res["fetch_log"] = LOG
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    for k in ("commodity_etf", "futures"):
        r = res[k]
        print(k, r["window"], r["oos_window"], "days", r["n_days"])
        print(" OOS net", {x: round(v, 4) for x, v in r["oos_strategy_net"].items()})
        print(" EW   net", {x: round(v, 4) for x, v in r["oos_ew_net"].items()})
        print(" 2x net  ", round(r["oos_strategy_net_2x"]["sharpe"], 3), "2x EW", round(r["oos_ew_net_2x"]["sharpe"], 3))
        print(" sharpe diff", round(r["sharpe_diff"], 3), r["bootstrap_ci_sharpe_diff"], "DSR p", round(r["dsr_prob"], 3))
        print(" folds", [(f["selected"], round(f["excess_return"], 3)) for f in r["folds"]], "decisions", r["oos_decisions"])
        print(" criteria", r["criteria"], "PASS", r["PASS"])

