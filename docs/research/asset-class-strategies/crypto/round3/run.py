import sys, json, hashlib, os
import numpy as np, pandas as pd
D = os.path.dirname(os.path.abspath(__file__))
CR = os.path.abspath(os.path.join(D, ".."))
FD = os.path.join(CR, "round2_funding")
FRED = os.path.abspath(os.path.join(D, "..", "..", "data_fred", "DTB3.csv"))
SYMS = ["BTC", "ETH", "BNB", "XRP", "ADA", "LTC", "LINK", "TRX", "DOGE", "SOL"]
START, END = "2020-09-01", "2026-12-12"
COST = 20.0
Z_PROG = 3.6735
H8 = 8 * 3600 * 1000
DAY = 86400000

# ---------------- data ----------------
def load_close():
    cl, sha = {}, {}
    for s in SYMS:
        p = os.path.join(CR, f"{s}USDT_1d.csv")
        sha[os.path.basename(p)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
        cl[s] = pd.read_csv(p).set_index("date")["close"]
    c = pd.DataFrame(cl); c.index = pd.to_datetime(c.index)
    return c.loc[START:END].dropna(), sha

def load_raw(cutoff_ms=None):
    """raw funding settlements, spot/perp 8h closes. cutoff_ms: keep only info known at that instant (causality test)."""
    f, sp, pp, sha = {}, {}, {}, {}
    for s in SYMS:
        for kind in ("funding", "spot_8h", "perp_8h"):
            p = os.path.join(FD, f"{s}_{kind}.csv")
            sha[os.path.basename(p)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
        a = pd.read_csv(os.path.join(FD, f"{s}_funding.csv")); a["t"] = (np.round(a["t"].values / 60000.0) * 60000).astype("int64")  # settle jitter (ms) rounded to minute
        b = pd.read_csv(os.path.join(FD, f"{s}_spot_8h.csv")).set_index("t")["close"]
        d = pd.read_csv(os.path.join(FD, f"{s}_perp_8h.csv")).set_index("t")["close"]
        if cutoff_ms is not None:
            a = a[a["t"] <= cutoff_ms]
            b = b[b.index + H8 <= cutoff_ms]; d = d[d.index + H8 <= cutoff_ms]   # bar must have closed
        f[s], sp[s], pp[s] = a, b, d
    return f, sp, pp, sha

def to_dt(day_ms):
    return pd.to_datetime(np.asarray(day_ms, dtype="int64") * DAY, unit="ms")

def daily_funding(f, idx):
    """sum of settlements per day; settlement at T belongs to day floor((T-1h)/1d). NaN before first settlement/gaps."""
    out = {}
    for s in SYMS:
        t = f[s]["t"].values.astype("int64")
        if len(t) == 0: out[s] = pd.Series(np.nan, index=idx); continue
        day = (t - 3600000) // DAY
        ser = pd.Series(f[s]["rate"].values, index=to_dt(day)).groupby(level=0).sum()
        out[s] = ser.reindex(idx)
    return pd.DataFrame(out)

def daily_basis(sp, pp, idx):
    out = {}
    for s in SYMS:
        j = pd.concat([sp[s].rename("s"), pp[s].rename("p")], axis=1).dropna()
        if len(j) == 0: out[s] = pd.Series(np.nan, index=idx); continue
        b = j["p"] / j["s"] - 1
        ser = pd.Series(b.values, index=to_dt(b.index.values // DAY)).groupby(level=0).mean()
        out[s] = ser.reindex(idx)
    return pd.DataFrame(out)

def rolling_full(df, n):
    return df.rolling(n, min_periods=n).mean()

def cash_series(idx):
    r = pd.read_csv(FRED); r["observation_date"] = pd.to_datetime(r["observation_date"])
    s = pd.to_numeric(r["DTB3"], errors="coerce"); s.index = r["observation_date"]
    s = s.reindex(pd.date_range(s.index.min(), idx[-1])).ffill()
    return (s.shift(1) / 100 / 252).reindex(idx).ffill().fillna(0.0)   # rate as of t-1 earns t->t+1

# ---------------- engine ----------------
def sim(c, W, rf, cost_bp):
    """W: target weights (NaN = hold/drift, no trade). Cash = 1 - sum(w). returns net, gross, turnover, trade-day flag."""
    r = c.pct_change().shift(-1).fillna(0).values; Wv = W.values; n, m = r.shape
    net = np.zeros(n); gross = np.zeros(n); turn = np.zeros(n); p = np.zeros(m)
    for t in range(n):
        tgt = Wv[t]; msk = ~np.isnan(tgt); newp = np.where(msk, tgt, p)
        tv = np.abs(newp - p).sum(); turn[t] = tv
        g = (newp * r[t]).sum() + (1 - newp.sum()) * rf.values[t]
        gross[t] = g; net[t] = g - tv * cost_bp / 1e4
        p = newp * (1 + r[t]) / (1 + g)
    return pd.Series(net, c.index), pd.Series(gross, c.index), pd.Series(turn, c.index)

def nan_frame(c): return pd.DataFrame(np.nan, index=c.index, columns=c.columns)

def w_ew(c, mode):
    W = nan_frame(c); n = c.shape[1]
    if mode == "monthly":
        first = c.index.to_series().groupby([c.index.year, c.index.month]).head(1).index
        W.loc[first] = 1.0 / n
    W.iloc[0] = 1.0 / n
    return W

def sunday_rows(c): return np.where(c.index.day_of_week == 6)[0]

def pick(c, score, k, ascending=True):
    """Sunday rebalance: hold EW 1/k of the k lowest (ascending) scores among eligible (non-NaN); stable tie-break by column order."""
    W = nan_frame(c); S = score.values
    for i in sunday_rows(c):
        row = W.iloc[i].values.copy(); row[:] = 0.0
        ok = np.where(~np.isnan(S[i]))[0]
        if len(ok):
            vals = S[i][ok] if ascending else -S[i][ok]
            order = ok[np.argsort(vals, kind="stable")][:k]
            row[order] = 1.0 / k
        W.iloc[i] = row
    return W

def w_r304(c, feat, k, sign):  # sign=+1 lowest (hypothesis), -1 highest (sensitivity)
    return pick(c, feat, k, ascending=(sign > 0))

def w_r305(c, L, k):
    return pick(c, c.pct_change(L), k, ascending=True)

def w_r306(c, dfund, q, L):
    lm = rolling_full(dfund, L)
    thr = lm.expanding(min_periods=180).quantile(q / 100.0)
    hi = (lm > thr).fillna(False).values
    tgt = np.where(hi, 0.05, 0.10)
    W = nan_frame(c); prev = np.full(c.shape[1], np.nan)
    for t in range(len(c)):
        ch = ~(tgt[t] == prev)
        row = np.where(ch, tgt[t], np.nan); W.iloc[t] = row
        prev = np.where(ch, tgt[t], prev)
    return W

def build_features(c, f, sp, pp):
    df = daily_funding(f, c.index); db = daily_basis(sp, pp, c.index)
    return df, dict(fund7d=rolling_full(df, 7), fund14d=rolling_full(df, 14), basis7d=rolling_full(db, 7))

def variants_r304(c, feats, sign):
    V = {}
    for k in (3, 5):
        for nm in ("fund7d", "fund14d", "basis7d"): V[f"k{k}_{nm}"] = w_r304(c, feats[nm], k, sign)
    return V
def variants_r305(c):
    return {f"L{L}_k{k}": w_r305(c, L, k) for L in (5, 7, 10) for k in (2, 3)}
def variants_r306(c, df):
    return {f"q{q}_L{L}": w_r306(c, df, q, L) for q in (70, 80, 90) for L in (3, 7)}

# ---------------- stats ----------------
def sharpe(x):
    x = np.asarray(x); s = x.std(ddof=1)
    return float(x.mean() / s * np.sqrt(365)) if s > 0 else 0.0
def tot(x): return float(np.prod(1 + np.asarray(x)) - 1)
def mdd(x):
    e = np.cumprod(1 + np.asarray(x)); return float((e / np.maximum.accumulate(e) - 1).min())
def boot(a, b, B=2000, blk=10, seed=7):
    rng = np.random.default_rng(seed); a = np.asarray(a); b = np.asarray(b); n = len(a); nb = int(np.ceil(n / blk)); out = []
    for _ in range(B):
        idx = (rng.integers(0, n - blk + 1, nb)[:, None] + np.arange(blk)).ravel()[:n]
        out.append(sharpe(a[idx]) - sharpe(b[idx]))
    return np.percentile(out, [2.5, 97.5]).tolist(), float(np.std(out, ddof=1))
def dsr(x, N):
    from math import sqrt
    from statistics import NormalDist
    x = np.asarray(x); n = len(x); sr = x.mean() / x.std(ddof=1)
    sk = ((x - x.mean()) ** 3).mean() / x.std() ** 3; ku = ((x - x.mean()) ** 4).mean() / x.std() ** 4
    nd = NormalDist(); g = 0.5772
    sr0 = sqrt(1 / (n - 1)) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * 2.718281828)))
    z = (sr - sr0) * sqrt(n - 1) / sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(nd.cdf(z))

def walk(c, V, rf, cost_bp, bench, bench_bh, N_prog=209):
    n = len(c); first = 730; emb = 21; nf = 5; edges = np.linspace(first, n, nf + 1).astype(int)
    R = {k: sim(c, w, rf, cost_bp) for k, w in V.items()}
    folds, oos, bo, bb, gro, tr = [], [], [], [], [], []
    for f in range(nf):
        a, b = edges[f], edges[f + 1]; te_end = a - emb
        sc = {k: sharpe(R[k][0].iloc[:te_end].values) for k in V}
        best = max(sc, key=sc.get)
        te = R[best][0].iloc[a:b]; be = bench.iloc[a:b]
        folds.append(dict(fold=f + 1, test=[str(c.index[a].date()), str(c.index[b - 1].date())], selected=best,
                          train_sharpe=sc[best], test_net_sharpe=sharpe(te), test_net_ret=tot(te), ew_ret=tot(be),
                          ew_sharpe=sharpe(be), excess_ret=tot(te) - tot(be)))
        oos.append(te); bo.append(be); bb.append(bench_bh.iloc[a:b]); gro.append(R[best][1].iloc[a:b]); tr.append(R[best][2].iloc[a:b])
    O, B, BH, G, T = pd.concat(oos), pd.concat(bo), pd.concat(bb), pd.concat(gro), pd.concat(tr)
    ci, se = boot(O.values, B.values); ci_bh, se_bh = boot(O.values, BH.values)
    d = sharpe(O) - sharpe(B)
    res = dict(cost_bp=cost_bp, folds=folds, oos_days=len(O), oos_start=str(O.index[0].date()), oos_end=str(O.index[-1].date()),
               oos_net_sharpe=sharpe(O), oos_gross_sharpe=sharpe(G), ew_monthly_sharpe=sharpe(B),
               sharpe_diff=d, sharpe_diff_ci95=ci, sharpe_diff_se=se, z=d / se if se > 0 else 0.0,
               sharpe_diff_vs_BH=sharpe(O) - sharpe(BH), ci95_vs_BH=ci_bh, z_vs_BH=(sharpe(O) - sharpe(BH)) / se_bh,
               oos_net_ret=tot(O), oos_gross_ret=tot(G), ew_monthly_ret=tot(B), bh_ret=tot(BH),
               oos_mdd=mdd(O), ew_monthly_mdd=mdd(B), bh_mdd=mdd(BH),
               folds_positive=sum(1 for x in folds if x["excess_ret"] > 0), dsr_prob_N209=dsr(O.values, N_prog),
               trade_days=int((T > 1e-9).sum()), annual_turnover=float(T.sum() / len(T) * 365), oos_turnover_sum=float(T.sum()))
    res["cost_drag_ret"] = res["oos_gross_ret"] - res["oos_net_ret"]
    return res, R

def full_table(c, V, rf):
    out = {}
    for k, w in V.items():
        nt, gr, tn = sim(c, w, rf, COST); n2, _, _ = sim(c, w, rf, 2 * COST)
        out[k] = dict(gross_sharpe=sharpe(gr), net_sharpe=sharpe(nt), net2x_sharpe=sharpe(n2), net_ret=tot(nt), net2x_ret=tot(n2),
                      net_mdd=mdd(nt), annual_turnover=float(tn.sum() / len(c) * 365))
    return out

def protocol_ok(w):
    return bool(w["sharpe_diff_ci95"][0] > 0 and w["oos_net_ret"] >= w["ew_monthly_ret"] and
                w["oos_mdd"] >= w["ew_monthly_mdd"] - 0.05 and w["folds_positive"] >= 3)

def verdict(h, w1, w2):
    ok = protocol_ok(w1) and protocol_ok(w2) and w1["trade_days"] >= 100
    if h == "R3-06":
        kill = (w1["sharpe_diff"] < 0.10) or (abs(w1["oos_mdd"]) >= abs(w1["ew_monthly_mdd"]))
        kd = dict(sharpe_diff_lt_0_10=w1["sharpe_diff"] < 0.10, maxdd_not_shallower_than_ew=abs(w1["oos_mdd"]) >= abs(w1["ew_monthly_mdd"]))
    else:
        kd = dict(sharpe_diff_lt_0_10=w1["sharpe_diff"] < 0.10, net2x_ret_lt_ew2x=w2["oos_net_ret"] < w2["ew_monthly_ret"])
        kill = any(kd.values())
    if ok and not kill and w1["z"] >= Z_PROG: v = "PASS"
    elif ok and not kill: v = "CANDIDATE-EXPLORATORY"
    else: v = "NO-IMPROVEMENT"
    return v, kill, kd, ok

def usable_window(c, df, feats):
    out = {}
    for s in SYMS:
        d = {}
        fs = df[s].first_valid_index()
        d["first_funding_day_in_daily_window"] = str(fs.date()) if fs is not None else None
        for nm, F in feats.items():
            i = F[s].first_valid_index(); d[nm + "_first_valid"] = str(i.date()) if i is not None else None
        for L in (3, 7):
            lm = rolling_full(df[[s]], L)[s]; i = lm.expanding(min_periods=180).count()
            j = i[i >= 180].index
            d[f"gate_L{L}_first_active"] = str(j[0].date()) if len(j) else None
        out[s] = d
    return out

def main():
    c, shac = load_close(); f, sp, pp, shaf = load_raw(); rf = cash_series(c.index)
    df, feats = build_features(c, f, sp, pp)
    n = len(c); edges = np.linspace(730, n, 6).astype(int)
    out = dict(window=[str(c.index[0].date()), str(c.index[-1].date())], days=n, N_per_hyp=6, program_N=209, z_threshold=Z_PROG,
               data_sha256=dict(**shac, **shaf), oos_window=[str(c.index[edges[0]].date()), str(c.index[-1].date())])
    out["usable_windows"] = usable_window(c, df, feats)
    bm = {cb: sim(c, w_ew(c, "monthly"), rf, cb)[0] for cb in (COST, 2 * COST)}
    bh = {cb: sim(c, w_ew(c, "bh"), rf, cb)[0] for cb in (COST, 2 * COST)}
    free = (c.pct_change().mean(axis=1).shift(-1).fillna(0))
    o0 = edges[0]
    out["benchmarks"] = dict(
        EW_monthly_20bp_full=dict(sharpe=sharpe(bm[COST]), ret=tot(bm[COST]), mdd=mdd(bm[COST])),
        EW_buyhold_entry_20bp_full=dict(sharpe=sharpe(bh[COST]), ret=tot(bh[COST]), mdd=mdd(bh[COST])),
        EW_daily_free_full=dict(sharpe=sharpe(free), ret=tot(free), mdd=mdd(free)),
        EW_monthly_20bp_OOS=dict(sharpe=sharpe(bm[COST].iloc[o0:]), ret=tot(bm[COST].iloc[o0:]), mdd=mdd(bm[COST].iloc[o0:])),
        EW_buyhold_entry_20bp_OOS=dict(sharpe=sharpe(bh[COST].iloc[o0:]), ret=tot(bh[COST].iloc[o0:]), mdd=mdd(bh[COST].iloc[o0:])),
        BTC_buyhold_full=dict(mdd=mdd(c["BTC"].pct_change().shift(-1).fillna(0))))
    H = {"R3-04": variants_r304(c, feats, +1), "R3-05": variants_r305(c), "R3-06": variants_r306(c, df)}
    out["hyp"] = {}
    for h, V in H.items():
        assert len(V) == 6
        w1, R1 = walk(c, V, rf, COST, bm[COST], bh[COST]); w2, _ = walk(c, V, rf, 2 * COST, bm[2 * COST], bh[2 * COST])
        w2["net_ret_vs_EW20bp"] = w2["oos_net_ret"] - w1["ew_monthly_ret"]
        v, kill, kd, ok = verdict(h, w1, w2)
        out["hyp"][h] = dict(variants_full_window_side_table=full_table(c, V, rf), wf_1x=w1, wf_2x=w2,
                             protocol_ok_1x=protocol_ok(w1), protocol_ok_2x=protocol_ok(w2), decisions_ge_100=w1["trade_days"] >= 100,
                             kill_fired=bool(kill), kill_detail={a: bool(b) for a, b in kd.items()}, verdict=v)
    # R3-04 opposite sign: sensitivity only
    Vo = variants_r304(c, feats, -1)
    s1, _ = walk(c, Vo, rf, COST, bm[COST], bh[COST]); s2, _ = walk(c, Vo, rf, 2 * COST, bm[2 * COST], bh[2 * COST])
    out["hyp"]["R3-04"]["opposite_sign_sensitivity_only"] = dict(wf_1x=s1, wf_2x=s2, side_table=full_table(c, Vo, rf), note="not a pass route")
    json.dump(out, open(os.path.join(D, "results.json"), "w"), indent=1, default=float)
    # ---- print ----
    b = out["benchmarks"]; print("OOS window", out["oos_window"], "days", n)
    for k, v in b.items(): print("BENCH", k, {a: round(x, 4) for a, x in v.items()})
    print("USABLE WINDOWS"); [print(" ", s, d) for s, d in out["usable_windows"].items()]
    for h, r in out["hyp"].items():
        print("=====", h, r["verdict"], "kill", r["kill_fired"], r["kill_detail"], "proto1x", r["protocol_ok_1x"], "proto2x", r["protocol_ok_2x"])
        for key in ("wf_1x", "wf_2x"):
            w = r[key]; print(key, {a: (round(x, 4) if isinstance(x, float) else ([round(y, 3) for y in x] if isinstance(x, list) else x)) for a, x in w.items() if a != "folds"})
            for fo in w["folds"]: print("   ", {a: (round(x, 3) if isinstance(x, float) else x) for a, x in fo.items()})
        for k, v in r["variants_full_window_side_table"].items(): print("  side", k, {a: round(x, 3) for a, x in v.items()})
        if "opposite_sign_sensitivity_only" in r:
            s = r["opposite_sign_sensitivity_only"]
            print("  OPPOSITE(1x)", {a: (round(x, 4) if isinstance(x, float) else x) for a, x in s["wf_1x"].items() if a in ("sharpe_diff", "sharpe_diff_ci95", "z", "oos_net_ret", "oos_mdd", "folds_positive", "annual_turnover")})
if __name__ == "__main__": main()
