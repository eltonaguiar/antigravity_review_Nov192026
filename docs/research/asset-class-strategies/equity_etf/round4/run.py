import sys, os, json, hashlib, argparse, pathlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "round3"))
import lowvol_lib as L  # read-only reuse
ROOT = L.ROOT
ETFS = ["SPY", "QQQ", "IWM", "EFA", "EEM"]; ONE = ["SPY", "QQQ", "IWM"]
COST = 5e-4; PY = 252; NPROG = 226; ZPROG = L.bonf_z(NPROG)
SH = L.mk_sharpe(PY); total = L.total; maxdd = L.maxdd
SHARE_CASH = {"overnight": 6.5 / 24, "intraday": 17.5 / 24}

def load_raw(s):
    p = os.path.join(ROOT, "data_ohlcv", s + "_ohlcv.csv"); d = pd.read_csv(p)
    d.index = pd.to_datetime(d["ts"], unit="s").dt.normalize(); d = d[~d.index.duplicated()].sort_index()
    return d, hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

def decompose(d):
    f = d["adjclose"] / d["close"]; aop = d["open"] * f; ac = d["adjclose"]
    return pd.DataFrame(dict(on=aop / ac.shift(1) - 1, id=ac / aop - 1, cc=ac.pct_change()))

def load_all():
    raw = {}; sha = {}
    for s in ETFS: raw[s], sha[s] = load_raw(s)
    idx = raw[ETFS[0]].index
    for s in ETFS[1:]: idx = idx.intersection(raw[s].index)
    idx = idx[1:]  # first row has no return
    dec = {s: decompose(raw[s]).reindex(idx) for s in ETFS}
    firsts = {s: str(raw[s].index[0].date()) for s in ETFS}
    return dec, idx, sha, firsts

def month_ranks(idx):
    m = pd.Series(idx.to_period("M"), index=idx); rs = m.groupby(m).cumcount() + 1; re = m.groupby(m).cumcount(ascending=False) + 1
    return rs.values, re.values

def tom_hold(idx, Lb, K):
    rs, re = month_ranks(idx); return ((re <= Lb) | (rs <= K)).astype(float)
def hall_hold(idx, months):
    return np.isin(np.array(idx.month), months).astype(float)

def ew_series(R, idx, cost):
    """EW of columns of R (DataFrame), month-end rebalanced at the close, cost*turnover charged on rebalance day."""
    Rv = R.fillna(0).values; n, k = Rv.shape; w = np.full(k, 1.0 / k); out = np.zeros(n); fl = L.month_end_flags(idx)
    for j in range(n):
        g = w @ Rv[j]; out[j] = g; w = w * (1 + Rv[j]) / (1 + g)
        if fl[j]: out[j] -= np.abs(1.0 / k - w).sum() * cost; w = np.full(k, 1.0 / k)
    return pd.Series(out, idx)

def sim_hold(risky, h, cashr, cost):
    """h_t=1 -> earn risky_t, else cash. cost*|dh| charged on the day of change (initial h counted as entry)."""
    h = np.asarray(h, float); dh = np.abs(np.diff(np.r_[0.0, h]))
    return pd.Series(h * risky.values + (1 - h) * cashr.values - dh * cost, risky.index)

def sim_leg(leg, cashr, cost, kind):
    """always-in-and-out daily leg: 2 sides/day."""
    return pd.Series((1 + leg.values) * (1 + SHARE_CASH[kind] * cashr.values) - 1 - 2 * cost, leg.index)

def folds(n, train_frac=0.35, embargo=21):
    tr_end = int(train_frac * n); per = (n - tr_end) // 5
    return [(0, tr_end + k * per - embargo, tr_end + k * per, n if k == 4 else tr_end + (k + 1) * per) for k in range(5)], tr_end

def walk(rets, bench_fn, ix, cost, nvar_for_dsr=None):
    """rets: {variant: net series on ix (already at the cost used)}, bench_fn(): full-sample bench series (no entry cost). Returns result dict."""
    fl, tr_end = folds(len(ix)); S = []; M = []; fo = []
    bench = bench_fn.copy(); 
    for k, (t0, t1, a, b) in enumerate(fl):
        tr = ix[t0:t1]; te = ix[a:b]; sh = {v: SH(r.loc[tr]) for v, r in rets.items()}; best = max(sh, key=sh.get)
        s = rets[best].loc[te]; m = bench.loc[te].copy()
        if k == 0: m.iloc[0] -= cost  # B&H / EW benchmark entry cost at OOS start
        S.append(s); M.append(m)
        fo.append(dict(fold=k + 1, test=[str(te[0].date()), str(te[-1].date())], selected=best, train_sharpe=sh[best], test_sharpe=SH(s), bench_test_sharpe=SH(m),
                       test_return=total(s), bench_test_return=total(m), excess_return=total(s) - total(m)))
    S = pd.concat(S); M = pd.concat(M); oos = M.index
    fixed = {v: dict(sharpe=SH(r.loc[oos]), total_return=total(r.loc[oos]), maxdd=maxdd(r.loc[oos])) for v, r in rets.items()}
    out = dict(folds=fo, sel=dict(sharpe=SH(S), total_return=total(S), maxdd=maxdd(S)), bench=dict(sharpe=SH(M), total_return=total(M), maxdd=maxdd(M)),
               boot=L.boot(S.values, M.values, SH), fixed_variants=fixed, folds_positive_excess=int(sum(f["excess_return"] > 0 for f in fo)),
               oos=[str(oos[0].date()), str(oos[-1].date())], n_oos_days=len(oos))
    if len(rets) > 1:
        out["dsr"] = L.dsr(S.values, [r.loc[oos].mean() / r.loc[oos].std(ddof=1) for r in rets.values()], len(rets))
    return out

