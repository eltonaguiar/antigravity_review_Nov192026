import sys, os, json, math, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util, numpy as np, pandas as pd
_sp = importlib.util.spec_from_file_location("round1_run", os.path.join(os.path.dirname(HERE), "run.py")); run = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(run)
EQ = run.EQ; COST = 5e-4; START = pd.Timestamp("2005-01-03")
VARIANTS = ["MOM_Q", "VMOM_10", "VMOM_15", "VMOM_20", "REV_raw", "REV_f10", "REV_f7", "COMBO_raw", "COMBO_f10", "COMBO_f7"]
N = len(VARIANTS)
RF_PATH = os.path.join(os.path.dirname(os.path.dirname(HERE)), "data_fred", "DTB3.csv")

def month_flags(idx): return run.rebal_flags(idx)
def week_flags(idx):
    w = np.array(idx.isocalendar().week); y = np.array(idx.isocalendar().year); k = y * 100 + w
    f = np.zeros(len(idx), bool); f[:-1] = k[:-1] != k[1:]; return f

def ew_rows(valid): return valid.div(valid.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)

def pick(score, frac_div, valid):
    """equal-weight the lowest/highest-ranked names; score already oriented so HIGHER = pick. NaN = ineligible."""
    r = score.rank(axis=1, ascending=False); k = np.floor(score.notna().sum(axis=1) / frac_div).clip(lower=1)
    sel = r.le(k, axis=0) & score.notna(); return sel.div(sel.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)

def sleeves(P):
    valid = P.notna(); mf = pd.Series(month_flags(P.index), P.index)
    m = P.shift(21) / P.shift(252) - 1
    mom_daily = pick(m, 5, valid)
    mom_held = mom_daily.where(mf, np.nan).ffill().fillna(0)      # signal as of last month-end close, causal
    r5 = P / P.shift(5) - 1
    out = dict(mom=mom_held, valid=valid, r5=r5)
    return out

def weights(name, P, S):
    valid = S["valid"]; r = P.pct_change().fillna(0)
    def rev(th):
        sc = -S["r5"]
        if th is not None: sc = sc.where(S["r5"] > -th)
        return pick(sc, 10, valid)
    if name == "MOM_Q": return S["mom"]
    if name.startswith("VMOM"):
        tgt = int(name.split("_")[1]) / 100
        pr = (S["mom"].shift(1) * r).sum(axis=1); vol = pr.rolling(126).std() * math.sqrt(252)
        s = (tgt / vol).clip(upper=1).fillna(0); return S["mom"].mul(s, axis=0)
    if name.startswith("REV"): return rev({"raw": None, "f10": .10, "f7": .07}[name.split("_")[1]])
    if name.startswith("COMBO"):
        tilt = 0.5 * ew_rows(valid) + 0.5 * S["mom"]
        return 0.8 * tilt + 0.2 * rev({"raw": None, "f10": .10, "f7": .07}[name.split("_")[1]])
    raise ValueError(name)

def simulate(Wt, P, rf, flags, cost):
    """decision at close i (flag) -> trade at close i+1 -> earns from i+2. Residual weight earns cash rf. returns (net daily, one-way turnover/day)."""
    R = P.pct_change().fillna(0).values; Wv = np.nan_to_num(Wt.values); n = len(P); cash_r = rf.values
    w = np.zeros(R.shape[1]); cw = 1.0; pend = None; out = np.zeros(n); turn = np.zeros(n)
    for j in range(n):
        g = w @ R[j] + cw * cash_r[j]; out[j] = g
        if g > -1:
            w = w * (1 + R[j]) / (1 + g); cw = cw * (1 + cash_r[j]) / (1 + g)
        if pend is not None:
            turn[j] = np.abs(pend - w).sum(); out[j] -= turn[j] * cost; w = pend.copy(); cw = 1 - w.sum(); pend = None
        if flags[j]: pend = Wv[j] / max(1.0, Wv[j].sum()) if Wv[j].sum() > 1 else Wv[j]
    keep = P.index >= START
    return pd.Series(out, P.index)[keep], pd.Series(turn, P.index)[keep]

def load_rf(idx):
    d = pd.read_csv(RF_PATH, index_col=0, parse_dates=True).iloc[:, 0]
    d = pd.to_numeric(d, errors="coerce").reindex(idx, method="ffill").ffill().fillna(0)
    return (d / 100 / 252).shift(1).fillna(0)

def run_cost(P, rf, mult, W):
    cost = COST * mult; wk = week_flags(P.index); mo = month_flags(P.index)
    rets, turns = {}, {}
    for vn in VARIANTS:
        fl = mo if vn in ("MOM_Q",) or vn.startswith("VMOM") else wk
        rets[vn], turns[vn] = simulate(W[vn], P, rf, fl, cost)
    ew = ew_rows(P.notna())
    bm, bm_t = simulate(ew, P, rf, mo, cost)
    return rets, turns, bm, bm_t

