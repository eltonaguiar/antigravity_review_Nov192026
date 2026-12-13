import sys, os, json, hashlib, urllib.request
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = os.path.dirname(os.path.abspath(__file__))
TICK = ["SHY","IEF","TLT","AGG","LQD","HYG","TIP","MUB","EMB","BND"]
SAFE = ["SHY","IEF","TLT"]
COST = 0.0003

def fetch(t, offline):
    p = os.path.join(HERE, f"{t}.csv")
    if not os.path.exists(p):
        if offline: raise SystemExit(f"missing cache {p}")
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=0&period2=1797000000&interval=1d&events=div"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        j = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]
        ts = pd.to_datetime(j["timestamp"], unit="s").normalize()
        q = j["indicators"]
        df = pd.DataFrame({"date": ts, "close": q["quote"][0]["close"], "adjclose": q["adjclose"][0]["adjclose"]})
        df.dropna().drop_duplicates("date").to_csv(p, index=False)
    return pd.read_csv(p, parse_dates=["date"]).set_index("date")

def load(offline):
    px, meta = {}, {}
    for t in TICK:
        d = fetch(t, offline)
        px[t] = d["adjclose"]
        meta[t] = {"first": str(d.index[0].date()), "sha256": hashlib.sha256(open(os.path.join(HERE, f"{t}.csv"),"rb").read()).hexdigest()}
    px = pd.DataFrame(px).dropna()
    return px, meta

def sma(x, L): return x.rolling(L).mean()

def w_trend(px, L):
    idx = px / px.iloc[0]
    return (idx > sma(idx, L)).astype(float) / len(px.columns)

def w_xsmom(px, L, k):
    r = px / px.shift(L) - 1
    rank = r.rank(axis=1, ascending=False, method="first")
    w = ((rank <= k) & r.notna()).astype(float) / k
    keep = np.arange(len(px)) % 21 == 0
    w[~keep] = np.nan
    return w.ffill().fillna(0.0)

def ew_w(px): return pd.DataFrame(1.0/len(px.columns), index=px.index, columns=px.columns)

def w_voltgt(px, tgt):
    ew = px.pct_change().mean(axis=1)
    vol = ew.rolling(60).std() * np.sqrt(252)
    s = (tgt / vol).clip(upper=1.0).fillna(0.0)
    return ew_w(px).mul(s, axis=0)

def w_credit(px, L):
    ratio = px["HYG"] / px["IEF"]
    on = (ratio > sma(ratio, L))
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    safe = [c for c in SAFE]
    for c in px.columns: w[c] = np.where(on, 1/len(px.columns), 0.0)
    for c in safe: w[c] = np.where(on, 1/len(px.columns), 1/len(safe))
    w[~ratio.rolling(L).mean().notna()] = 0.0
    return w

def w_dd(px, thr):
    ew = (1 + px.pct_change().mean(axis=1).fillna(0)).cumprod()
    dd = (1 - ew / ew.cummax()).values
    e = np.ones(len(dd)); st = False
    for i, d in enumerate(dd):
        if not st and d > thr: st = True
        elif st and d < 0.01: st = False
        e[i] = 0.5 if st else 1.0
    return ew_w(px).mul(e, axis=0)

def variants():
    v = {}
    for L in (126, 210): v[f"TREND_{L}"] = lambda px, L=L: w_trend(px, L)
    for L in (63, 126, 252):
        for k in (3, 5): v[f"XSMOM_{L}_{k}"] = lambda px, L=L, k=k: w_xsmom(px, L, k)
    for t in (0.03, 0.05): v[f"VOLTGT_{t}"] = lambda px, t=t: w_voltgt(px, t)
    for L in (50, 100): v[f"CREDIT_{L}"] = lambda px, L=L: w_credit(px, L)
    for t in (0.03, 0.05): v[f"DDGUARD_{t}"] = lambda px, t=t: w_dd(px, t)
    return v

def pnl(px, w, cost):
    """w decided at close t, traded close t+1, earns ret t+2 -> shift(2)."""
    ret = px.pct_change().fillna(0)
    we = w.shift(2).fillna(0)
    turn = we.diff().abs().sum(axis=1).fillna(0)
    gross = (we * ret).sum(axis=1)
    return gross - turn * cost, gross, turn

def sharpe(r): return float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else 0.0
def ann_ret(r): return float((1 + r).prod() ** (252 / len(r)) - 1)
def maxdd(r):
    c = (1 + r).cumprod(); return float((1 - c / c.cummax()).max())
def stats(r): return {"sharpe": sharpe(r), "ann_ret": ann_ret(r), "maxdd": maxdd(r), "n": int(len(r))}

def boot(a, b, B=2000, blk=21, seed=1):
    rng = np.random.default_rng(seed); n = len(a); a = a.values; b = b.values
    nb = int(np.ceil(n / blk)); d = []
    for _ in range(B):
        st = rng.integers(0, n - blk + 1, nb)
        ix = (st[:, None] + np.arange(blk)).ravel()[:n]
        x, y = a[ix], b[ix]
        d.append(x.mean()/x.std()*np.sqrt(252) - y.mean()/y.std()*np.sqrt(252))
    return [float(np.percentile(d, q)) for q in (2.5, 97.5, 0.05/14*100/2, 100-0.05/14*100/2)]

