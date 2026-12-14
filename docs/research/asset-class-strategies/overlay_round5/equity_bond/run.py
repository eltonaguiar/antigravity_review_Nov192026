"""Round 5 equity_bond: R_T (Faber SMA210) and R_V (15% vol target) vs B1 (monthly EW) and B2 (matched-vol static blend). Local files only (--offline is the only mode)."""
import sys, os, json, math, hashlib
import numpy as np, pandas as pd
from statistics import NormalDist
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
START_MIN = pd.Timestamp("2004-01-02"); PY = 252; BLOCK = 20; BOOT = 2000; MIN_OBS = 252
Z_BONF = NormalDist().inv_cdf(1 - 0.05 / 242 / 2)
UNIVERSES = {"EQUITY": (["SPY", "QQQ", "IWM", "EFA", "EEM"], 0.0005),
             "EQUITY_SECT": (["XLF", "XLE", "XLK", "XLV", "XLU", "XLP", "XLY", "XLI", "XLB"], 0.0005),
             "BOND": (["TLT", "IEF", "LQD", "AGG", "TIP"], 0.0003)}

def load_px(sym):
    d = pd.read_csv(os.path.join(ROOT, "data_ohlcv", f"{sym}_ohlcv.csv"))
    d.index = pd.to_datetime(d["ts"], unit="s").dt.normalize(); d = d[~d.index.duplicated(keep="last")]
    return d["adjclose"].astype(float)
def load_cash(idx):
    s = pd.to_numeric(pd.read_csv(os.path.join(ROOT, "data_fred", "DTB3.csv"), index_col=0, parse_dates=True).iloc[:, 0], errors="coerce")
    r = s.reindex(idx.union(s.index)).ffill().reindex(idx)
    return (r.shift(1) / 100 / PY).fillna(0.0)

def sharpe(r):
    r = np.asarray(r); sd = r.std(ddof=1); return float(r.mean() / sd * math.sqrt(PY)) if sd > 0 else 0.0
def cagr(r): r = np.asarray(r); return float(np.prod(1 + r) ** (PY / len(r)) - 1)
def maxdd(r): c = np.cumprod(1 + np.asarray(r)); return float((c / np.maximum.accumulate(c) - 1).min())
def month_end(idx):
    m = np.array(idx.month); f = np.zeros(len(idx), bool); f[:-1] = m[:-1] != m[1:]; return f

def simulate(R, cash, T, retarget, cost):
    """R (n,k) asset returns, cash (n,), T (n,k) target risky weights used on retarget days, retarget (n,) bool (weights for day d decided before d).
    Returns net daily returns, turnover (risky), start-of-day risky weights, gross returns."""
    n, k = R.shape; w = np.zeros(k); out = np.zeros(n); gro = np.zeros(n); turn = np.zeros(n); Ws = np.zeros((n, k))
    for d in range(n):
        if retarget[d]:
            t = np.abs(T[d] - w).sum(); turn[d] = t; w = T[d].copy()
        else: t = 0.0
        Ws[d] = w; g = w @ R[d] + (1 - w.sum()) * cash[d]; gro[d] = g; out[d] = g - t * cost
        w = w * (1 + R[d]) / (1 + g)
    return out, turn, Ws, gro

