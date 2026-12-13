import sys, os, io, json, hashlib, urllib.request
import numpy as np, pandas as pd
from math import sqrt
from statistics import NormalDist

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
SPOT_D = os.path.join(HERE, "..", "data")
ANN = 252; PURGE = 21; TAG = ""
CCY = ["EUR", "GBP", "AUD", "NZD", "JPY", "CAD", "CHF"]
SPOT = dict(EUR=("DEXUSEU", False), GBP=("DEXUSUK", False), AUD=("DEXUSAL", False), NZD=("DEXUSNZ", False),
            JPY=("DEXJPUS", True), CAD=("DEXCAUS", True), CHF=("DEXSZUS", True))  # (series, inverted quote)
RATE_ID = {c: "IR3TIB01%sM156N" % k for c, k in dict(USD="US", EUR="EZ", GBP="GB", JPY="JP", AUD="AU", NZD="NZ",
           CAD="CA", CHF="CH").items()}
END = pd.Timestamp("2026-02-27")  # EZ/GB rate series end 2026-01 (+2m lag): no stale ffill beyond
START = pd.Timestamp("2002-07-01")  # JPY rate starts 2002-04 (+2m lag)

def _read(path, url, offline):
    if not os.path.exists(path):
        if offline: raise SystemExit("missing cache " + path)
        open(path, "wb").write(urllib.request.urlopen(url, timeout=60).read())
    b = open(path, "rb").read()
    df = pd.read_csv(io.BytesIO(b), index_col=0, parse_dates=True)
    return pd.to_numeric(df.iloc[:, 0], errors="coerce"), hashlib.sha256(b).hexdigest()

def load(offline):
    h = {}; spot = {}; rates = {}
    for c, (s, inv) in SPOT.items():
        spot[s], h[s] = _read(os.path.join(SPOT_D, s + ".csv"), "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + s, offline)
    for c, s in RATE_ID.items():
        rates[c], h[s] = _read(os.path.join(D, s + ".csv"), "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + s, offline)
    return spot, rates, h

def fx_value(spot):
    """USD value of one unit of each foreign ccy. Inverted quotes (foreign per USD) -> 1/q."""
    V = pd.DataFrame({c: (1.0 / spot[s] if inv else spot[s]) for c, (s, inv) in SPOT.items()})
    return V.dropna()

def rates_daily(rates, idx, lag_months=2):
    """Annual % rate usable at each date. Value stamped month m (m-01) usable from first day of month m+lag_months."""
    out = {}
    for c, s in rates.items():
        s = s.dropna().copy()
        s.index = s.index + pd.DateOffset(months=lag_months)
        out[c] = s.reindex(s.index.union(idx)).ffill().reindex(idx)
    return pd.DataFrame(out)

def excess_returns(V, R):
    """Daily excess return (over USD cash) of a LONG position in each foreign ccy:
    spot_ret + (r_foreign - r_USD)/100/252. Short = negative of this."""
    diff = R[CCY].sub(R["USD"], axis=0)
    return V.pct_change() + diff / 100.0 / ANN, diff

def rebal_mask(idx):
    s = pd.Series(idx, index=idx)
    return (s.groupby([idx.year, idx.month]).transform("max") == s).values  # last trading day of each month

def at_rebal(w, idx):
    return w.where(pd.Series(rebal_mask(idx), index=idx), np.nan).ffill().fillna(0.0)

def w_carry(diff, k):
    rk = diff.rank(axis=1, ascending=False)
    n = diff.shape[1]
    w = ((rk <= k).astype(float) - (rk > n - k).astype(float)) / (2.0 * k)
    return w.where(diff.notna().all(axis=1), 0.0)

def run_w(w, X, bp):
    wd = w.shift(1).fillna(0.0)  # decided at close t, earns from t+1 close
    gross = (wd * X).sum(axis=1)
    turn = wd.diff().abs().sum(axis=1).fillna(0)
    return gross, gross - turn * bp / 1e4, turn

def make_weights(V, R, X, diff, variant):
    idx = V.index; kind, par = variant
    if kind == "CARRY_LS":
        return at_rebal(w_carry(diff, par), idx)
    if kind == "CARRY_TF":
        w0 = w_carry(diff, 3); tr = np.log(V) - np.log(V.shift(par))
        w = w0.where(~((np.sign(tr) * np.sign(w0)) < 0), 0.0)
        return at_rebal(w.where(tr.notna(), 0.0), idx)
    if kind == "CARRY_VS":
        w0 = at_rebal(w_carry(diff, 3), idx)
        r0 = (w0.shift(1).fillna(0.0) * X).sum(axis=1)
        vol = r0.rolling(60).std() * sqrt(ANN)
        sc = (par / vol).clip(upper=3.0)
        return at_rebal(w_carry(diff, 3).mul(sc, axis=0).where(sc.notna(), 0.0), idx)
    if kind == "LONG_EW_POS":
        return at_rebal((diff > par).astype(float) / len(CCY), idx)
    if kind == "TILT_EW":
        z = diff.sub(diff.mean(axis=1), axis=0).div(diff.std(axis=1), axis=0)
        w = (1 + par * z).clip(lower=0)
        w = w.div(w.sum(axis=1), axis=0)
        return at_rebal(w.where(diff.notna().all(axis=1), 0.0), idx)
    raise ValueError(kind)

VARIANTS = [("CARRY_LS", 2), ("CARRY_LS", 3), ("CARRY_TF", 42), ("CARRY_TF", 63), ("CARRY_TF", 126),
            ("CARRY_VS", 0.05), ("CARRY_VS", 0.10), ("LONG_EW_POS", 0.0), ("LONG_EW_POS", 1.0),
            ("TILT_EW", 0.25), ("TILT_EW", 0.5)]

def bench_weights(V):
    return at_rebal(pd.DataFrame(1.0 / len(CCY), index=V.index, columns=CCY), V.index)

def prepare(spot, rates):
    V = fx_value(spot); V = V.loc[(V.index >= START - pd.Timedelta(days=400)) & (V.index <= END)]
    R = rates_daily(rates, V.index)
    X, diff = excess_returns(V, R)
    ok = diff.notna().all(axis=1) & X.notna().all(axis=1)
    first = ok.idxmax()
    sl = V.index >= max(first, START)
    return V.loc[sl], R.loc[sl], X.loc[sl], diff.loc[sl]

# ---------- stats ----------
def sharpe(x):
    x = x.dropna(); return float(x.mean() / x.std() * sqrt(ANN)) if len(x) > 2 and x.std() > 0 else float("nan")
def tot(x): return float((1 + x.fillna(0)).prod() - 1)
def maxdd(x):
    c = (1 + x.fillna(0)).cumprod(); return float((c / c.cummax() - 1).min())
def worst20(x):
    return float(((1 + x.fillna(0)).rolling(20).apply(np.prod, raw=True) - 1).min())
def shape(x):
    x = x.dropna(); return dict(skew=float(x.skew()), ex_kurt=float(x.kurt()), worst20d=worst20(x), maxdd=maxdd(x),
                                 worst_calendar_year=float(min(tot(g) for _, g in x.groupby(x.index.year))))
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
    ku = float(((x - x.mean()) ** 4).mean() / x.std() ** 4); g = 0.5772156649
    sr0 = np.std(trial_sr_daily) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * np.e)))
    z = (sr - sr0) * sqrt(T - 1) / sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(nd.cdf(z))

