import sys, os, json, importlib.util
import numpy as np, pandas as pd
from math import sqrt
HERE = os.path.dirname(os.path.abspath(__file__))
def _imp(name, path):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
R1 = _imp("fx_r1", os.path.join(HERE, "..", "run.py"))
R2 = _imp("fx_r2", os.path.join(HERE, "..", "round2", "run.py"))
sharpe, tot, maxdd, shape, run_w, at_rebal, ANN, PURGE = R2.sharpe, R2.tot, R2.maxdd, R2.shape, R2.run_w, R2.at_rebal, R2.ANN, R2.PURGE
END = R2.END; ZTHR = 3.6735; BPS = (2, 4, 5)
PAIRS = R1.PAIRS
BASEQ = dict(EURUSD=("EUR", "USD"), GBPUSD=("GBP", "USD"), AUDUSD=("AUD", "USD"), NZDUSD=("NZD", "USD"), USDJPY=("USD", "JPY"),
             USDCAD=("USD", "CAD"), USDCHF=("USD", "CHF"), EURJPY=("EUR", "JPY"), GBPJPY=("GBP", "JPY"), EURGBP=("EUR", "GBP"))

# ---------- features / weights (causal: w[t] uses data <= t) ----------
def w_breakout(p, thr, N, hold=10):
    lr = np.log(p).diff()
    ratio = lr.rolling(20).std() / lr.abs().rolling(20).mean()
    comp = ratio < thr
    up = (p > p.shift(1).rolling(N).max()) & comp
    dn = (p < p.shift(1).rolling(N).min()) & comp
    sig = up.astype(int).values - dn.astype(int).values
    W = np.zeros(sig.shape)
    for j in range(sig.shape[1]):
        pos = 0; age = 0
        for t in range(sig.shape[0]):
            s = sig[t, j]
            if s != 0 and s != pos: pos = s; age = 0
            elif pos != 0:
                age += 1
                if age >= hold: pos = 0
            W[t, j] = pos
    return pd.DataFrame(W / p.shape[1], index=p.index, columns=p.columns)

def w_tsm(p, L):
    m = np.log(p) - np.log(p.shift(L)); return (np.sign(m) / p.shape[1]).where(m.notna(), 0.0)

def w_skew(V, L, k):
    sk = V.pct_change().rolling(L).skew()
    return at_rebal(R2.w_carry(-sk, k), V.index)   # long most negative skew

def w_rev(p, L, k_rerank):
    mom = np.log(p) - np.log(p.shift(L)); n = p.shape[1]
    rk = mom.rank(axis=1, ascending=True)           # 1 = lowest return -> long
    w = ((rk <= 3).astype(float) - (rk > n - 3).astype(float)) / 6.0
    w = w.where(mom.notna(), 0.0)
    m = pd.Series((np.arange(len(p)) % k_rerank) == 0, index=p.index)
    return w.where(m, np.nan).ffill().fillna(0.0)

def pair_carry(rates, idx):
    R = R2.rates_daily(rates, idx)
    return pd.DataFrame({q: (R[b] - R[c]) / 100.0 / ANN for q, (b, c) in BASEQ.items()}).fillna(0.0)

# ---------- stats ----------
def boot(a, b, B=4000, blk=21, seed=7):
    rng = np.random.default_rng(seed); n = len(a); av, bv = a.values, b.values; nb = int(np.ceil(n / blk)); d = []
    for _ in range(B):
        st = rng.integers(0, n - blk, nb); i = (st[:, None] + np.arange(blk)).ravel()[:n]
        x, y = av[i], bv[i]; d.append(x.mean() / x.std() * sqrt(ANN) - y.mean() / y.std() * sqrt(ANN))
    d = np.array(d); return [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))], float(d.std())