def build(px, cost):
    """returns dict of daily series on the evaluation window for B1, R_T, R_V at given cost; plus metadata."""
    px = px.dropna(how="all"); first = px.apply(lambda s: s.first_valid_index()).max(); px = px.loc[first:].ffill(limit=5)
    R = px.pct_change(); sma = px.rolling(210).mean(); above = (px > sma) & sma.notna()
    ewret = R.mean(axis=1)
    cash_all = load_cash(px.index)
    # B1 on the full history to get EW daily returns for vol20 (cash irrelevant for vol)
    me_all = month_end(px.index); rt_all = np.r_[True, me_all[:-1]]
    k = px.shape[1]; Tew = np.full((len(px), k), 1.0 / k)
    _, _, _, g_all = simulate(R.fillna(0).values, cash_all.values, Tew, rt_all, 0.0)
    vol = pd.Series(g_all, px.index).rolling(20).std() * math.sqrt(PY)
    ok = sma.notna().all(axis=1) & vol.notna() & (px.index >= START_MIN)
    start = px.index[ok.values][0]; ix = px.index[px.index >= start]
    sl = px.index.get_indexer(ix); Rv = R.fillna(0).values[sl]; cashv = cash_all.values[sl]
    me = month_end(ix); rt_m = np.r_[True, me[:-1]]; n = len(ix)
    b1, b1t, Wb, b1g = simulate(Rv, cashv, np.full((n, k), 1.0 / k), rt_m, cost)
    # R_T: decision at month-end close d-1 using the close of d-1 vs SMA(d-1); first day uses day-0's previous close (indicator at ix[0]-1 is available in history)
    ab = above.values.astype(float)[sl]; abprev = np.vstack([above.values.astype(float)[sl[0] - 1:sl[0]], ab[:-1]])
    Tt = abprev / k
    rt_t, tt_t, _, _ = simulate(Rv, cashv, Tt, rt_m, cost)
    # R_V: e_d from EW portfolio vol through d-1
    vprev = vol.shift(1).values[sl]; e = np.minimum(1.0, 0.15 / vprev)
    Tv = Wb * e[:, None]
    rv, tv, Wv, _ = simulate(Rv, cashv, Tv, np.ones(n, bool), cost)
    Wt = np.zeros((n, k))  # R_T start-of-day weights for time-in-market
    _, _, Wt, _ = simulate(Rv, cashv, Tt, rt_m, cost)
    S = lambda a: pd.Series(a, ix)
    return dict(ix=ix, cash=S(cashv), B1=S(b1), RT=S(rt_t), RV=S(rv), turn=dict(B1=S(b1t), RT=S(tt_t), RV=S(tv)),
                mkt=dict(B1=1.0, RT=float(Wt.sum(1).mean()), RV=float(Wv.sum(1).mean())), first_common=str(first.date()), start=str(start.date()), e=S(e))

def causal_blend(o, b1, cash, cost):
    """B2 daily series: w updated each month from data strictly before the month's first day (expanding), min MIN_OBS; returns (B2, w) from burn-in onward."""
    n = len(o); w = np.full(n, np.nan); cur = np.nan; mo = np.array(o.index.month)
    ov = o.values; bv = b1.values
    for d in range(n):
        if d >= MIN_OBS and (d == MIN_OBS or mo[d] != mo[d - 1]):
            so, sb = ov[:d].std(ddof=1), bv[:d].std(ddof=1); cur = min(1.0, so / sb) if sb > 0 else 1.0
        w[d] = cur
    w = pd.Series(w, o.index); dw = w.diff().abs().fillna(0)
    b2 = w * b1 + (1 - w) * cash - dw * cost
    return b2.iloc[MIN_OBS:], w.iloc[MIN_OBS:]

def boot_paired(arrs, B=BOOT, block=BLOCK, seed=11):
    """arrs: dict name-> daily returns (same length). Returns sample indices-based stats dict."""
    n = len(next(iter(arrs.values()))); rng = np.random.default_rng(seed); nb = -(-n // block)
    st = rng.integers(0, n, (B, nb)); ix = ((st[:, :, None] + np.arange(block)) % n).reshape(B, -1)[:, :n]
    out = {}
    for k, a in arrs.items():
        x = np.asarray(a)[ix]; sd = x.std(axis=1, ddof=1)
        sh = np.where(sd > 0, x.mean(axis=1) / sd * math.sqrt(PY), 0.0)
        c = np.cumprod(1 + x, axis=1); dd = (c / np.maximum.accumulate(c, axis=1) - 1).min(axis=1)
        out[k] = (sh, dd)
    return out

def compare(o, ref, b1):
    """o vs ref (B2) Sharpe diff CI/z and P(maxDD shallower); also vs B1."""
    bs = boot_paired(dict(o=o.values, r=ref.values, b=b1.values)); res = {}
    for nm, key in (("vs_B2", "r"), ("vs_B1", "b")):
        d = bs["o"][0] - bs[key][0]; dif = sharpe(o.values) - sharpe((ref if key == "r" else b1).values); se = float(d.std(ddof=1))
        res[nm] = dict(diff=float(dif), ci95=[float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))], se=se, z=float(dif / se) if se > 0 else 0.0,
                       p_dd_shallower=float((bs["o"][1] > bs[key][1]).mean()))
    return res

