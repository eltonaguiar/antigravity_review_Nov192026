import json, math, pathlib, hashlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
OHLCV = ROOT / "data_ohlcv"
SYMS = ["GLD", "SLV", "USO", "UNG", "DBA", "DBB"]
START, END = "2007-04-18", "2014-01-31"
COST = 0.0005
Z_PROG, N_PROG = 3.7421, 274
VARIANTS = [(10, "M"), (10, "Q"), (20, "M"), (20, "Q"), (60, "M"), (60, "Q")]


def load():
    cols = {}
    for s in SYMS:
        d = pd.read_csv(OHLCV / f"{s}_ohlcv.csv")
        d.index = pd.to_datetime(d.ts, unit="s").dt.normalize()
        cols[s] = d.adjclose
    px = pd.DataFrame(cols).sort_index().loc[START:END]
    tb = pd.read_csv(ROOT / "data_fred" / "DTB3.csv")
    tb["d"] = pd.to_datetime(tb.observation_date)
    cash = pd.to_numeric(tb.set_index("d")["DTB3"], errors="coerce").ffill().shift(1) / 100 / 252
    cash = cash.reindex(px.index).ffill().fillna(0.0)
    return px, cash


def sharpe(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    return 0.0 if len(x) < 20 or x.std() == 0 else x.mean() / x.std() * math.sqrt(252)


def month_ends(idx):
    return pd.DatetimeIndex(pd.Series(idx, index=idx).groupby([idx.year, idx.month]).max().values)


def strategy(px, cash, me, W, freq, cost=COST):
    rets = px.pct_change(fill_method=None)
    w_prev = pd.Series(0.0, index=px.columns)
    weights = {}
    for t in me:
        hist = rets.loc[:t].tail(W)
        elig = hist.count() >= min(W, 100)
        if elig.sum() < 2:
            weights[t] = w_prev; continue
        vol = hist.loc[:, elig[elig].index].std()
        n_sel = max(1, len(vol) // 3)
        sel = vol.sort_values().index[:n_sel]
        w = pd.Series(0.0, index=px.columns); w[sel] = 1.0 / n_sel
        weights[t] = w; w_prev = w
    daily = pd.Series(0.0, index=px.index)
    costs = pd.Series(0.0, index=px.index)
    me_l = list(me)
    last_w = pd.Series(0.0, index=px.columns)
    k = 0
    for a in me_l[:-1]:
        b = me_l[k + 1]; k += 1
        if freq == "Q" and (a.month - 1) % 3 != 0:
            pass  # keep weights, but still no cost
        else:
            w_new = weights[a]
            tno = (w_new - last_w).abs().sum()
            nxt = px.index[px.index > a]
            if len(nxt):
                costs.loc[nxt[0]] += tno * cost
            last_w = w_new
        seg = rets.loc[a:b].iloc[1:]
        inv = last_w.sum()
        daily.loc[seg.index] = (seg.fillna(0.0) * last_w).sum(axis=1) + (1 - inv) * cash.reindex(seg.index)
    return daily - costs


def bench(px, cash, me, cost=COST):
    rets = px.pct_change(fill_method=None)
    w_prev = pd.Series(0.0, index=px.columns)
    daily = pd.Series(0.0, index=px.index)
    costs = pd.Series(0.0, index=px.index)
    me_l = list(me)
    for k in range(len(me_l) - 1):
        a, b = me_l[k], me_l[k + 1]
        n_ok = px.loc[a].notna()
        w = n_ok.astype(float) / n_ok.sum()
        tno = (w - w_prev).abs().sum(); w_prev = w
        nxt = px.index[px.index > a]
        if len(nxt):
            costs.loc[nxt[0]] += tno * cost
        seg = rets.loc[a:b].iloc[1:]
        daily.loc[seg.index] = (seg.fillna(0.0) * w).sum(axis=1)
    return daily - costs


def boot_se(a, b, n=2000, blk=20, seed=0):
    rng = np.random.default_rng(seed)
    x = pd.concat([a, b], axis=1).dropna().values
    m = len(x); out = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + blk) % m for s in rng.integers(0, m, m // blk + 1)])[:m]
        s = x[idx]; out.append(sharpe(s[:, 0]) - sharpe(s[:, 1]))
    return float(np.std(out, ddof=1))


def mdd(x):
    c = (1 + x.dropna()).cumprod(); return float((c / c.cummax() - 1).min())


def main():
    px, cash = load()
    me = month_ends(px.index)
    b = bench(px, cash, me)
    per = {f"W{W}_{f}": strategy(px, cash, me, W, f) for W, f in VARIANTS}
    months = list(me[:-1]); n = len(months)
    edges = [int(round(e * n)) for e in (0.4, 0.6, 0.8, 1.0)]  # 3 expanding folds
    oos, oosb, picks, fold_exc = pd.Series(dtype=float), pd.Series(dtype=float), [], []
    for k in range(3):
        tr_m, te_m = months[:edges[k]], months[edges[k]:edges[k + 1]]
        tr = lambda s: s[(s.index > tr_m[0]) & (s.index <= tr_m[-1])]
        te = lambda s: s[(s.index > te_m[0]) & (s.index <= te_m[-1])]
        best = max(per, key=lambda v: sharpe(tr(per[v])))
        picks.append(best)
        oos = pd.concat([oos, te(per[best])]); oosb = pd.concat([oosb, te(b)])
        fold_exc.append(sharpe(te(per[best])) - sharpe(te(b)))
    oos = oos[~oos.index.duplicated()]; oosb = oosb[~oosb.index.duplicated()]
    j = pd.concat([oos, oosb], axis=1).dropna()
    oos, oosb = j.iloc[:, 0], j.iloc[:, 1]
    diff = sharpe(oos) - sharpe(oosb); se = boot_se(oos, oosb); z = diff / se if se else 0.0
    per_v = {}
    for kname, s in per.items():
        bb = b.reindex(s.index).dropna(); ss = s.reindex(bb.index)
        per_v[kname] = {"net_sharpe": round(sharpe(ss), 3), "ew_sharpe": round(sharpe(bb), 3), "diff": round(sharpe(ss) - sharpe(bb), 3),
                        "ann_return_pct": round(float((1 + ss.dropna()).prod() ** (252 / ss.notna().sum()) - 1) * 100, 2),
                        "maxdd_pct": round(mdd(ss) * 100, 1), "ew_maxdd_pct": round(mdd(bb) * 100, 1)}
    per2 = {k: strategy(px, cash, me, *[int(k.split('_')[0][1:]), k.split('_')[1]], cost=2 * COST) for k in per}
    oos2 = pd.Series(dtype=float)
    for kf in range(3):
        te_m = months[edges[kf]:edges[kf + 1]]
        s = per2[picks[kf]]; oos2 = pd.concat([oos2, s[(s.index > te_m[0]) & (s.index <= te_m[-1])]])
    oos2 = oos2[~oos2.index.duplicated()]; jb = b.reindex(oos2.index).dropna(); oos2 = oos2.reindex(jb.index)
    f08 = (pd.Timestamp("2008-09-01"), pd.Timestamp("2009-03-31"))
    res = {
        "study": "R8-01 commodity low-vol, pre-2014 sample", "universe": SYMS, "window": [START, END], "n_days": int(len(px)),
        "n_variants": len(VARIANTS), "n_program": N_PROG, "z_program": Z_PROG,
        "walkforward_3folds": {
            "picks": picks, "net_sharpe": round(sharpe(oos), 3), "ew_sharpe": round(sharpe(oosb), 3),
            "diff": round(diff, 3), "boot_se": round(se, 3), "z": round(z, 3),
            "fold_excess": [round(x, 3) for x in fold_exc], "folds_positive": int(sum(1 for x in fold_exc if x > 0)),
            "ann_return_pct": round(float((1 + oos.dropna()).prod() ** (252 / oos.notna().sum()) - 1) * 100, 2),
            "ew_ann_return_pct": round(float((1 + oosb).prod() ** (252 / len(oosb)) - 1) * 100, 2),
            "maxdd_pct": round(mdd(oos) * 100, 1), "ew_maxdd_pct": round(mdd(oosb) * 100, 1),
            "x2_net_sharpe": round(sharpe(oos2), 3),
            "x2_ann_return_pct": round(float((1 + oos2).prod() ** (252 / len(oos2)) - 1) * 100, 2),
            "x2_ew_ann_return_pct": round(float((1 + jb).prod() ** (252 / len(jb)) - 1) * 100, 2),
        },
        "per_variant_full_window": per_v,
        "crisis_2008": {k: {"strategy_maxdd_pct": round(float(((1 + s[f08[0]:f08[1]]).cumprod() / (1 + s[f08[0]:f08[1]]).cumprod().cummax() - 1).min()) * 100, 1),
                             "ew_maxdd_pct": round(float(((1 + b[f08[0]:f08[1]]).cumprod() / (1 + b[f08[0]:f08[1]]).cumprod().cummax() - 1).min()) * 100, 1)}
                        for k, s in per.items()},
        "benchmark_full_window": {"ew_sharpe": round(sharpe(b), 3), "ew_ann_return_pct": round(float((1 + b.dropna()).prod() ** (252 / b.notna().sum()) - 1) * 100, 2), "ew_maxdd_pct": round(mdd(b) * 100, 1)},
        "data_sha256_16": {s: hashlib.sha256((OHLCV / f"{s}_ohlcv.csv").read_bytes()).hexdigest()[:16] for s in SYMS},
        "prior_results_for_sign_check": {"R4_04_etf_second_half_diff": 1.059, "R4_04_futures_diff": 0.744, "R3_12_full_diff": 0.842},
    }
    wf = res["walkforward_3folds"]
    kill = {"diff_lt_0.10": bool(wf["diff"] < 0.10), "ci_includes_0": bool((wf["diff"] - 1.96 * se) <= 0),
            "x2_return_below_ew": bool(wf["x2_ann_return_pct"] < wf["x2_ew_ann_return_pct"])}
    res["kill_rules_fired"] = kill
    res["verdict"] = ("CANDIDATE-EXPLORATORY" if wf["diff"] > 0 and (wf["diff"] - 1.96 * se) > 0 else "NO-IMPROVEMENT")
    res["pass_note"] = "PASS is unreachable by construction on this 3-fold sample (see ROUND8_PREREG.md)"
    (pathlib.Path(__file__).parent / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("VERDICT", res["verdict"], "| z", wf["z"], "| diff", wf["diff"], "CI", round(wf["diff"] - 1.96 * se, 3), round(wf["diff"] + 1.96 * se, 3))
    print("picks", picks, "| folds+", wf["folds_positive"], "/3 | Sharpe", wf["net_sharpe"], "vs EW", wf["ew_sharpe"], "| ret", wf["ann_return_pct"], "vs", wf["ew_ann_return_pct"], "| maxDD", wf["maxdd_pct"], "vs", wf["ew_maxdd_pct"], "| 2x", wf["x2_net_sharpe"], wf["x2_ann_return_pct"], "vs", wf["x2_ew_ann_return_pct"])
    print("kill", kill)
    for k, v in per_v.items():
        print(k, v, "| 2008 dd", res["crisis_2008"][k])


if __name__ == "__main__":
    main()