def name(v): return "%s_%s" % v

def main():
    offline = "--offline" in sys.argv
    spot, rates, hashes = load(offline)
    V, R, X, diff = prepare(spot, rates); idx = V.index
    print("window", idx[0].date(), idx[-1].date(), "rows", len(idx))
    last_obs = {c: str(rates[c].dropna().index[-1].date()) for c in rates}
    N = len(VARIANTS)
    W = {v: make_weights(V, R, X, diff, v) for v in VARIANTS}
    RES = {c: {v: run_w(W[v], X, c) for v in VARIANTS} for c in (2, 4, 5)}
    BW = bench_weights(V)
    BEN = {c: run_w(BW, X, c) for c in (2, 4, 5)}
    ew = BEN[2][1]
    ew_spot = (BW.shift(1).fillna(0) * V.pct_change()).sum(axis=1)
    test0 = idx.searchsorted(pd.Timestamp("2010-01-01"))
    edges = np.linspace(test0, len(idx), 6).astype(int)
    chosen = {c: [] for c in (2, 4, 5)}; chosen_g = []; chosen_to = []; folds = []
    for f in range(5):
        a, b = edges[f], edges[f + 1]
        tr = slice(260, a - PURGE)
        sc = {v: sharpe(RES[2][v][1].iloc[tr]) for v in VARIANTS}
        best = max(sc, key=lambda v: -9 if np.isnan(sc[v]) else sc[v])
        te = slice(a + PURGE, b)
        for c in (2, 4, 5): chosen[c].append(RES[c][best][1].iloc[te])
        chosen_g.append(RES[2][best][0].iloc[te]); chosen_to.append(RES[2][best][2].iloc[te])
        s2 = RES[2][best][1].iloc[te]; e = ew.iloc[te]
        folds.append(dict(fold=f, test=[str(idx[a + PURGE].date()), str(idx[b - 1].date())], chosen=name(best),
                          train_sharpe=sc[best], net_ret=tot(s2), ew_ret=tot(e), excess=tot(s2) - tot(e),
                          sharpe=sharpe(s2), ew_sharpe=sharpe(e)))
    cat = {c: pd.concat(chosen[c]) for c in chosen}; catg = pd.concat(chosen_g)
    s = cat[2]; e = ew.loc[s.index]
    ci = boot_sharpe_diff(s.fillna(0), e.fillna(0))
    tsr = [RES[2][v][1].loc[s.index].mean() / RES[2][v][1].loc[s.index].std() for v in VARIANTS]
    pos_folds = sum(1 for f in folds if f["excess"] > 0)
    e2 = BEN[4][1].loc[s.index]
    out = dict(window=[str(idx[0].date()), str(idx[-1].date())], oos=[str(s.index[0].date()), str(s.index[-1].date())],
        N=N, bonferroni_alpha=0.05 / N, data_sha256=hashes, rate_last_obs=last_obs,
        rate_series=RATE_ID, rate_lag_months=2, sign_convention="long foreign: spot_ret + (r_f - r_usd)/100/252; excess over USD cash",
        folds=folds,
        strategy=dict(gross_sharpe=sharpe(catg), net_sharpe=sharpe(s), net_ret=tot(s), gross_ret=tot(catg), **shape(s),
                      net_sharpe_2x=sharpe(cat[4]), net_ret_2x=tot(cat[4]), net_sharpe_5bp=sharpe(cat[5]), net_ret_5bp=tot(cat[5]),
                      mean_daily_turnover=float(pd.concat(chosen_to).mean())),
        benchmark_EW_with_carry=dict(sharpe=sharpe(e), ret=tot(e), **shape(e), sharpe_2x=sharpe(e2), ret_2x=tot(e2)),
        benchmark_EW_spot_only=dict(sharpe=sharpe(ew_spot.loc[s.index]), ret=tot(ew_spot.loc[s.index]), maxdd=maxdd(ew_spot.loc[s.index])),
        cash_excess=dict(sharpe=0.0, ret=0.0, maxdd=0.0),
        sharpe_diff_ci95=ci, DSR_prob=dsr(s.fillna(0), tsr, N),
        independent_decisions_approx=int(len(s) / 21), positive_folds=pos_folds,
        every_variant=[])
    for v in VARIANTS:
        n2 = RES[2][v][1]; o = n2.loc[s.index]
        out["every_variant"].append(dict(v=name(v), full_gross_sharpe=sharpe(RES[2][v][0]), full_net_sharpe=sharpe(n2),
            full_net_ret=tot(n2), full_shape=shape(n2.iloc[260:]), net_sharpe_2x_full=sharpe(RES[4][v][1]),
            oos_net_sharpe=sharpe(o), oos_net_ret=tot(o), oos_shape=shape(o),
            sep_dec_2008_net_ret=tot(n2.loc["2008-09-01":"2008-12-31"]), mar_2020_net_ret=tot(n2.loc["2020-02-15":"2020-03-31"]),
            mean_daily_turnover=float(RES[2][v][2].mean())))
    out["benchmark_EW_full_sample"] = dict(sharpe=sharpe(ew), ret=tot(ew), **shape(ew.iloc[260:]))
    st = out["strategy"]; bm = out["benchmark_EW_with_carry"]
    out["checks"] = dict(sharpe_ci_gt0=ci[0] > 0, ret_ge_ew=st["net_ret"] >= bm["ret"],
        dd_ok=st["maxdd"] >= bm["maxdd"] - 0.05,
        survives_2x=(st["net_sharpe_2x"] > bm["sharpe_2x"] and st["net_ret_2x"] >= bm["ret_2x"]),
        folds_ge3=pos_folds >= 3, decisions_ge100=out["independent_decisions_approx"] >= 100)
    out["verdict"] = "PASS" if all(out["checks"].values()) else "NO-IMPROVEMENT"
    json.dump(out, open(os.path.join(HERE, "results%s.json" % TAG), "w"), indent=1, default=float)
    print(json.dumps({k: out[k] for k in ("oos", "strategy", "benchmark_EW_with_carry", "benchmark_EW_spot_only",
          "sharpe_diff_ci95", "DSR_prob", "positive_folds", "checks", "verdict")}, indent=1, default=float))
    for f in folds: print(f)
    for v in out["every_variant"]:
        print(v["v"], "fullNetSh %.2f oosNetSh %.2f oosRet %.3f oosDD %.3f w20 %.3f skew %.2f 2008 %.3f 2020 %.3f to %.4f" % (
            v["full_net_sharpe"], v["oos_net_sharpe"], v["oos_net_ret"], v["oos_shape"]["maxdd"], v["oos_shape"]["worst20d"],
            v["oos_shape"]["skew"], v["sep_dec_2008_net_ret"], v["mar_2020_net_ret"], v["mean_daily_turnover"]))

if __name__ == "__main__": main()