def judge(res, kind):
    n, n2 = res["net"], res["net_2x"]
    chk = dict(sharpe_ci_excl0=n["boot"]["ci95"][0] > 0, ret_ge_bench=n["sel"]["total_return"] >= n["bench"]["total_return"],
               dd_ok=n["sel"]["maxdd"] >= n["bench"]["maxdd"] - 0.05,
               survives_2x=(n2["boot"]["ci95"][0] > 0 and n2["sel"]["total_return"] >= n["bench"]["total_return"]), folds_ge3=n["folds_positive_excess"] >= 3)
    prot = all(chk.values())
    kill = dict(sharpe_diff_lt_0p10=n["boot"]["diff"] < 0.10, folds_lt3=n["folds_positive_excess"] < 3)
    if kind == "R4-01": kill["cost2x_ret_lt_bh"] = n2["sel"]["total_return"] < n["bench"]["total_return"]
    else: kill["maxdd_worse_5pp"] = not chk["dd_ok"]
    z = n["boot"]["z"]; lab = "PASS" if (prot and z >= ZPROG) else ("CANDIDATE-EXPLORATORY" if prot else "NO-IMPROVEMENT")
    return dict(label=lab, protocol_bar_checks=chk, protocol_bar_pass=prot, kill=kill, killed=any(kill.values()), z=z, z_program=ZPROG)

def breakeven(leg, cashr, bh_gross, ix, kind, oos_start):
    """per-side cost where fixed-variant OOS net total return == same-ETF B&H net return; and where Sharpe diff == 0.10."""
    sl = ix[oos_start:]
    def f(c):
        s = sim_leg(leg, cashr, c, kind).loc[sl]; b = bh_gross.loc[sl].copy(); b.iloc[0] -= c
        return total(s) - total(b), SH(s) - SH(b) - 0.10
    out = {}
    for i, name in enumerate(("ret_eq_bh_bp", "sharpe_diff_0p10_bp")):
        if f(0.0)[i] <= 0: out[name] = None; continue
        lo, hi = 0.0, 0.01
        if f(hi)[i] > 0: out[name] = ">100"; continue
        for _ in range(60):
            mid = (lo + hi) / 2
            if f(mid)[i] > 0: lo = mid
            else: hi = mid
        out[name] = round(lo * 1e4, 3)
    out["gross_oos_ret"] = f(0.0)[0]
    return out

