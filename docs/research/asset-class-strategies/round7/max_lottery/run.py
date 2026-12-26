import glob, json, math, pathlib, hashlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]          # ...\asset-class-strategies
CACHE = ROOT / "equity_etf" / "cache"
COST = 0.0005
Z_PROG, N_PROG, N_STUDY = 3.7365, 268, 6
FOLD_EDGES = (0.40, 0.52, 0.64, 0.76, 0.88, 1.0)
VARIANTS = [("low", 21, 0.20), ("low", 21, 0.33), ("low", 63, 0.20), ("low", 63, 0.33),
            ("high", 21, 0.20), ("ls", 21, 0.20)]


def load():
    cols = {}
    for f in sorted(glob.glob(str(CACHE / "*.csv"))):
        d = pd.read_csv(f)
        name = pathlib.Path(f).stem
        d.index = pd.to_datetime(d.iloc[:, 0]).dt.normalize()
        cols[name] = d[name]
    px = pd.DataFrame(cols).sort_index()
    return px


def sharpe(x):
    x = np.asarray(x, dtype=float); x = x[~np.isnan(x)]
    return 0.0 if len(x) < 30 or x.std() == 0 else x.mean() / x.std() * math.sqrt(252)


def month_ends(idx):
    s = pd.Series(idx, index=idx)
    return s.groupby([idx.year, idx.month]).max().values


def run_variant(px, rets, me, kind, L, q, cost=COST):
    names = list(px.columns)
    w_prev = pd.Series(0.0, index=names)
    weights = pd.DataFrame(0.0, index=me, columns=names)
    for t in me:
        hist = rets.loc[:t].tail(L)
        ok = hist.notna().all() & px.loc[t].notna()
        if ok.sum() < 10:
            weights.loc[t] = w_prev; continue
        mx = hist.loc[:, ok[ok].index].max()
        n_sel = max(3, int(len(mx) * q))
        rank = mx.sort_values()
        w = pd.Series(0.0, index=names)
        if kind == "low":
            sel = rank.index[:n_sel]; w[sel] = 1.0 / n_sel
        elif kind == "high":
            sel = rank.index[-n_sel:]; w[sel] = 1.0 / n_sel
        else:  # ls: 50/50 long low / short high, same n_sel
            lo = rank.index[:n_sel]; hi = rank.index[-n_sel:]
            w[lo] = 0.5 / n_sel; w[hi] = -0.5 / n_sel
        weights.loc[t] = w; w_prev = w
    # daily returns between rebalances
    daily = pd.Series(0.0, index=rets.index)
    me_list = list(me)
    for k in range(len(me_list) - 1):
        a, b = me_list[k], me_list[k + 1]
        w = weights.loc[a]
        seg = rets.loc[a:b].iloc[1:]
        r = (seg.fillna(0.0) * w).sum(axis=1)
        short_w = -w[w < 0].sum()
        r -= short_w * 0.005 / 252
        daily.loc[r.index] = r
    # costs at rebalance dates (turnover), charged to the following day's return series by subtraction
    tno = weights.diff().abs().sum(axis=1); tno.iloc[0] = weights.iloc[0].abs().sum()
    cost_series = pd.Series(0.0, index=rets.index)
    for t, c in tno.items():
        nxt = rets.index[rets.index > t]
        if len(nxt): cost_series.loc[nxt[0]] += c * cost
    return daily - cost_series, weights


def bench(px, rets, me, cost=COST):
    w = (px.loc[me].notna()).astype(float)
    w = w.div(w.sum(axis=1), axis=0)
    w_prev = pd.Series(0.0, index=px.columns)
    daily = pd.Series(0.0, index=rets.index)
    cost_series = pd.Series(0.0, index=rets.index)
    me_list = list(me)
    for k in range(len(me_list) - 1):
        a, b = me_list[k], me_list[k + 1]
        seg = rets.loc[a:b].iloc[1:]
        daily.loc[seg.index] = (seg.fillna(0.0) * w.loc[a]).sum(axis=1)
        t = w.loc[a]; tno = (t - w_prev).abs().sum(); w_prev = t
        nxt = rets.index[rets.index > a]
        if len(nxt): cost_series.loc[nxt[0]] += tno * cost
    return daily - cost_series


