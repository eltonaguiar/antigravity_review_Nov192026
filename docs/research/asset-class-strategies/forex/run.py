import sys, os, io, json, hashlib, urllib.request
import numpy as np, pandas as pd
from math import sqrt
from statistics import NormalDist
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SER = ["DEXUSEU","DEXUSUK","DEXJPUS","DEXUSAL","DEXUSNZ","DEXCAUS","DEXSZUS"]
PAIRS = ["EURUSD","GBPUSD","AUDUSD","NZDUSD","USDJPY","USDCAD","USDCHF","EURJPY","GBPJPY","EURGBP"]
LBS = [21,63,252]; ANN = 252; PURGE = 21

def fetch(offline):
    out = {}; hashes = {}
    for s in SER:
        p = os.path.join(D, s + ".csv")
        if not (offline or os.path.exists(p)):
            url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + s
            open(p, "wb").write(urllib.request.urlopen(url, timeout=60).read())
        b = open(p, "rb").read(); hashes[s] = hashlib.sha256(b).hexdigest()
        df = pd.read_csv(io.BytesIO(b), index_col=0, parse_dates=True)
        out[s] = pd.to_numeric(df.iloc[:, 0], errors="coerce")
    return pd.DataFrame(out), hashes

def build_prices(r):
    p = pd.DataFrame(index=r.index)
    p["EURUSD"] = r.DEXUSEU; p["GBPUSD"] = r.DEXUSUK; p["AUDUSD"] = r.DEXUSAL; p["NZDUSD"] = r.DEXUSNZ
    p["USDJPY"] = r.DEXJPUS; p["USDCAD"] = r.DEXCAUS; p["USDCHF"] = r.DEXSZUS
    p["EURJPY"] = p.EURUSD * p.USDJPY; p["GBPJPY"] = p.GBPUSD * p.USDJPY; p["EURGBP"] = p.EURUSD / p.GBPUSD
    return p.dropna()[PAIRS]

def positions(p, kind, L):
    """pos[t] uses data <= t only. Returns DataFrame of weights."""
    lr = np.log(p).diff()
    mom = np.log(p) - np.log(p.shift(L))
    n = p.shape[1]
    if kind == "TSM":
        w = np.sign(mom) / n
    elif kind == "XSM":
        rk = mom.rank(axis=1, ascending=False)
        w = ((rk <= 3).astype(float) - (rk > n - 3).astype(float)) / 6.0
        w = w.where(mom.notna())
    else:
        vol = lr.rolling(60).std() * sqrt(ANN)
        lev = (0.10 / vol).clip(upper=3)
        w = np.sign(mom) * lev / n
    return w

def strat_returns(p, w, cost_bp):
    ret = p.pct_change()
    gross = (w.shift(0) * ret.shift(-1)).sum(axis=1, min_count=1)  # pos at t earns t->t+1
    turn = w.diff().abs().sum(axis=1).fillna(0)
    net = gross - turn * cost_bp / 1e4
    return gross, net

def sharpe(x):
    x = x.dropna(); return float(x.mean() / x.std() * sqrt(ANN)) if len(x) > 2 and x.std() > 0 else float("nan")
def maxdd(x):
    c = (1 + x.fillna(0)).cumprod(); return float((c / c.cummax() - 1).min())
def tot(x): return float((1 + x.fillna(0)).prod() - 1)

def boot_sharpe_diff(a, b, B=2000, blk=21, seed=7):
    rng = np.random.default_rng(seed); n = len(a); av, bv = a.values, b.values
    nb = int(np.ceil(n / blk)); d = []
    for _ in range(B):
        st = rng.integers(0, n - blk, nb); idx = (st[:, None] + np.arange(blk)).ravel()[:n]
        x, y = av[idx], bv[idx]
        d.append(x.mean() / x.std() * sqrt(ANN) - y.mean() / y.std() * sqrt(ANN))
    return [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]

def dsr(x, trial_sr_daily, N):
    nd = NormalDist(); x = x.dropna(); T = len(x)
    sr = x.mean() / x.std(); sk = float(((x - x.mean()) ** 3).mean() / x.std() ** 3)
    ku = float(((x - x.mean()) ** 4).mean() / x.std() ** 4)
    g = 0.5772156649
    sr0 = np.std(trial_sr_daily) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * np.e)))
    z = (sr - sr0) * sqrt(T - 1) / sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(nd.cdf(z))

