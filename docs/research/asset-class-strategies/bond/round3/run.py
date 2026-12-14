import sys, os, json, hashlib, importlib.util
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); BOND = os.path.dirname(HERE)
def _ld(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
r2 = _ld("r2", os.path.join(BOND, "round2", "run.py"))
COST = 0.0003; N = 6; ZBAR = 3.6735; TK = ["TIP", "IEF", "SHY"]
sharpe, ann_ret, maxdd, stats = r2.sharpe, r2.ann_ret, r2.maxdd, r2.stats

def load():
    px, meta = {}, {}
    for t in TK:
        p = os.path.join(BOND, f"{t}.csv"); d = pd.read_csv(p, parse_dates=["date"]).set_index("date")
        px[t] = d["adjclose"]; meta[t] = {"first": str(d.index[0].date()), "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()}
    return pd.DataFrame(px).dropna(), meta

def zscore(px, W):
    x = np.log(px["TIP"] / px["IEF"]); return (x - x.rolling(W).mean()) / x.rolling(W).std()

def weights(px, W, sign):
    z = zscore(px, W); w = pd.DataFrame(1 / 3, index=px.index, columns=px.columns)
    lo, hi = (z < -1), (z > 1)
    a, b = ("TIP", "IEF") if sign == "MR" else ("IEF", "TIP")
    for m, h in ((lo, a), (hi, b)):
        w.loc[m, :] = 0.0; w.loc[m, h] = 1.0
    return w

def variants():
    return {f"{s}_{W}": (lambda px, W=W, s=s: weights(px, W, s)) for W in (60, 126, 252) for s in ("MR", "MOM")}

def boot(a, b, B=2000, blk=21, seed=1):
    rng = np.random.default_rng(seed); n = len(a); a = a.values; b = b.values; nb = int(np.ceil(n / blk)); d = []
    for _ in range(B):
        st = rng.integers(0, n - blk + 1, nb); ix = (st[:, None] + np.arange(blk)).ravel()[:n]
        d.append(a[ix].mean() / a[ix].std() * np.sqrt(252) - b[ix].mean() / b[ix].std() * np.sqrt(252))
    d = np.array(d); return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5)), float(d.std())

def main():
    px, meta = load(); dates = px.index
    tb = r2.fred("DTB3", True)
    cash = r2.cash_ret(tb[0], dates); V = variants()
    P = {c: {k: r2.pnl(px, f(px), COST * c, cash) for k, f in V.items()} for c in (1, 2)}
    ewm = r2.ew_monthly(px, COST); ewd = px.pct_change().fillna(0).mean(axis=1)
    i0 = int(dates.searchsorted(dates[0] + pd.DateOffset(years=4))); edges = np.linspace(i0, len(dates), 6).astype(int)
    oos1, oos2, oosg, bm, bd, folds = [], [], [], [], [], []; allv = {k: [] for k in V}; sw = 0
    for f in range(5):
        a, b = edges[f], edges[f + 1]; sl = slice(a, b)
        tr = {k: sharpe(P[1][k][0].iloc[1:a - 21]) for k in V}; best = max(tr, key=tr.get)
        for k in V: allv[k].append(P[1][k][0].iloc[sl])
        n_, g, tn = (x.iloc[sl] for x in P[1][best]); n2 = P[2][best][0].iloc[sl]
        oos1.append(n_); oos2.append(n2); oosg.append(g); bm.append(ewm.iloc[sl]); bd.append(ewd.iloc[sl]); sw += int((tn > 1e-9).sum())
        fo = {"fold": f, "test": [str(dates[a].date()), str(dates[b - 1].date())], "selected": best, "net": stats(n_), "ew_monthly": stats(ewm.iloc[sl])}
        fo["excess_ann_ret"] = fo["net"]["ann_ret"] - fo["ew_monthly"]["ann_ret"]; fo["excess_sharpe"] = fo["net"]["sharpe"] - fo["ew_monthly"]["sharpe"]; folds.append(fo)
    c = pd.concat; S, G, S2, M, D = c(oos1), c(oosg), c(oos2), c(bm), c(bd)
    yrs = len(S) / 252; lo, hi, se = boot(S, M); lo2, hi2, se2 = boot(S2, M); loD, hiD, seD = boot(S, D)
    diff = sharpe(S) - sharpe(M); z = diff / se; pos = sum(f["excess_ann_ret"] > 0 for f in folds)
    oi = slice(edges[0], len(dates)); reg = {}
    for W in (60, 126, 252):
        zz = zscore(px, W).iloc[oi].dropna(); reg[W] = {"z<-1": float((zz < -1).mean()), "z>+1": float((zz > 1).mean())}
    side = {k: {"sharpe": sharpe(c(allv[k])), "diff_vs_ew": sharpe(c(allv[k])) - sharpe(M)} for k in V}
    bar = {"ci_excludes0": lo > 0, "ret_ge_ew": ann_ret(S) >= ann_ret(M), "maxdd_le_ew+5pp": maxdd(S) <= maxdd(M) + .05, "2x_survives": bool(sharpe(S2) > sharpe(M) and lo2 > 0), "folds>=3": bool(pos >= 3), "decisions>=100": sw >= 100}
    kill = diff < 0.10 or (5 - pos) >= 3
    verdict = "NO-IMPROVEMENT" if kill or not all(bar.values()) else ("PASS" if z >= ZBAR else "CANDIDATE-EXPLORATORY")
    res = {"verdict": verdict, "kill_fired": bool(kill), "N": N, "zbar": ZBAR, "data": meta, "window": [str(dates[0].date()), str(dates[-1].date())],
           "oos_window": [str(dates[edges[0]].date()), str(dates[-1].date())], "oos_years": yrs, "switches_total": sw, "switches_per_year": sw / yrs,
           "oos": {"net": stats(S), "gross": stats(G), "net_2x": stats(S2), "ew_monthly_cost_DECIDES": stats(M), "ew_daily_free": stats(D)},
           "sharpe_diff": diff, "ci95": [lo, hi], "se": se, "z": z, "diff_2x": sharpe(S2) - sharpe(M), "ci95_2x": [lo2, hi2],
           "diff_vs_daily_free": sharpe(S) - sharpe(D), "ci95_vs_daily_free": [loD, hiD], "folds_excess_pos": int(pos), "criteria": bar,
           "regime_freq_oos": reg, "variants_oos_side_table": side, "folds": folds}
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    print(json.dumps({k: v for k, v in res.items() if k not in ("data", "folds", "variants_oos_side_table")}, indent=1, default=float))
    for f in folds: print(f["fold"], f["test"], f["selected"], f"excessRet {f['excess_ann_ret']:+.4f} excessSharpe {f['excess_sharpe']:+.3f}")
    for k, v in side.items(): print(k, f"{v['sharpe']:.3f} diff {v['diff_vs_ew']:+.3f}")
if __name__ == "__main__": main()
