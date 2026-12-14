"""R6-03 mutual-fund rank persistence (SURVIVORSHIP-BIASED universe). python run.py [--offline]  (local files only)."""
import sys, os, json, glob, hashlib, argparse, math
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "equity_etf", "round3"))
import lowvol_lib as L
ZPROG = 3.7270; PY = 12; COST = 5e-4; MIN_ELIG = 10; MIN_MONTHS = 60
VARIANTS = [("ret", 12), ("sharpe", 12), ("ret", 36), ("sharpe", 36), ("ret", 6), ("sharpe", 6)]
VN = [f"{k}_{l}" for k, l in VARIANTS]
sharpe = L.mk_sharpe(PY)
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()

def load():
    nav = {}; dq = []; sh = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data_funds", "*.csv"))):
        t = os.path.basename(f)[:-4]; d = pd.read_csv(f); d.index = pd.to_datetime(d.ts, unit="s").dt.normalize()
        d = d[~d.index.duplicated(keep="last")].sort_index(); s = d["adjclose"].dropna(); s = s[s > 0]
        m = s.groupby(s.index.to_period("M")).last(); m.index = m.index.to_timestamp("M")
        gaps = int((m.index.to_period("M").to_series().diff().dropna().apply(lambda x: x.n) > 1).sum())
        dq.append(dict(ticker=t, start=str(s.index[0].date()), end=str(s.index[-1].date()), months=len(m), gaps=gaps, years=round(len(m) / 12, 1)))
        sh[t] = sha(f); nav[t] = m
    return nav, dq, sh

def monthly_cash(idx):
    dly = pd.bdate_range("1989-12-01", "2026-12-31"); c = L.cash_returns(dly, 252)
    m = (1 + c).groupby(dly.to_period("M")).prod() - 1; m.index = m.index.to_timestamp("M"); return m.reindex(idx).fillna(0.0)

def scores(Rm, kind, Lb):
    """score at row m uses r_{m-Lb}..r_{m-1} only (latest month m skipped); needs full Lb months of data"""
    past = Rm.shift(1)
    if kind == "ret": sc = (1 + past).rolling(Lb, min_periods=Lb).apply(np.prod, raw=True) - 1
    else:
        mu = past.rolling(Lb, min_periods=Lb).mean(); sd = past.rolling(Lb, min_periods=Lb).std(); sc = mu / sd.replace(0, np.nan)
    return sc

def weights_from_scores(sc):
    W = pd.DataFrame(0.0, index=sc.index, columns=sc.columns); cash = pd.Series(0.0, index=sc.index)
    for t in sc.index:
        s = sc.loc[t].dropna()
        if len(s) < MIN_ELIG: cash[t] = 1.0; continue
        k = int(math.ceil(len(s) / 5)); top = s.rank(method="first", ascending=False) <= k
        W.loc[t, top[top].index] = 1.0 / k
    return W, cash

def sim(W, cashw, Rm, cashr, cost):
    """weight set at end of month m earns r_{m+1}. returns net monthly series (indexed by the holding month) and turnover"""
    idx = Rm.index; n = len(idx); out = np.zeros(n); turn = np.zeros(n); held = np.zeros(Rm.shape[1]); hc = 1.0
    Wv = W.values; Rv = Rm.fillna(0.0).values
    for j in range(1, n):
        tgt = Wv[j - 1]; tc = cashw.iloc[j - 1]
        to = np.abs(tgt - held).sum(); turn[j] = to
        g = float(tgt @ Rv[j]) + tc * cashr.iloc[j]; out[j] = g - to * cost
        v = 1 + g; held = tgt * (1 + Rv[j]) / v if v > 0 else np.zeros_like(tgt)
    return pd.Series(out, idx), pd.Series(turn, idx)