def main():
    offline = "--offline" in sys.argv
    px, meta = load(offline)
    V = variants(); N = len(V)
    ew_r = px.pct_change().fillna(0).mean(axis=1)
    agg_r = px["AGG"].pct_change().fillna(0)
    P = {}
    for c in (1, 2):
        P[c] = {k: pnl(px, f(px), COST * c) for k, f in V.items()}
    dates = px.index
    first = dates[0] + pd.DateOffset(years=4)
    i0 = int(dates.searchsorted(first)); edges = np.linspace(i0, len(dates), 6).astype(int)
    folds = []; oos = {1: [], 2: []}; oosg = []; ew_oos = []; agg_oos = []; dec = 0
    allv = {k: [] for k in V}
    for f in range(5):
        a, b = edges[f], edges[f+1]; tr_end = a - 21
        tr = {k: sharpe(P[1][k][0].iloc[1:tr_end]) for k in V}
        best = max(tr, key=tr.get)
        sl = slice(a, b)
        fo = {"fold": f, "test_start": str(dates[a].date()), "test_end": str(dates[b-1].date()), "selected": best,
              "train_sharpe": tr[best], "variants_test": {}}
        for k in V:
            r = P[1][k][0].iloc[sl]; fo["variants_test"][k] = stats(r); allv[k].append(r)
        r1, g, tn = (x.iloc[sl] for x in P[1][best]); r2 = P[2][best][0].iloc[sl]
        oos[1].append(r1); oos[2].append(r2); oosg.append(g)
        dec += int((tn > 1e-9).sum())
        e = ew_r.iloc[sl]; ew_oos.append(e); agg_oos.append(agg_r.iloc[sl])
        fo["net"] = stats(r1); fo["gross"] = stats(g); fo["net_2x"] = stats(r2); fo["ew"] = stats(e)
        fo["excess_ann_ret"] = fo["net"]["ann_ret"] - fo["ew"]["ann_ret"]
        folds.append(fo)
    cat = lambda l: pd.concat(l)
    S, G, S2, E, A = cat(oos[1]), cat(oosg), cat(oos[2]), cat(ew_oos), cat(agg_oos)
    ci = boot(S, E); ci2 = boot(S2, E)
    # deflated Sharpe on OOS-window trial Sharpes (daily units)
    full = {k: sharpe(cat(allv[k])) for k in V}
    sr = np.array(list(full.values())) / np.sqrt(252); nd = NormalDist(); g_ = 0.5772
    sr0 = sr.std(ddof=1) * ((1-g_) * nd.inv_cdf(1-1/N) + g_ * nd.inv_cdf(1-1/(N*np.e)))
    T = len(S); sd = S.mean()/S.std()
    sk = float(S.skew()); ku = float(S.kurt()) + 3
    dsr = nd.cdf((sd - sr0) * np.sqrt(T-1) / np.sqrt(1 - sk*sd + (ku-1)/4*sd**2))
    ex_pos = sum(f["excess_ann_ret"] > 0 for f in folds)
    crit = {
      "sharpe_gt_ew_ci95_excludes0": ci[0] > 0,
      "net_return_ge_ew": ann_ret(S) >= ann_ret(E),
      "maxdd_le_ew_plus5pp": maxdd(S) <= maxdd(E) + 0.05,
      "survives_2x_cost": bool(sharpe(S2) > sharpe(E) and ci2[0] > 0),
      "excess_pos_in_ge3_folds": bool(ex_pos >= 3),
      "decisions_ge_100": dec >= 100}
    verdict = "PASS" if all(crit.values()) else "NO-IMPROVEMENT"
    res = {"verdict": verdict, "N": N, "bonferroni_alpha": 0.05/N, "window": [str(dates[0].date()), str(dates[-1].date())],
           "oos_window": [str(dates[edges[0]].date()), str(dates[-1].date())], "data": meta,
           "oos": {"net": stats(S), "gross": stats(G), "net_2x": stats(S2), "ew": stats(E), "agg": stats(A)},
           "sharpe_diff_ci95": ci[:2], "sharpe_diff_ci_bonf": ci[2:], "sharpe_diff_ci95_2x": ci2[:2],
           "deflated_sharpe_prob": dsr, "decisions": dec, "folds_excess_pos": int(ex_pos), "criteria": crit,
           "trial_oos_sharpe": full, "folds": folds}
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ("verdict","window","oos_window","oos","sharpe_diff_ci95","sharpe_diff_ci_bonf","sharpe_diff_ci95_2x","deflated_sharpe_prob","decisions","folds_excess_pos","criteria")}, indent=1, default=float))
    print({f["fold"]: (f["selected"], round(f["excess_ann_ret"], 4)) for f in folds})
    print({k: m["first"] for k, m in meta.items()})
    print({k: round(v, 2) for k, v in full.items()})

if __name__ == "__main__": main()