def evaluate(tag, variants, W, X, BW, idx, tr0, extra_kill):
    RES = {c: {v: run_w(W[v], X, c) for v in variants} for c in BPS}
    BEN = {c: run_w(BW, X, c) for c in BPS}; ew = BEN[2][1]
    test0 = idx.searchsorted(pd.Timestamp("2010-01-01")); edges = np.linspace(test0, len(idx), 6).astype(int)
    ch = {c: [] for c in BPS}; chg = []; cht = []; folds = []; names = []
    for f in range(5):
        a, b = edges[f], edges[f + 1]; tr = slice(tr0, a - PURGE)
        sc = {v: sharpe(RES[2][v][1].iloc[tr]) for v in variants}
        best = max(sc, key=lambda v: -9 if np.isnan(sc[v]) else sc[v]); te = slice(a + PURGE, b); names.append(best)
        for c in BPS: ch[c].append(RES[c][best][1].iloc[te])
        chg.append(RES[2][best][0].iloc[te]); cht.append(RES[2][best][2].iloc[te])
        s2 = RES[2][best][1].iloc[te]; e = ew.iloc[te]
        folds.append(dict(fold=f, test=[str(idx[a + PURGE].date()), str(idx[b - 1].date())], chosen=str(best), train_sharpe=sc[best],
                          net_ret=tot(s2), ew_ret=tot(e), excess=tot(s2) - tot(e), sharpe=sharpe(s2), ew_sharpe=sharpe(e)))
    cat = {c: pd.concat(ch[c]).fillna(0) for c in BPS}; catg = pd.concat(chg).fillna(0); to = pd.concat(cht)
    s = cat[2]; e = ew.loc[s.index].fillna(0); ci, se = boot(s, e)
    e2 = BEN[4][1].loc[s.index].fillna(0); e5 = BEN[5][1].loc[s.index].fillna(0)
    diff = sharpe(s) - sharpe(e); z = diff / se if se > 0 else float("nan")
    pos = sum(1 for f in folds if f["excess"] > 0); yrs = len(s) / ANN
    st = dict(gross_sharpe=sharpe(catg), net_sharpe=sharpe(s), net_ret=tot(s), gross_ret=tot(catg), maxdd=maxdd(s),
              net_sharpe_2x=sharpe(cat[4]), net_ret_2x=tot(cat[4]), net_sharpe_5bp=sharpe(cat[5]), net_ret_5bp=tot(cat[5]),
              mean_daily_turnover=float(to.mean()), annual_turnover=float(to.mean() * ANN),
              cost_drag_ann_return=float((catg.mean() - s.mean()) * ANN))
    bm = dict(sharpe=sharpe(e), ret=tot(e), maxdd=maxdd(e), sharpe_2x=sharpe(e2), ret_2x=tot(e2), sharpe_5bp=sharpe(e5),
              daily_free_ew_sharpe=sharpe(X.mean(axis=1).loc[s.index]), cost_free_ew_note="daily-rebalanced, zero cost")
    chk = dict(sharpe_ci_gt0=ci[0] > 0, ret_ge_ew=st["net_ret"] >= bm["ret"], dd_ok=st["maxdd"] >= bm["maxdd"] - 0.05,
               survives_2x=(st["net_sharpe_2x"] > bm["sharpe_2x"] and st["net_ret_2x"] >= bm["ret_2x"]),
               folds_ge3=pos >= 3, decisions_ge100=int(len(s) / 21) >= 100)
    kill = extra_kill(dict(diff=diff, diff2x=sharpe(cat[4]) - bm["sharpe_2x"], sh2x=st["net_sharpe_2x"], pos=pos, ci=ci))
    proto = all(chk.values()); killed = any(kill.values())
    verdict = "NO-IMPROVEMENT"
    if proto and not killed: verdict = "PASS" if z >= ZTHR else "CANDIDATE-EXPLORATORY"
    sidetab = [dict(v=str(v), oos_net_sharpe=sharpe(RES[2][v][1].loc[s.index]), oos_gross_sharpe=sharpe(RES[2][v][0].loc[s.index]),
                    oos_net_ret=tot(RES[2][v][1].loc[s.index]), oos_net_sharpe_2x=sharpe(RES[4][v][1].loc[s.index]),
                    mean_daily_turnover=float(RES[2][v][2].loc[s.index].mean())) for v in variants]
    return dict(tag=tag, oos=[str(s.index[0].date()), str(s.index[-1].date())], N=len(variants), folds=folds, strategy=st, benchmark=bm,
                sharpe_diff=diff, sharpe_diff_ci95=ci, sharpe_diff_se=se, z=z, z_threshold=ZTHR, positive_folds=pos, checks=chk,
                kill_fired=kill, protocol_bar_passed=proto, verdict=verdict, every_variant_oos=sidetab), s