def run_cost(rets_fn, bench_fn, ix, mult):
    c = COST * mult; return walk(rets_fn(c), bench_fn(c), ix, c)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.parse_args()
    dec, idx, sha, firsts = load_all(); ix = idx; cashr = L.cash_returns(ix, PY)
    fl, tr_end = folds(len(ix))
    R = pd.DataFrame({s: dec[s]["cc"] for s in ETFS})
    res = dict(common_window=[str(ix[0].date()), str(ix[-1].date())], n_days=len(ix), first_dates=firsts, data_sha256=sha, program_N=NPROG, bonf_z=ZPROG, cost_per_side=COST,
               oos_start=str(ix[tr_end].date()), folds_def=[[str(ix[a].date()), str(ix[min(b, len(ix)) - 1].date())] for _, _, a, b in fl])
    print("common window", res["common_window"], "n", len(ix), "first dates", firsts, "OOS start", res["oos_start"], "z_prog %.4f" % ZPROG)
    # ---- R4-01
    r41 = {}
    for s in ONE:
        d = dec[s]; legs = {"overnight": d["on"], "intraday": d["id"]}; bh = d["cc"]; e = {}
        for lab, mult in (("net", 1), ("net_2x", 2), ("net_1bp", 0.2), ("gross", 0)):
            c = COST * mult
            rets = {k: sim_leg(v, cashr, c, k) for k, v in legs.items()}
            e[lab] = walk(rets, bh, ix, c)
        e["verdict"] = judge(e, "R4-01"); e["verdict_1bp_sensitivity_only"] = judge(dict(net=e["net_1bp"], net_2x=e["net_2x"]), "R4-01")
        e["breakeven"] = {k: breakeven(v, cashr, bh, ix, k, tr_end) for k, v in legs.items()}
        e["gross_cc_bh_oos_ret_nocost"] = total(bh.iloc[tr_end:])
        r41[s] = e
        n = e["net"]; v = e["verdict"]
        print("R4-01 %s %s: sel Sh %.3f ret %.3f dd %.3f | B&H Sh %.3f ret %.3f dd %.3f | dSh %.3f CI %s SE-z %.2f | folds+ %d/5 | 2x dSh %.3f ret %.3f | killed %s %s" % (
            s, v["label"], n["sel"]["sharpe"], n["sel"]["total_return"], n["sel"]["maxdd"], n["bench"]["sharpe"], n["bench"]["total_return"], n["bench"]["maxdd"], n["boot"]["diff"],
            [round(x, 3) for x in n["boot"]["ci95"]], n["boot"]["z"], n["folds_positive_excess"], e["net_2x"]["boot"]["diff"], e["net_2x"]["sel"]["total_return"], v["killed"], v["kill"]))
        print("   selected per fold:", [f["selected"] for f in n["folds"]], "| fixed variants OOS net:", {k: (round(x["sharpe"], 2), round(x["total_return"], 2)) for k, x in n["fixed_variants"].items()})
        print("   gross (0 cost) fixed:", {k: (round(x["sharpe"], 2), round(x["total_return"], 2)) for k, x in e["gross"]["fixed_variants"].items()}, "B&H gross Sh %.2f" % e["gross"]["bench"]["sharpe"])
        print("   1bp sensitivity (NOT a pass route): sel Sh %.3f ret %.3f dSh %.3f CI %s z %.2f folds+ %d/5 label %s | fixed %s" % (e["net_1bp"]["sel"]["sharpe"], e["net_1bp"]["sel"]["total_return"], e["net_1bp"]["boot"]["diff"],
              [round(x, 3) for x in e["net_1bp"]["boot"]["ci95"]], e["net_1bp"]["boot"]["z"], e["net_1bp"]["folds_positive_excess"], e["verdict_1bp_sensitivity_only"]["label"],
              {k: (round(x["sharpe"], 2), round(x["total_return"], 2)) for k, x in e["net_1bp"]["fixed_variants"].items()}))
        print("   break-even per-side cost (bp):", e["breakeven"])
    order = ["PASS", "CANDIDATE-EXPLORATORY", "NO-IMPROVEMENT"]
    res["R4-01"] = dict(per_etf=r41, label=min((r41[s]["verdict"]["label"] for s in ONE), key=order.index))
    print("R4-01 hypothesis label (best of 3 ETFs):", res["R4-01"]["label"])
    # ---- R4-02 / R4-03
    def calendar(kind, specs):
        def rets_fn(c):
            risky = ew_series(R, ix, c); return {k: sim_hold(risky, h, cashr, c) for k, h in specs.items()}
        e = {}
        for lab, mult in (("net", 1), ("net_2x", 2), ("net_1bp", 0.2), ("gross", 0)):
            c = COST * mult; e[lab] = walk(rets_fn(c), ew_series(R, ix, c), ix, c)
        e["verdict"] = judge(e, kind); n = e["net"]; v = e["verdict"]
        print("%s %s: sel Sh %.3f ret %.3f dd %.3f | EW Sh %.3f ret %.3f dd %.3f | dSh %.3f CI %s SE-z %.2f (z_prog %.4f) | folds+ %d/5 | 2x dSh %.3f ret %.3f | DSR %.3f" % (
            kind, v["label"], n["sel"]["sharpe"], n["sel"]["total_return"], n["sel"]["maxdd"], n["bench"]["sharpe"], n["bench"]["total_return"], n["bench"]["maxdd"], n["boot"]["diff"],
            [round(x, 3) for x in n["boot"]["ci95"]], n["boot"]["z"], ZPROG, n["folds_positive_excess"], e["net_2x"]["boot"]["diff"], e["net_2x"]["sel"]["total_return"], n["dsr"]))
        print("   checks", v["protocol_bar_checks"], "kill", v["kill"], "| selected", [f["selected"] for f in n["folds"]])
        print("   fixed variants OOS net:", {k: (round(x["sharpe"], 2), round(x["total_return"], 2), round(x["maxdd"], 2)) for k, x in n["fixed_variants"].items()})
        for f in n["folds"]: print("   fold", f["fold"], f["test"], f["selected"], "ex_ret=%.3f" % f["excess_return"])
        return e
    res["R4-02"] = calendar("R4-02", {"L1K3": tom_hold(ix, 1, 3), "L2K3": tom_hold(ix, 2, 3), "L1K4": tom_hold(ix, 1, 4)})
    res["R4-03"] = calendar("R4-03", {"Nov-Apr": hall_hold(ix, [11, 12, 1, 2, 3, 4]), "Oct-May": hall_hold(ix, [10, 11, 12, 1, 2, 3, 4, 5])})
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
if __name__ == "__main__": main()

