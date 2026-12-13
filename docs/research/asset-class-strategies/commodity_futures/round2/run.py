import sys, os, json, hashlib, importlib.util, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
DTB3 = os.path.join(os.path.dirname(PARENT), "data_fred", "DTB3.csv")
_spec = importlib.util.spec_from_file_location("r1run", os.path.join(PARENT, "run.py"))
r1 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(r1)
N = 19; BPS = 5e-4

def raw_rates(path=DTB3):
    d = pd.read_csv(path, na_values=["."], parse_dates=["observation_date"]).set_index("observation_date")["DTB3"]
    return d

def cash_returns(index, rates):
    """daily cash return aligned to index; past-only ffill, lagged one business day."""
    r = rates.reindex(rates.index.union(index)).sort_index().ffill()
    r = r.reindex(index)
    r = r.shift(1)                      # known at close t-1
    return (r / 100.0 / 252.0).fillna(0.0)

def simulate_c(w, rets, cost, cash):
    W = w.fillna(0.0).values; R = rets.fillna(0.0).values; C = cash.values
    T, n = W.shape
    gross = np.zeros(T); net = np.zeros(T); turn = np.zeros(T)
    held = np.zeros(n)
    for t in range(T):
        tgt = W[t-1] if t > 0 else np.zeros(n)
        to = np.abs(tgt - held).sum()
        cw = max(0.0, 1.0 - np.abs(tgt).sum())
        g = (tgt * R[t]).sum() + cw * C[t]
        gross[t] = g; turn[t] = to; net[t] = g - to * cost
        v = 1.0 + (tgt * R[t]).sum()
        held = tgt * (1.0 + R[t]) / v if v > 0 else np.zeros(n)
    return pd.Series(gross, w.index), pd.Series(net, w.index), pd.Series(turn, w.index)

def tbill_trend(px, L, cash):
    tb = (1 + cash).rolling(L).apply(np.prod, raw=True) - 1   # T-bill compounded over last L days
    return (px / px.shift(L) - 1.0 > tb.values[:, None]).astype(float)

def new_variants(px, rets, cash):
    V = {}
    n = px.shape[1]
    iv = r1.invvol(px, rets)
    for L, name in ((252, "tb_invvol_trend12"), (126, "tb_invvol_trend6")):
        V[name] = iv * tbill_trend(px, L, cash)
    base = r1.ew(px) * tbill_trend(px, 252, cash)
    pr = (base.shift(1) * rets).sum(axis=1)
    vol = pr.rolling(60).std() * np.sqrt(252)
    sc = (0.10 / vol).clip(upper=1.0).fillna(0.0)
    V["tb_voltgt10_trend12"] = base.mul(sc, axis=0)
    return V

def variants(px, rets, cash):
    V = r1.variants(px, rets)
    V.update(new_variants(px, rets, cash))
    assert len(V) == N
    return V

def stats(r): return r1.stats(r)