def evaluate(rets, turns, bm, bm_t):
    ix = bm.index; ix2, fl = run.folds(P_IDX); res = dict(folds=[], variants={}); S, M = [], []
    for k, (t0, t1, a, b) in enumerate(fl):
        tr = ix2[t0:t1]; te = ix2[a:b]
        tr_sh = {v: run.sharpe(rets[v].loc[tr]) for v in VARIANTS}; best = max(tr_sh, key=tr_sh.get)
        s = rets[best].loc[te]; m = bm.loc[te]; S.append(s); M.append(m)
        res["folds"].append(dict(fold=k + 1, test=[str(te[0].date()), str(te[-1].date())], selected=best, train_sharpe=tr_sh[best],
            test_sharpe=run.sharpe(s), ew_test_sharpe=run.sharpe(m), excess_return=run.total(s) - run.total(m)))
    S = pd.concat(S); M = pd.concat(M); yrs = len(M) / 252
    for v in VARIANTS:
        r = rets[v].loc[M.index]
        res["variants"][v] = dict(stats=run.stats(r), ann_oneway_turnover=float(turns[v].loc[M.index].sum() / yrs),
            per_fold_excess=[run.total(rets[v].loc[ix2[a:b]]) - run.total(bm.loc[ix2[a:b]]) for (_, _, a, b) in fl])
    res["wf_selected"] = run.stats(S); res["ew_monthly_net"] = run.stats(M)
    ci, dif = run.bootstrap_sharpe_diff(S.values, M.values); res["sharpe_diff"] = dif; res["sharpe_diff_ci95"] = ci
    res["dsr"] = run.dsr(S.values, [rets[v].loc[M.index].mean() / rets[v].loc[M.index].std(ddof=1) for v in VARIANTS], N)
    res["n_decisions"] = int(month_flags(M.index).sum()); res["n_decisions_weekly"] = int(week_flags(M.index).sum())
    res["folds_positive_excess"] = int(sum(f["excess_return"] > 0 for f in res["folds"])); res["test_window"] = [str(M.index[0].date()), str(M.index[-1].date())]
    res["ew_turnover_ann"] = float(bm_t.loc[M.index].sum() / yrs); return res, M.index

def main():
    global P_IDX
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    px, sha, log = run.load(a.offline); px = px.ffill(limit=5); P = px[EQ]; P_IDX = P.index
    rf = load_rf(P.index); S = sleeves(P); W = {v: weights(v, P, S) for v in VARIANTS}
    out = dict(N_trials=N, bonferroni_alpha=0.05 / N, data_sha256=sha, fetch_log=log, tickers=EQ,
               survivorship_caveat="fixed 2026-hindsight list of 38 survivors; biases strategy and benchmark alike", runs={})
    for lab, mult in (("net_5bp", 1), ("net_10bp_2x", 2), ("gross_0bp", 0)):
        res, idx = evaluate(*run_cost(P, rf, mult, W)); out["runs"][lab] = res
    n5, n10, g = out["runs"]["net_5bp"], out["runs"]["net_10bp_2x"], out["runs"]["gross_0bp"]
    # daily-rebalanced free EW and SPY on same window
    t0 = n5["test_window"][0]; ewd = P.pct_change().mean(axis=1).loc[t0:]; out["ew_daily_free"] = run.stats(ewd.values)
    out["spy_buyhold"] = run.stats(px["SPY"].pct_change().loc[t0:].dropna().values)
    for v in VARIANTS:  # cost drag
        out.setdefault("cost_drag_ann", {})[v] = dict(gross_ann=g["variants"][v]["stats"]["ann_ret"], net_ann=n5["variants"][v]["stats"]["ann_ret"],
            drag_ann=g["variants"][v]["stats"]["ann_ret"] - n5["variants"][v]["stats"]["ann_ret"], oneway_turnover_ann=n5["variants"][v]["ann_oneway_turnover"])
    def ok(r): return r["sharpe_diff_ci95"][0] > 0 and r["wf_selected"]["total_return"] >= r["ew_monthly_net"]["total_return"] and r["wf_selected"]["maxdd"] >= r["ew_monthly_net"]["maxdd"] - 0.05
    chk = dict(sharpe_ci_excl0=n5["sharpe_diff_ci95"][0] > 0, ret_ge_ew=n5["wf_selected"]["total_return"] >= n5["ew_monthly_net"]["total_return"],
        dd_ok=n5["wf_selected"]["maxdd"] >= n5["ew_monthly_net"]["maxdd"] - 0.05, survives_2x=ok(n10), folds_ge3=n5["folds_positive_excess"] >= 3, decisions_ge100=n5["n_decisions"] >= 100)
    out["pass_checks"] = chk; out["VERDICT"] = "PASS" if all(chk.values()) else "NO-IMPROVEMENT"
    print("VERDICT", out["VERDICT"], chk); rd = lambda d: {k: round(v, 3) for k, v in d.items()}
    print("WF sel", rd(n5["wf_selected"]), "| EW monthly net", rd(n5["ew_monthly_net"]), "| EW daily free", rd(out["ew_daily_free"]), "| SPY", rd(out["spy_buyhold"]))
    print("dSharpe", round(n5["sharpe_diff"], 3), n5["sharpe_diff_ci95"], "DSR", round(n5["dsr"], 3), "| 2x:", rd(n10["wf_selected"]), n10["sharpe_diff_ci95"])
    for f in n5["folds"]: print(" fold", f["fold"], f["test"], f["selected"], "ex_ret=%.3f" % f["excess_return"])
    for v in VARIANTS:
        c = out["cost_drag_ann"][v]; print(f" {v:10s} sharpe_net={n5['variants'][v]['stats']['sharpe']:.3f} sharpe_gross={g['variants'][v]['stats']['sharpe']:.3f} ret_net={n5['variants'][v]['stats']['total_return']:.2f} maxdd={n5['variants'][v]['stats']['maxdd']:.3f} turn/yr={c['oneway_turnover_ann']:.1f} drag={c['drag_ann']*100:.2f}%/yr")
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
if __name__ == "__main__": main()