def main():
    offline = "--offline" in sys.argv
    spot, rates, hashes = R2.load(offline)
    raw = pd.DataFrame({k: v for k, v in spot.items()})
    p = R1.build_prices(pd.DataFrame({s: spot[s] for s in R1.SER})); p = p.loc[p.index <= END]
    out = dict(data_sha256=hashes, program_N=209, z_threshold=ZTHR); idx = p.index
    print("spot window", idx[0].date(), idx[-1].date(), len(idx))
    ret = p.pct_change(); BW = at_rebal(pd.DataFrame(1.0 / len(PAIRS), index=idx, columns=PAIRS), idx)
    # ---- R3-03
    V3 = [(t, n) for t in (0.6, 0.7, 0.8) for n in (10, 20)]
    W3 = {v: w_breakout(p, *v) for v in V3}
    kill3 = lambda m: dict(diff_lt_0p10=m["diff"] < 0.10, folds_lt3=m["pos"] < 3, diff2x_lt0=m["diff2x"] < 0)
    r_spot, s_spot = evaluate("R3-03 spot-only", V3, W3, ret, BW, idx, 300, kill3)
    carry = pair_carry(rates, idx); Xc = ret + carry
    r_car, s_car = evaluate("R3-03 carry-inclusive", V3, W3, Xc, BW, idx, 300, kill3)
    for r, s in ((r_spot, s_spot), (r_car, s_car)):
        r["corr_tsm21"] = float(s.corr((w_tsm(p, 21).shift(1) * ret).sum(axis=1).loc[s.index]))
        r["corr_tsm63"] = float(s.corr((w_tsm(p, 63).shift(1) * ret).sum(axis=1).loc[s.index]))
    r_spot["mean_active_share_of_days_with_position"] = {str(v): float((W3[v].abs().sum(axis=1) > 0).mean()) for v in V3}
    out["R3-03_spot"] = r_spot; out["R3-03_carry"] = r_car
    # ---- R3-10
    V10 = [(3, 1), (3, 3), (5, 1), (5, 3), (7, 1), (7, 3)]
    W10 = {v: w_rev(p, *v) for v in V10}
    kill10 = lambda m: dict(diff_lt_0p10=m["diff"] < 0.10, sharpe2x_lt0=m["sh2x"] < 0)
    r10, _ = evaluate("R3-10 reversal spot-only", V10, W10, ret, BW, idx, 300, kill10); out["R3-10"] = r10
    # ---- R3-09
    V, Rr, X, diff = R2.prepare(spot, rates); i9 = V.index; BW9 = R2.bench_weights(V)
    V9 = [(L, k) for L in (126, 252, 504) for k in (2, 3)]
    W9 = {v: w_skew(V, *v) for v in V9}
    kill9 = lambda m: dict(diff_lt_0p10=m["diff"] < 0.10, ci_lo_le0=m["ci"][0] <= 0)
    r9, _ = evaluate("R3-09 skew carry-accruing", V9, W9, X, BW9, i9, 520, kill9); out["R3-09"] = r9
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    for k in ("R3-03_spot", "R3-03_carry", "R3-09", "R3-10"):
        r = out[k]; print("\n==", r["tag"], r["oos"], "verdict", r["verdict"])
        print(" strat", {a: round(b, 4) for a, b in r["strategy"].items()}); print(" bench", {a: (round(b, 4) if isinstance(b, float) else b) for a, b in r["benchmark"].items()})
        print(" diff %.3f CI %s se %.3f z %.2f posfolds %d" % (r["sharpe_diff"], [round(x, 3) for x in r["sharpe_diff_ci95"]], r["sharpe_diff_se"], r["z"], r["positive_folds"]))
        print(" checks", r["checks"]); print(" kill", r["kill_fired"])
        for f in r["folds"]: print("  ", f)
        for v in r["every_variant_oos"]: print("  var", v)
        if "corr_tsm21" in r: print(" corr tsm21 %.3f tsm63 %.3f" % (r["corr_tsm21"], r["corr_tsm63"]))

if __name__ == "__main__": main()