def stats(r, turn=None, mkt=None):
    r = np.asarray(r); s = dict(sharpe=sharpe(r), cagr=cagr(r), maxdd=maxdd(r), n=len(r), worst20=float((pd.Series(1 + r).rolling(20).apply(np.prod, raw=True) - 1).min()), skew=float(pd.Series(r).skew()))
    s["calmar"] = s["cagr"] / abs(s["maxdd"]) if s["maxdd"] < 0 else None
    if turn is not None: s["turnover_per_year"] = float(np.sum(turn) / (len(r) / PY))
    if mkt is not None: s["time_in_market"] = mkt
    return s

def run_study(uni, rule, rebuilt, cost_mult):
    syms, c0 = UNIVERSES[uni]; cost = c0 * cost_mult; B = rebuilt
    o = B[rule]; b1 = B["B1"]; cash = B["cash"]
    b2, w = causal_blend(o, b1, cash, cost); o_, b1_ = o.loc[b2.index], b1.loc[b2.index]
    per = {"a_pre2010": slice(None, "2009-12-31"), "b_2010plus": slice("2010-01-01", None), "c_full": slice(None, None)}
    out = dict(periods={}, b2_weight=dict(first=float(w.iloc[0]), last=float(w.iloc[-1]), mean=float(w.mean())))
    for pn, sl in per.items():
        ov, bb, b2p = o_.loc[sl], b1_.loc[sl], b2.loc[sl]
        d = dict(overlay=stats(ov, B["turn"][rule].loc[ov.index].values, B["mkt"][rule]), B1=stats(bb, B["turn"]["B1"].loc[bb.index].values, 1.0), B2=stats(b2p, None, float(w.loc[sl].mean())))
        d.update(compare(ov, b2p, bb)); d["dates"] = [str(ov.index[0].date()), str(ov.index[-1].date())]; out["periods"][pn] = d
    # bear windows (2007-10..2009-06) on the same window if present
    bw = slice("2007-10-01", "2009-06-30")
    if len(o_.loc[bw]) > 100: out["bear_2007_2009"] = dict(overlay=maxdd(o_.loc[bw]), B1=maxdd(b1_.loc[bw]), B2=maxdd(b2.loc[bw]))
    else: out["bear_2007_2009"] = "n/a (window before burn-in end)"
    out["bear_2000_2002"] = "n/a (studies start 2004: DTB3)"
    # folds (protocol): w from train portion only, applied to test
    ix = B["ix"]; n = len(ix); tr_end = int(0.35 * n); per_ = (n - tr_end) // 5; emb = 21; fl = []
    for k in range(5):
        a = tr_end + k * per_; b = n if k == 4 else tr_end + (k + 1) * per_; t1 = a - emb
        so, sb = o.iloc[:t1].std(ddof=1), b1.iloc[:t1].std(ddof=1); wf = min(1.0, so / sb)
        te = ix[a:b]; b2f = wf * b1.loc[te] + (1 - wf) * cash.loc[te]; of = o.loc[te]
        fl.append(dict(fold=k + 1, test=[str(te[0].date()), str(te[-1].date())], w=float(wf), sharpe_o=sharpe(of.values), sharpe_b2=sharpe(b2f.values), positive=bool(sharpe(of.values) > sharpe(b2f.values)),
                       maxdd_o=maxdd(of.values), maxdd_b2=maxdd(b2f.values)))
    out["folds"] = fl; out["folds_positive"] = int(sum(f["positive"] for f in fl))
    return out