def run_class(name, symbols, offline, use_adj, single, rates):
    px, sha = r1.load(symbols, True, use_adj)
    px = px.dropna(); rets = r1.returns(px)
    cash = cash_returns(px.index, rates); zero = cash * 0.0
    V = variants(px, rets, cash)
    bw = r1.ew(px)
    out = dict(class_=name, symbols=symbols, window=[str(px.index[0].date()), str(px.index[-1].date())], n_days=len(px), sha256=sha, N=N,
               dtb3_sha256=hashlib.sha256(open(DTB3, "rb").read()).hexdigest())
    sims = {}
    for c, tag in ((BPS, "1x"), (2 * BPS, "2x")):
        for k, w in V.items():
            sims[(k, tag, "tb")] = simulate_c(w, rets, c, cash)
            if k in r1.variants.__code__.co_consts or True:
                sims[(k, tag, "z")] = simulate_c(w, rets, c, zero)
        sims[("EW", tag, "tb")] = simulate_c(bw, rets, c, cash)
    # daily-rebalanced EW, zero cost
    ew_daily = rets.fillna(0.0).mean(axis=1)
    n = len(px); i0 = int(n * 0.4); fe = [i0 + int(round((n - i0) * j / 5)) for j in range(6)]
    emb = 21
    R16 = [k for k in V][:16]
    def walk(keys, cm):
        folds = []; oos = {k: [] for k in ("s1", "s2", "e1", "e2", "g")}; trades = 0
        for f in range(5):
            a, b = fe[f], fe[f + 1]; te = a - emb
            sel = max(keys, key=lambda k: r1.sharpe(sims[(k, "1x", cm)][1].iloc[:te]))
            sl = slice(a, b)
            s1 = sims[(sel, "1x", cm)][1].iloc[sl]; s2 = sims[(sel, "2x", cm)][1].iloc[sl]; g = sims[(sel, "1x", cm)][0].iloc[sl]
            e1 = sims[("EW", "1x", "tb")][1].iloc[sl]; e2 = sims[("EW", "2x", "tb")][1].iloc[sl]
            trades += int((sims[(sel, "1x", cm)][2].iloc[sl] > 1e-6).sum())
            for k, v in zip(("s1", "s2", "e1", "e2", "g"), (s1, s2, e1, e2, g)): oos[k].append(v)
            folds.append(dict(fold=f + 1, test=[str(px.index[a].date()), str(px.index[b - 1].date())], selected=sel, strat_net=stats(s1), ew_net=stats(e1),
                              excess_return=r1.total(s1) - r1.total(e1), sharpe_diff=r1.sharpe(s1) - r1.sharpe(e1)))
        O = {k: pd.concat(v) for k, v in oos.items()}
        ci = r1.boot_ci(O["s1"], O["e1"], alphas=(0.05, 0.05 / N))
        srs = [r1.sharpe(sims[(k, "1x", cm)][1].iloc[fe[0]:]) / np.sqrt(252) for k in keys]
        d, emax = r1.dsr(O["s1"], N, srs)
        s1, e1, s2, e2 = stats(O["s1"]), stats(O["e1"]), stats(O["s2"]), stats(O["e2"])
        crit = dict(a_ci_excludes0=ci["95.00%"][0] > 0, b_return_ge_ew=s1["total_return"] >= e1["total_return"],
                    c_dd_ok=abs(s1["maxdd"]) <= abs(e1["maxdd"]) + 0.05,
                    d_survives_2x=(s2["sharpe"] > e2["sharpe"]) and (s2["total_return"] >= e2["total_return"]),
                    e_folds_pos=sum(1 for x in folds if x["excess_return"] > 0) >= 3, f_decisions_ge_100=trades >= 100)
        return dict(folds=folds, oos_strategy_net=s1, oos_strategy_gross=stats(O["g"]), oos_strategy_net_2x=s2, oos_ew_net=e1, oos_ew_net_2x=e2,
                    sharpe_diff=s1["sharpe"] - e1["sharpe"], bootstrap_ci_sharpe_diff=ci, dsr_prob=d, expected_max_sharpe_null_ann=emax,
                    oos_decisions=trades, criteria=crit, PASS=all(crit.values()),
                    oos_window=[str(O["s1"].index[0].date()), str(O["s1"].index[-1].date())])
    out["walkforward_tbill_N19"] = walk(list(V), "tb")
    out["walkforward_round1_16_cash0_replica"] = walk(R16, "z")
    out["walkforward_round1_16_tbill"] = walk(R16, "tb")
    ew_oos = r1.sharpe(sims[("EW", "1x", "tb")][1].iloc[i0:])
    tbl = {}; flips = 0; flipped = []
    for k in V:
        z = r1.sharpe(sims[(k, "1x", "z")][1].iloc[i0:]); t = r1.sharpe(sims[(k, "1x", "tb")][1].iloc[i0:])
        row = dict(sharpe_cash0=z, sharpe_tbill=t, ew_sharpe=ew_oos, diff_cash0=z - ew_oos, diff_tbill=t - ew_oos,
                   gross=stats(sims[(k, "1x", "tb")][0].iloc[i0:]), net=stats(sims[(k, "1x", "tb")][1].iloc[i0:]),
                   net_2x=stats(sims[(k, "2x", "tb")][1].iloc[i0:]), ann_turnover=float(sims[(k, "1x", "tb")][2].iloc[i0:].mean() * 252))
        if k in R16:
            row["flip"] = bool(np.sign(z - ew_oos) != np.sign(t - ew_oos)); flips += row["flip"]
            if row["flip"]: flipped.append(k)
        tbl[k] = row
    out["variants_oos_window"] = tbl
    out["flip_count_round1_16"] = int(flips); out["flipped"] = flipped
    out["benchmarks_oos_window"] = dict(ew_monthly_5bp=stats(sims[("EW", "1x", "tb")][1].iloc[i0:]), ew_monthly_gross=stats(sims[("EW", "1x", "tb")][0].iloc[i0:]),
                                         ew_daily_zero_cost=stats(ew_daily.iloc[i0:]), single=dict(sym=single, **stats(rets[single].iloc[i0:])),
                                         tbill=stats(cash.iloc[i0:]))
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    rates = raw_rates()
    res = dict(note="cash=DTB3 (past-only ffill, lag 1d). Round-1 data cache reused offline.")
    res["commodity_etf"] = run_class("COMMODITY_ETF", r1.ETF, True, True, "GLD", rates)
    res["futures_secondary"] = run_class("FUTURES", r1.FUT, True, False, "ES=F", rates)
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    rnd = lambda d: {x: round(v, 4) for x, v in d.items()}
    for k in ("commodity_etf", "futures_secondary"):
        r = res[k]; print("==", k, r["window"], "n", r["n_days"])
        for w in ("walkforward_tbill_N19", "walkforward_round1_16_cash0_replica", "walkforward_round1_16_tbill"):
            x = r[w]; print(" ", w, x["oos_window"])
            print("   strat", rnd(x["oos_strategy_net"])); print("   EW   ", rnd(x["oos_ew_net"]))
            print("   2x", round(x["oos_strategy_net_2x"]["sharpe"], 3), round(x["oos_ew_net_2x"]["sharpe"], 3), "diff", round(x["sharpe_diff"], 3),
                  x["bootstrap_ci_sharpe_diff"], "DSR", round(x["dsr_prob"], 3))
            print("   folds", [(f["selected"], round(f["excess_return"], 3)) for f in x["folds"]], "dec", x["oos_decisions"], x["criteria"], "PASS", x["PASS"])
        print("  benchmarks", {a: rnd(b) if a != "single" else rnd({q: v for q, v in b.items() if q != "sym"}) for a, b in r["benchmarks_oos_window"].items()})
        print("  per-variant sharpe cash0 -> tbill (EW %.3f)" % list(r["variants_oos_window"].values())[0]["ew_sharpe"])
        for v, row in r["variants_oos_window"].items():
            print("   %-22s %7.3f -> %7.3f  diff_tb %+.3f %s" % (v, row["sharpe_cash0"], row["sharpe_tbill"], row["diff_tbill"], "FLIP" if row.get("flip") else ""))
        print("  FLIPS", r["flip_count_round1_16"], r["flipped"])
