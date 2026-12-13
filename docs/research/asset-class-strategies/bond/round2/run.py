import sys, os, json, hashlib, urllib.request, importlib.util
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = os.path.dirname(os.path.abspath(__file__))
BOND = os.path.dirname(HERE)
_s = importlib.util.spec_from_file_location("r1", os.path.join(BOND, "run.py"))
r1 = importlib.util.module_from_spec(_s); _s.loader.exec_module(r1)
COST = 0.0003
NTRIAL = 17

def fred(sid, offline):
    p = os.path.join(HERE, f"{sid}.csv")
    if not os.path.exists(p):
        if offline: raise SystemExit(f"missing cache {p}")
        err = None
        for _ in range(2):
            try:
                req = urllib.request.Request(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", headers={"User-Agent": "Mozilla/5.0"})
                open(p, "wb").write(urllib.request.urlopen(req, timeout=40).read()); err = None; break
            except Exception as e: err = e
        if err: raise SystemExit(f"FRED {sid} failed twice: {err}")
    s = pd.read_csv(p); s.columns = ["date", "v"]
    s["date"] = pd.to_datetime(s["date"]); s["v"] = pd.to_numeric(s["v"], errors="coerce")
    return s.set_index("date")["v"].dropna(), hashlib.sha256(open(p, "rb").read()).hexdigest()

def align_lag(raw, index):
    """Past-only: ffill raw onto trading days, then lag one business day."""
    u = raw.reindex(raw.index.union(index)).ffill().reindex(index)
    return u.shift(1)

def cash_ret(rate_pct, index):
    return (align_lag(rate_pct, index) / 100 / 252).fillna(0.0)

def pnl(px, w, cost, cash):
    ret = px.pct_change().fillna(0)
    we = w.shift(2).fillna(0)
    turn = we.diff().abs().sum(axis=1).fillna(0)
    gross = (we * ret).sum(axis=1) + (1 - we.sum(axis=1)) * cash
    return gross - turn * cost, gross, turn

def w_termspread(px, spread_lagged):
    on = (spread_lagged > 0).astype(float)
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    w["IEF"] = 0.5 * on; w["TLT"] = 0.5 * on
    return w

def w_credit_tb(px, L=100):
    ratio = px["HYG"] / px["IEF"]
    on = (ratio > ratio.rolling(L).mean()).astype(float)
    return r1.ew_w(px).mul(on, axis=0)

def w_mom63(px):
    return ((px / px.shift(63) - 1) > 0).astype(float) / len(px.columns)

def variants(spread):
    # spread: precomputed lagged term spread (past-only); weight fn re-aligns by index so truncation tests hold
    v = dict(r1.variants())
    v["TERMSPREAD"] = lambda px: w_termspread(px, spread.reindex(px.index))
    v["CREDIT_TB_100"] = lambda px: w_credit_tb(px, 100)
    v["TREND_EW_MOM63"] = lambda px: w_mom63(px)
    return v

def ew_monthly(px, cost, every=21):
    r = px.pct_change().fillna(0).values; n, k = r.shape
    tgt = np.full(k, 1.0 / k); h = tgt.copy(); out = np.zeros(n)
    for i in range(n):
        c = 0.0
        if i % every == 0:
            c = np.abs(tgt - h).sum() * cost if i > 0 else tgt.sum() * cost
            h = tgt.copy()
        g = (h * r[i]).sum(); out[i] = g - c
        h = h * (1 + r[i]); h = h / h.sum()
    return pd.Series(out, index=px.index)

def boot(a, b, B=2000, blk=21, seed=1):
    rng = np.random.default_rng(seed); n = len(a); a = a.values; b = b.values
    nb = int(np.ceil(n / blk)); d = []
    for _ in range(B):
        st = rng.integers(0, n - blk + 1, nb)
        ix = (st[:, None] + np.arange(blk)).ravel()[:n]
        x, y = a[ix], b[ix]
        d.append(x.mean()/x.std()*np.sqrt(252) - y.mean()/y.std()*np.sqrt(252))
    al = 0.05 / NTRIAL * 100 / 2
    return [float(np.percentile(d, q)) for q in (2.5, 97.5, al, 100 - al)]

sharpe, ann_ret, maxdd, stats = r1.sharpe, r1.ann_ret, r1.maxdd, r1.stats

def main():
    offline = "--offline" in sys.argv
    px, meta = r1.load(offline)
    src = {}
    try: tb, h = fred("DTB3", offline); src["DTB3"] = h
    except SystemExit as e:
        print("DTB3 failed, trying fallback DGS3MO:", e); tb, h = fred("DGS3MO", offline); src["DGS3MO"] = h
    t10, h = fred("DGS10", offline); src["DGS10"] = h
    dates = px.index
    cash = cash_ret(tb, dates)
    spread = align_lag(t10, dates) - align_lag(tb, dates)
    V = variants(spread); N = len(V); assert N == NTRIAL
    names14 = list(r1.variants().keys())
    zero = pd.Series(0.0, index=dates)
    P = {(c, cs): {k: pnl(px, f(px), COST * c, cash if cs == "tb" else zero) for k, f in V.items()} for c in (1, 2) for cs in ("tb", "zero")}
    ewm = ew_monthly(px, COST); ewd = px.pct_change().fillna(0).mean(axis=1); agg = px["AGG"].pct_change().fillna(0)
    i0 = int(dates.searchsorted(dates[0] + pd.DateOffset(years=4)))
    edges = np.linspace(i0, len(dates), 6).astype(int)
    folds = []; oos1, oos2, oosg, bm, bd, ag = [], [], [], [], [], []; dec = 0; allv = {k: [] for k in V}
    for f in range(5):
        a, b = edges[f], edges[f+1]; sl = slice(a, b)
        tr = {k: sharpe(P[(1, "tb")][k][0].iloc[1:a-21]) for k in V}
        best = max(tr, key=tr.get)
        fo = {"fold": f, "test_start": str(dates[a].date()), "test_end": str(dates[b-1].date()), "selected": best,
              "train_sharpe": tr[best], "variants_test": {}}
        for k in V:
            r = P[(1, "tb")][k][0].iloc[sl]; fo["variants_test"][k] = stats(r); allv[k].append(r)
        r1_, g, tn = (x.iloc[sl] for x in P[(1, "tb")][best]); r2_ = P[(2, "tb")][best][0].iloc[sl]
        oos1.append(r1_); oos2.append(r2_); oosg.append(g); bm.append(ewm.iloc[sl]); bd.append(ewd.iloc[sl]); ag.append(agg.iloc[sl])
        dec += int((tn > 1e-9).sum())
        fo["net"] = stats(r1_); fo["gross"] = stats(g); fo["net_2x"] = stats(r2_)
        fo["ew_monthly_cost"] = stats(ewm.iloc[sl]); fo["ew_daily_free"] = stats(ewd.iloc[sl])
        fo["excess_ann_ret"] = fo["net"]["ann_ret"] - fo["ew_monthly_cost"]["ann_ret"]
        folds.append(fo)
    cat = pd.concat
    S, G, S2, M, D, A = cat(oos1), cat(oosg), cat(oos2), cat(bm), cat(bd), cat(ag)
    ci = boot(S, M); ci2 = boot(S2, M); ciD = boot(S, D)
    full = {k: sharpe(cat(allv[k])) for k in V}
    sr = np.array(list(full.values())) / np.sqrt(252); nd = NormalDist(); g_ = 0.5772
    sr0 = sr.std(ddof=1) * ((1-g_) * nd.inv_cdf(1-1/N) + g_ * nd.inv_cdf(1-1/(N*np.e)))
    T = len(S); sd = S.mean()/S.std(); sk = float(S.skew()); ku = float(S.kurt()) + 3
    dsr = nd.cdf((sd - sr0) * np.sqrt(T-1) / np.sqrt(1 - sk*sd + (ku-1)/4*sd**2))
    ex_pos = sum(f["excess_ann_ret"] > 0 for f in folds)
    crit = {"sharpe_gt_ew_ci95_excludes0": ci[0] > 0, "net_return_ge_ew": ann_ret(S) >= ann_ret(M),
            "maxdd_le_ew_plus5pp": maxdd(S) <= maxdd(M) + 0.05, "survives_2x_cost": bool(sharpe(S2) > sharpe(M) and ci2[0] > 0),
            "excess_pos_in_ge3_folds": bool(ex_pos >= 3), "decisions_ge_100": dec >= 100}
    # artefact table: variant-level OOS-window net Sharpe, cash 0 vs T-bill, vs decisive benchmark
    oi = slice(edges[0], len(dates)); bsh = sharpe(M)
    art = {}
    for k in names14 + ["TERMSPREAD", "CREDIT_TB_100", "TREND_EW_MOM63"]:
        s0 = sharpe(P[(1, "zero")][k][0].iloc[oi]); st = sharpe(P[(1, "tb")][k][0].iloc[oi])
        art[k] = {"sharpe_cash0": s0, "sharpe_tbill": st, "ann_ret_tbill": ann_ret(P[(1, "tb")][k][0].iloc[oi]),
                  "diff_vs_bench_cash0": s0 - bsh, "diff_vs_bench_tbill": st - bsh,
                  "flips_sign": bool(np.sign(s0 - bsh) != np.sign(st - bsh))}
    flips = sum(art[k]["flips_sign"] for k in names14)
    beat0 = sum(art[k]["diff_vs_bench_cash0"] > 0 for k in names14); beatT = sum(art[k]["diff_vs_bench_tbill"] > 0 for k in names14)
    if all(crit.values()): verdict = "PASS"
    elif beatT > beat0 and flips >= 7: verdict = "ARTEFACT-CONFIRMED"
    else: verdict = "NO-IMPROVEMENT"
    res = {"verdict": verdict, "N": N, "N_round1_unchanged": 14, "N_new": 3, "bonferroni_alpha": 0.05/N,
           "window": [str(dates[0].date()), str(dates[-1].date())], "oos_window": [str(dates[edges[0]].date()), str(dates[-1].date())],
           "data": meta, "fred_sha256": src, "avg_cash_ann_oos": float(cash.iloc[oi].mean() * 252),
           "oos": {"net": stats(S), "gross": stats(G), "net_2x": stats(S2), "ew_monthly_cost_DECIDES": stats(M),
                   "ew_daily_free": stats(D), "agg": stats(A)},
           "sharpe_diff_ci95_vs_monthly": ci[:2], "sharpe_diff_ci_bonf17": ci[2:], "sharpe_diff_ci95_2x": ci2[:2],
           "sharpe_diff_ci95_vs_daily_free": ciD[:2], "deflated_sharpe_prob": dsr, "decisions": dec,
           "folds_excess_pos": int(ex_pos), "criteria": crit, "artefact": art,
           "artefact_summary": {"flips_sign_of_14": int(flips), "beat_bench_cash0": int(beat0), "beat_bench_tbill": int(beatT)},
           "trial_oos_sharpe": full, "folds": folds}
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ("verdict","oos_window","avg_cash_ann_oos","oos","sharpe_diff_ci95_vs_monthly","sharpe_diff_ci_bonf17","sharpe_diff_ci95_2x","sharpe_diff_ci95_vs_daily_free","deflated_sharpe_prob","decisions","folds_excess_pos","criteria","artefact_summary")}, indent=1, default=float))
    print({f["fold"]: (f["selected"], round(f["excess_ann_ret"], 4)) for f in folds})
    for k, v in art.items(): print(f"{k:16s} cash0 {v['sharpe_cash0']:.3f} tbill {v['sharpe_tbill']:.3f} flip={v['flips_sign']}")

if __name__ == "__main__": main()