def verdicts(r1, r2, ):
    a, b, c = (r1["periods"][k] for k in ("a_pre2010", "b_2010plus", "c_full")); c2 = r2["periods"]["c_full"]
    ci_ex = lambda p: p["vs_B2"]["ci95"][0] > 0 or p["vs_B2"]["ci95"][1] < 0
    ci_pos = lambda p: p["vs_B2"]["ci95"][0] > 0
    kill_s = a["vs_B2"]["diff"] < 0 or b["vs_B2"]["diff"] < 0
    base = ci_pos(a) and ci_pos(b) and r1["folds_positive"] >= 3 and c2["vs_B2"]["ci95"][0] > 0
    s = dict(z_full=c["vs_B2"]["z"], z_bar=Z_BONF, ci_a=a["vs_B2"]["ci95"], ci_b=b["vs_B2"]["ci95"], folds_positive=r1["folds_positive"], x2_ci_lo=c2["vs_B2"]["ci95"][0], killed=bool(kill_s))
    s["label"] = "PASS" if (base and c["vs_B2"]["z"] >= Z_BONF) else ("CANDIDATE-EXPLORATORY" if base else "NO-IMPROVEMENT")
    def rc(R, P): return R["periods"][P]["vs_B2"]["p_dd_shallower"] >= 0.95 and R["periods"][P]["overlay"]["cagr"] >= 0.95 * R["periods"][P]["B2"]["cagr"]
    rr = dict(p_dd_a=a["vs_B2"]["p_dd_shallower"], p_dd_b=b["vs_B2"]["p_dd_shallower"], maxdd_a=[a["overlay"]["maxdd"], a["B2"]["maxdd"]], maxdd_b=[b["overlay"]["maxdd"], b["B2"]["maxdd"]],
              cagr_a=[a["overlay"]["cagr"], a["B2"]["cagr"]], cagr_b=[b["overlay"]["cagr"], b["B2"]["cagr"]],
              killed=bool(a["overlay"]["maxdd"] < a["B2"]["maxdd"] or b["overlay"]["maxdd"] < b["B2"]["maxdd"]))
    ok = all(rc(R, P) for R in (r1, r2) for P in ("a_pre2010", "b_2010plus"))
    rr["label"] = "RISK-OVERLAY-CANDIDATE" if ok else "NO-RISK-OVERLAY"
    return dict(OBJ_S=s, OBJ_R=rr)

if __name__ == "__main__":
    res = dict(program_N=242, z_bonferroni=Z_BONF, studies={}, data_sha256={})
    for uni, (syms, c0) in UNIVERSES.items():
        px = pd.concat({s: load_px(s) for s in syms}, axis=1)
        for s in syms: res["data_sha256"][s] = hashlib.sha256(open(os.path.join(ROOT, "data_ohlcv", f"{s}_ohlcv.csv"), "rb").read()).hexdigest()[:16]
        built = {m: build(px, c0 * m) for m in (1.0, 2.0, 0.0)}
        for rule in ("RT", "RV"):
            r1 = run_study(uni, rule, built[1.0], 1.0); r2 = run_study(uni, rule, built[2.0], 2.0); r0 = run_study(uni, rule, built[0.0], 0.0)
            r1["cost_drag_cagr_full"] = r0["periods"]["c_full"]["overlay"]["cagr"] - r1["periods"]["c_full"]["overlay"]["cagr"]
            key = f"{uni}_{rule}"; v = verdicts(r1, r2)
            res["studies"][key] = dict(first_common=built[1.0]["first_common"], eval_start=built[1.0]["start"], net=r1, cost_2x=r2, verdict=v)
            print(key, "start", built[1.0]["start"], "| OBJ-S", v["OBJ_S"]["label"], "z=%.2f" % v["OBJ_S"]["z_full"], "| OBJ-R", v["OBJ_R"]["label"], flush=True)
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print("wrote results.json")