def block_boot_se(a, b, n=2000, blk=20, seed=0):
    rng = np.random.default_rng(seed)
    x = pd.concat([a, b], axis=1).dropna().values
    m = len(x); out = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + blk) % m for s in rng.integers(0, m, m // blk + 1)])[:m]
        s = x[idx]; out.append(sharpe(s[:, 0]) - sharpe(s[:, 1]))
    return float(np.std(out, ddof=1))


def main():
    px = load(); rets = px.pct_change(fill_method=None)
    me = month_ends(px.index)
    b = bench(px, rets, me)
    per = {}
    for kind, L, q in VARIANTS:
        key = f"{kind}_L{L}_q{int(q*100)}"
        d, _ = run_variant(px, rets, me, kind, L, q)
        per[key] = d
    # walk-forward: choose variant per fold on train net Sharpe
    months = list(me[:-1]); m_ret = {k: v.reindex(rets.index).fillna(0) for k, v in per.items()}
    n = len(months); edges = [int(round(f * n)) for f in FOLD_EDGES]
    oos, picks, oos_b, fold_exc = pd.Series(dtype=float), [], pd.Series(dtype=float), []
    for k in range(5):
        tr_m, te_m = months[:edges[k]], months[edges[k]:edges[k + 1]]
        tr = lambda s: s[(s.index > tr_m[0]) & (s.index <= tr_m[-1])]
        te = lambda s: s[(s.index > te_m[0]) & (s.index <= te_m[-1])]
        best = max(per, key=lambda v: sharpe(tr(per[v])))
        picks.append(best)
        oos = pd.concat([oos, te(per[best])]); oos_b = pd.concat([oos_b, te(b)])
        fold_exc.append(sharpe(te(per[best])) - sharpe(te(b)))
    oos = oos[~oos.index.duplicated()]; oos_b = oos_b[~oos_b.index.duplicated()]
    j = pd.concat([oos, oos_b], axis=1).dropna(); oos, oos_b = j.iloc[:, 0], j.iloc[:, 1]
    diff = sharpe(oos) - sharpe(oos_b); se = block_boot_se(oos, oos_b); z = diff / se
    per_variant = {}
    for k, v in per.items():
        vv = v.dropna(); bb = b.reindex(vv.index).dropna()
        dd = sharpe(vv) - sharpe(bb)
        per_variant[k] = {"net_sharpe": round(sharpe(vv), 3), "ew_sharpe_same_days": round(sharpe(bb), 3),
                          "diff": round(dd, 3), "ann_return_pct": round(float((1 + vv).prod() ** (252 / len(vv)) - 1) * 100, 2),
                          "maxdd_pct": round(float(((1 + vv).cumprod() / (1 + vv).cumprod().cummax() - 1).min()) * 100, 1)}
    # 2x cost run of the selected rule set (walk-forward repeated with double cost)
    per2 = {k: run_variant(px, rets, me, *dict((f"{kk}", vv) for kk, vv in []) or (k.split('_')[0], int(k.split('_L')[1].split('_')[0]), int(k.split('_q')[1]) / 100), cost=2 * COST)[0]
            for k in per}
    oos2 = pd.Series(dtype=float)
    for kf in range(5):
        te_m = months[edges[kf]:edges[kf + 1]]
        s = per2[picks[kf]]; oos2 = pd.concat([oos2, s[(s.index > te_m[0]) & (s.index <= te_m[-1])]])
    oos2 = oos2[~oos2.index.duplicated()]
    jb = b.reindex(oos2.index).dropna(); oos2 = oos2.reindex(jb.index)
    res = {
        "study": "R7-01 MAX lottery effect", "universe": "38 fixed US large caps (equity_etf cache)", "window": [str(px.index[0].date()), str(px.index[-1].date())],
        "n_stocks": int(px.shape[1]), "n_variants": len(VARIANTS), "n_program": N_PROG, "z_program": Z_PROG,
        "walkforward": {"picks_per_fold": picks, "net_sharpe": round(sharpe(oos), 3), "ew_sharpe": round(sharpe(oos_b), 3),
                        "diff": round(diff, 3), "boot_se": round(se, 3), "z": round(z, 3),
                        "fold_excess": [round(x, 3) for x in fold_exc], "folds_positive": int(sum(1 for x in fold_exc if x > 0)),
                        "ann_return_pct": round(float((1 + oos).prod() ** (252 / len(oos)) - 1) * 100, 2),
                        "ew_ann_return_pct": round(float((1 + oos_b).prod() ** (252 / len(oos_b)) - 1) * 100, 2),
                        "maxdd_pct": round(float(((1 + oos).cumprod() / (1 + oos).cumprod().cummax() - 1).min()) * 100, 1),
                        "ew_maxdd_pct": round(float(((1 + oos_b).cumprod() / (1 + oos_b).cumprod().cummax() - 1).min()) * 100, 1),
                        "x2_net_sharpe": round(sharpe(oos2), 3), "x2_ann_return_pct": round(float((1 + oos2).prod() ** (252 / len(oos2)) - 1) * 100, 2),
                        "x2_ew_ann_return_pct": round(float((1 + jb).prod() ** (252 / len(jb)) - 1) * 100, 2)},
        "per_variant_full_window": per_variant,
        "benchmark_daily_free_sharpe": round(sharpe(b.reindex(px.index[1:]).dropna()), 3),
        "data_sha256": {pathlib.Path(f).stem: hashlib.sha256(pathlib.Path(f).read_bytes()).hexdigest()[:16] for f in sorted(glob.glob(str(CACHE / "*.csv")))},
    }
    wf = res["walkforward"]
    kill = {"diff_lt_0.10": wf["diff"] < 0.10, "ci_includes_0": (wf["diff"] - 1.96 * se) <= 0, "folds_lt_3": wf["folds_positive"] < 3,
            "x2_return_below_ew": wf["x2_ann_return_pct"] < wf["x2_ew_ann_return_pct"]}
    res["kill_rules_fired"] = {k: bool(v) for k, v in kill.items()}
    if wf["diff"] > 0 and (wf["diff"] - 1.96 * se) > 0 and wf["folds_positive"] >= 3 and wf["z"] >= Z_PROG:
        res["verdict"] = "PASS"
    elif wf["diff"] > 0 and (wf["diff"] - 1.96 * se) > 0:
        res["verdict"] = "CANDIDATE-EXPLORATORY"
    else:
        res["verdict"] = "NO-IMPROVEMENT"
    (pathlib.Path(__file__).parent / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("VERDICT", res["verdict"], "| z", wf["z"], "| diff", wf["diff"], "CI", round(wf["diff"] - 1.96 * se, 3), round(wf["diff"] + 1.96 * se, 3))
    print("picks", picks, "| folds+", wf["folds_positive"], "| Sharpe", wf["net_sharpe"], "vs EW", wf["ew_sharpe"])
    print("return", wf["ann_return_pct"], "vs EW", wf["ew_ann_return_pct"], "| maxDD", wf["maxdd_pct"], "vs", wf["ew_maxdd_pct"], "| 2x", wf["x2_net_sharpe"], wf["x2_ann_return_pct"], "vs", wf["x2_ew_ann_return_pct"])
    print("kill", kill)
    for k, v in per_variant.items():
        print(k, v)


if __name__ == "__main__":
    main()