def ew_bench(Rm):
    avail = Rm.notna(); Wv = avail.astype(float); Wv = Wv.div(Wv.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    # weight chosen at m for month m+1 uses availability at m+1 only via having a return: funds with >=1 month history known at m
    known = Rm.notna().cumsum() >= 1
    known_next = known.shift(0)
    Wb = known.astype(float); Wb = Wb.div(Wb.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    return Wb, pd.Series(0.0, index=Rm.index)

def rank_ic(sc, Rm):
    ics = []; spr = []; idx = []
    for i in range(len(sc) - 1):
        s = sc.iloc[i]; r = Rm.iloc[i + 1]; ok = s.notna() & r.notna()
        if ok.sum() < MIN_ELIG: continue
        a = s[ok].rank(); b = r[ok].rank(); ics.append(float(np.corrcoef(a, b)[0, 1])); idx.append(Rm.index[i + 1])
        k = int(math.ceil(ok.sum() / 5)); o = s[ok].sort_values(); spr.append(float(r[ok][o.index[-k:]].mean() - r[ok][o.index[:k]].mean()))
    return pd.Series(ics, idx), pd.Series(spr, idx)
def tstat(x): x = np.asarray(x); return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0

def main():
    nav, dq, shas = load()
    keep = [d["ticker"] for d in dq if d["months"] >= MIN_MONTHS]; dropped = [d["ticker"] for d in dq if d["months"] < MIN_MONTHS]
    P = pd.DataFrame({t: nav[t] for t in keep}).sort_index(); P = P[P.index <= "2026-11-30"]  # drop the incomplete December 2026 month
    Rm = P.pct_change(fill_method=None); idx = Rm.index; cashr = monthly_cash(idx)
    SC = {f"{k}_{l}": scores(Rm, k, l) for k, l in VARIANTS}
    WS = {v: weights_from_scores(SC[v]) for v in VN}
    Wb, cb = ew_bench(Rm)
    out = {}; ics = {}
    first = min(SC[v].dropna(how="all").index[0] for v in VN)
    # sample starts when the 36m-variant (hardest) can trade: use common start where all variants have >= MIN_ELIG eligible funds
    start = max(SC[v].notna().sum(axis=1).ge(MIN_ELIG).idxmax() for v in VN)
    ix = idx[idx >= start]; n = len(ix); tr_end = int(0.35 * n); per = (n - tr_end) // 5
    fl = [(tr_end + k * per - 1, tr_end + k * per, n if k == 4 else tr_end + (k + 1) * per) for k in range(5)]
    res = {}
    for lab, mult in (("gross", 0.0), ("net", 1.0), ("net_2x", 2.0)):
        c = COST * mult; rets = {}; turns = {}
        for v in VN: rets[v], turns[v] = sim(WS[v][0], WS[v][1], Rm, cashr, c); rets[v] = rets[v].loc[ix]
        bm, bt = sim(Wb, cb, Rm, cashr, c); bm = bm.loc[ix]
        folds = []; S = []; M = []; sel = []
        for k, (t1, a, b) in enumerate(fl):
            tr = ix[:t1]; te = ix[a:b]; shv = {v: sharpe(rets[v].loc[tr]) for v in VN}; best = max(shv, key=shv.get)
            s = rets[best].loc[te]; m = bm.loc[te]; S.append(s); M.append(m); sel.append((best, te))
            folds.append(dict(fold=k + 1, test=[str(te[0].date()), str(te[-1].date())], selected=best, test_sharpe=sharpe(s), ew_sharpe=sharpe(m), excess_return=L.total(s) - L.total(m)))
        S = pd.concat(S); M = pd.concat(M); bt_ = L.boot(S.values, M.values, sharpe, block=6)
        tv = pd.concat([turns[b].loc[te] for b, te in sel])
        res[lab] = dict(folds=folds, sel=dict(sharpe=sharpe(S), total_return=L.total(S), maxdd=L.maxdd(S), turnover_per_year=float(tv.sum() / (len(S) / PY))),
                        ew=dict(sharpe=sharpe(M), total_return=L.total(M), maxdd=L.maxdd(M)), boot=bt_, folds_positive=int(sum(f["excess_return"] > 0 for f in folds)),
                        variants={v: dict(sharpe=sharpe(rets[v].loc[M.index]), total_return=L.total(rets[v].loc[M.index]), maxdd=L.maxdd(rets[v].loc[M.index]),
                                          diff_vs_ew=sharpe(rets[v].loc[M.index]) - sharpe(M)) for v in VN}, oos_months=len(S))
        if lab == "net": oos_idx = M.index; sel_net = sel
    # rank IC on full sample and OOS
    ic_tab = {}
    for v in VN:
        ic, spr = rank_ic(SC[v], Rm); ic = ic[ic.index >= start]; spr = spr[spr.index >= start]
        ic_tab[v] = dict(mean_ic=float(ic.mean()), t=tstat(ic), n=len(ic), spread_top_minus_bottom_monthly=float(spr.mean()), spread_t=tstat(spr), spread_ann=float(spr.mean() * 12))
    ico = []; spo = []
    for b, te in sel_net:
        ic, spr = rank_ic(SC[b], Rm); ico.append(ic.reindex(te).dropna()); spo.append(spr.reindex(te).dropna())
    ico = pd.concat(ico); spo = pd.concat(spo)
    oos_ic = dict(mean_ic=float(ico.mean()), t=tstat(ico), n=len(ico), spread_monthly=float(spo.mean()), spread_t=tstat(spo))
    n1, n2 = res["net"], res["net_2x"]
    ci_lo = n1["boot"]["ci95"][0]
    kill = dict(diff_lt_0p10=n1["boot"]["diff"] < 0.10, ci_lower_le_0=ci_lo <= 0, folds_lt_3=n1["folds_positive"] < 3)
    bar = not any(kill.values()) and n2["boot"]["diff"] > 0
    label = "SURVIVORSHIP-BIASED (clears protocol bar; NOT evidence, never PASS)" if bar else "NO-IMPROVEMENT (informative null; survivors-only universe)"
    yrs = [d["years"] for d in dq]
    summ = dict(files=len(dq), kept=len(keep), dropped_lt5y=dropped, hist_years_min=min(yrs), hist_years_median=float(np.median(yrs)), hist_years_max=max(yrs),
                funds_with_gaps=int(sum(d["gaps"] > 0 for d in dq)), starts_1990=int(sum(d["start"].startswith("1990") for d in dq)),
                note="category/style/family metadata not in files; not computable. Suffix X (mutual fund share class) share: %.2f" % (sum(d["ticker"].endswith("X") for d in dq) / len(dq)),
                eligible_funds_at_sample_start=int(SC["ret_12"].loc[start].notna().sum()), eligible_funds_last=int(SC["ret_12"].iloc[-1].notna().sum()))
    r = dict(study="R6-03", N_trials=6, program_N=258, z_bonferroni=ZPROG, label=label, kill=kill, sample=[str(ix[0].date()), str(ix[-1].date())], months=n,
             fold_embargo_months=1, cost_assumption="5bp/side on turnover (1x), 10bp (2x), applied to strategy and EW alike; no loads modelled; adjclose is net of expense ratios",
             data_quality=summ, per_fund=dq, sha256_files=shas, dtb3_sha256=sha(os.path.join(ROOT, "data_fred", "DTB3.csv")), result=res, rank_ic_by_variant=ic_tab, rank_ic_oos_selected=oos_ic)
    json.dump(r, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=str)
    print("DATA QUALITY", {k: v for k, v in summ.items()}); print("sample", r["sample"], "months", n)
    for lab in ("gross", "net", "net_2x"):
        x = res[lab]; print(lab, "sel sharpe %.3f ret %.3f dd %.3f turn/yr %.2f | EW sharpe %.3f ret %.3f dd %.3f | diff %.3f CI %s se %.3f z %.2f | folds+ %d" % (
            x["sel"]["sharpe"], x["sel"]["total_return"], x["sel"]["maxdd"], x["sel"]["turnover_per_year"], x["ew"]["sharpe"], x["ew"]["total_return"], x["ew"]["maxdd"],
            x["boot"]["diff"], [round(q, 3) for q in x["boot"]["ci95"]], x["boot"]["se"], x["boot"]["z"], x["folds_positive"]))
    for f in n1["folds"]: print("fold", f["fold"], f["test"], f["selected"], "excess %.3f" % f["excess_return"])
    for v in VN: print(v, "sharpe %.3f diff_vs_EW %.3f | IC %.4f t %.2f | spread/mo %.4f t %.2f" % (n1["variants"][v]["sharpe"], n1["variants"][v]["diff_vs_ew"], ic_tab[v]["mean_ic"], ic_tab[v]["t"], ic_tab[v]["spread_top_minus_bottom_monthly"], ic_tab[v]["spread_t"]))
    print("OOS selected IC", oos_ic); print("kill", kill); print("LABEL", label)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.parse_args(); main()