def main():
    offline = "--offline" in sys.argv
    raw, hashes = fetch(offline); p = build_prices(raw)
    print("window", p.index[0].date(), p.index[-1].date(), "rows", len(p))
    variants = [(k, L) for k in ("TSM", "XSM", "VT") for L in LBS]; N = len(variants)
    ew = p.pct_change().mean(axis=1)  # daily-rebalanced EW long base, spot only
    eur = p.EURUSD.pct_change()
    W = {v: positions(p, *v) for v in variants}
    R = {c: {v: strat_returns(p, W[v], c) for v in variants} for c in (2, 4, 10)}
    # costs: 2bp base, 4bp = 2x, 10bp?? -> protocol: 2bp/side; 2x=4bp; 5bp stress => use 2,4,5
    R = {c: {v: strat_returns(p, W[v], c) for v in variants} for c in (2, 4, 5)}
    idx = p.index; test0 = idx.searchsorted(pd.Timestamp("2010-01-01"))
    edges = np.linspace(test0, len(idx), 6).astype(int); folds = []
    chosen = {c: [] for c in (2, 4, 5)}; chosen_g = []; chosen_names = []
    for f in range(5):
        a, b = edges[f], edges[f + 1]
        tr = slice(300, a - PURGE)
        sc = {v: sharpe(R[2][v][1].iloc[tr]) for v in variants}
        best = max(sc, key=lambda v: -9 if np.isnan(sc[v]) else sc[v])  # train-only selection
        te = slice(a + PURGE, b)  # embargo at start of test
        for c in (2, 4, 5): chosen[c].append(R[c][best][1].iloc[te])
        chosen_g.append(R[2][best][0].iloc[te]); chosen_names.append(best)
        s2 = R[2][best][1].iloc[te]; e = ew.iloc[te]
        folds.append(dict(fold=f, test=[str(idx[a + PURGE].date()), str(idx[b - 1].date())], chosen="%s_%d" % best,
                          train_sharpe=sc[best], net_ret=tot(s2), ew_ret=tot(e), excess=tot(s2) - tot(e),
                          sharpe=sharpe(s2), ew_sharpe=sharpe(e)))
    cat = {c: pd.concat(chosen[c]) for c in chosen}; catg = pd.concat(chosen_g)
    s = cat[2]; e = ew.loc[s.index]; ci = boot_sharpe_diff(s.fillna(0), e.fillna(0))
    trial_sr = [R[2][v][1].loc[s.index].mean() / R[2][v][1].loc[s.index].std() for v in variants]
    pos_folds = sum(1 for f in folds if f["excess"] > 0)
    avg_turn = float(np.mean([W[v].diff().abs().sum(axis=1).mean() for v in variants]))
    out = dict(window=[str(p.index[0].date()), str(p.index[-1].date())], oos=[str(s.index[0].date()), str(s.index[-1].date())],
        N=N, bonferroni_alpha=0.05 / N, data_sha256=hashes, folds=folds,
        strategy=dict(gross_sharpe=sharpe(catg), net_sharpe=sharpe(s), net_ret=tot(s), net_maxdd=maxdd(s), gross_ret=tot(catg),
                      net_sharpe_2x=sharpe(cat[4]), net_ret_2x=tot(cat[4]), net_sharpe_5bp=sharpe(cat[5]), net_ret_5bp=tot(cat[5])),
        benchmark_EW=dict(sharpe=sharpe(e), ret=tot(e), maxdd=maxdd(e)),
        benchmark_EURUSD=dict(sharpe=sharpe(eur.loc[s.index]), ret=tot(eur.loc[s.index]), maxdd=maxdd(eur.loc[s.index])),
        cash=dict(sharpe=0.0, ret=0.0, maxdd=0.0),
        sharpe_diff_ci95=ci, DSR_prob=dsr(s.fillna(0), trial_sr, N),
        independent_decisions_approx=int(len(s) / 21),
        every_variant_full_sample=[dict(v="%s_%d" % v, gross_sharpe=sharpe(R[2][v][0]), net_sharpe=sharpe(R[2][v][1]),
                  net_ret=tot(R[2][v][1]), net_sharpe_2x=sharpe(R[4][v][1]), net_sharpe_5bp=sharpe(R[5][v][1]),
                  oos_window_net_sharpe=sharpe(R[2][v][1].loc[s.index]), mean_daily_turnover=float(W[v].diff().abs().sum(axis=1).mean()))
                  for v in variants])
    st = out["strategy"]
    checks = dict(sharpe_ci_gt0=ci[0] > 0, ret_ge_ew=st["net_ret"] >= out["benchmark_EW"]["ret"],
        dd_ok=st["net_maxdd"] >= out["benchmark_EW"]["maxdd"] - 0.05, survives_2x=(st["net_sharpe_2x"] > out["benchmark_EW"]["sharpe"] and st["net_ret_2x"] >= out["benchmark_EW"]["ret"]),
        folds_ge3=pos_folds >= 3, decisions_ge100=out["independent_decisions_approx"] >= 100)
    out["checks"] = checks; out["verdict"] = "PASS" if all(checks.values()) else "NO-IMPROVEMENT"
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.json"), "w"), indent=1, default=float)
    print(json.dumps({k: out[k] for k in ("oos","strategy","benchmark_EW","benchmark_EURUSD","sharpe_diff_ci95","DSR_prob","checks","verdict")}, indent=1, default=float))
    for f in folds: print(f)
    for v in out["every_variant_full_sample"]: print(v)

if __name__ == "__main__": main()
