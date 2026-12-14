"""ROUND 5 overlay study: COMMODITY / FX / CRYPTO x {R_T, R_V}. Local files only. Usage: python run.py --offline"""
import sys, os, json, math
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "commodity_futures", "round4"))
import lowvol_lib as L  # reused helpers, unmodified (cash_returns, mk_sharpe, total, maxdd, bonf_z)

UNIV = {
    "COMMODITY": dict(syms=["GLD", "SLV", "DBC", "USO", "DBA", "DBB", "UNG"], cost=0.0005, ann=252),
    "FX": dict(syms=["FXE", "FXY", "FXA", "FXB", "FXC"], cost=0.0002, ann=252),
    "CRYPTO": dict(syms=["BTC_USD", "ETH_USD"], cost=0.0020, ann=365),
}
ZPROG = L.bonf_z(242)
B, BLOCK = 2000, 21

def load(sym, crypto):
    d = pd.read_csv(os.path.join(ROOT, "data_ohlcv", f"{sym}_ohlcv.csv"))
    d.index = pd.to_datetime(d.ts, unit="s").dt.normalize()
    s = d["adjclose"].astype(float)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    if crypto: s = s.iloc[:-1]  # drop today's partial bar
    return s

def load_px(name):
    u = UNIV[name]; px = pd.concat({s: load(s, name == "CRYPTO") for s in u["syms"]}, axis=1)
    return px

def targets(px, rule, ann):
    """target risky weights for day u using info through u-1 only; reb flag array (True on days weights are reset)."""
    R = px.pct_change()
    avail = px.shift(1).notna()                      # price exists at u-1
    n = avail.sum(axis=1).replace(0, np.nan)
    m = np.array(px.index.month); reb = np.zeros(len(px), bool); reb[1:] = m[1:] != m[:-1]  # first day after a month-end close
    if rule == "B1":
        T = avail.astype(float).div(n, axis=0)
    elif rule == "R_T":
        sma = px.rolling(210).mean()
        on = (px > sma).shift(1).fillna(False)
        T = (avail & on).astype(float).div(n, axis=0)
    elif rule == "R_V":
        rp = R.mean(axis=1, skipna=True)
        vol = rp.rolling(20).std(ddof=1) * math.sqrt(ann)
        e = np.minimum(1.0, 0.15 / vol).shift(1)
        T = avail.astype(float).div(n, axis=0).mul(e, axis=0)
        reb = np.ones(len(px), bool)
    return T.fillna(0.0), reb

def sim(T, R, cashr, reb, cost):
    Tv = T.values; Rv = R.fillna(0).values; cv = cashr.values; k = Tv.shape[1]
    w = np.zeros(k); out = np.zeros(len(T)); turn = np.zeros(len(T)); expo = np.zeros(len(T))
    for u in range(len(T)):
        c = 0.0
        if reb[u]:
            t = np.abs(Tv[u] - w).sum(); turn[u] = t; c = t * cost; w = Tv[u].copy()
        g = float(w @ Rv[u] + (1 - w.sum()) * cv[u]); expo[u] = w.sum()
        out[u] = g - c; w = w * (1 + Rv[u]) / (1 + g)
    return pd.Series(out, T.index), pd.Series(turn, T.index), pd.Series(expo, T.index)

def study_series(name, rule, mult, px=None):
    u = UNIV[name]; px = load_px(name) if px is None else px
    first = max(px.apply(lambda s: s.first_valid_index()).max() if name != "CRYPTO" else px["BTC_USD"].first_valid_index(), pd.Timestamp("2004-01-02"))
    px = px.loc[px.index >= px.index[0]]
    px = px.ffill(limit=5) if name != "CRYPTO" else px
    idx = px.index
    start_pos = idx.get_indexer([first], method="bfill")[0]
    base_cols = px.columns if name != "CRYPTO" else ["BTC_USD"]
    warm_first = max(px[c].first_valid_index() for c in base_cols)
    ev_pos = max(start_pos, px.index.get_loc(warm_first) + 210)
    R = px.pct_change(); cashr = L.cash_returns(idx, u["ann"]); out = {}
    for r in ("B1", rule):
        T, reb = targets(px, r, u["ann"]); out[r] = sim(T, R, cashr, reb, u["cost"] * mult)
    sl = idx[ev_pos:]
    return {k: tuple(s.loc[sl] for s in v) for k, v in out.items()}, cashr.loc[sl], sl

def folds_of(n, embargo=21):
    tr_end = int(0.35 * n); per = (n - tr_end) // 5
    return [(tr_end + k * per - embargo, tr_end + k * per, n if k == 4 else tr_end + (k + 1) * per) for k in range(5)]

def b2_weights(ov, b1, n):
    """w per fold from TRAIN slices only: vol(overlay)/vol(B1), clipped to [0,1]."""
    out = []
    for t1, a, b in folds_of(n):
        tr_o = np.asarray(ov)[:t1]; tr_b = np.asarray(b1)[:t1]
        w = tr_o.std(ddof=1) / tr_b.std(ddof=1) if tr_b.std(ddof=1) > 0 else 1.0
        out.append(float(min(1.0, max(0.0, w))))
    return out

def oos_frame(ov, b1, cash):
    """concatenated test-fold series (index-aligned) for overlay, B1, B2 + per-fold bounds"""
    n = len(ov); ws = b2_weights(ov.values, b1.values, n); parts = []; fb = []
    for (t1, a, b), w in zip(folds_of(n), ws):
        sl = slice(a, b); b2 = w * b1.iloc[sl] + (1 - w) * cash.iloc[sl]
        parts.append(pd.DataFrame(dict(ov=ov.iloc[sl], b1=b1.iloc[sl], b2=b2))); fb.append((a, b, w))
    return pd.concat(parts), ws

def metrics(r, ann, turn=None, expo=None):
    r = np.asarray(r); n = len(r); eq = np.prod(1 + r); cagr = eq ** (ann / n) - 1; md = L.maxdd(r)
    d = dict(sharpe=L.mk_sharpe(ann)(r), cagr=float(cagr), maxdd=md, calmar=float(cagr / abs(md)) if md < 0 else None,
             worst20d=float((pd.Series(1 + r).rolling(20).apply(np.prod, raw=True) - 1).min()), skew=float(pd.Series(r).skew()), n=n)
    if turn is not None: d["turnover_per_yr"] = float(np.asarray(turn).sum() / (n / ann))
    if expo is not None: d["time_in_market"] = float(np.mean(np.asarray(expo) > 1e-9)); d["avg_exposure"] = float(np.mean(expo))
    return d

def boot2(a, b, ann, seed=7):
    """paired block bootstrap: Sharpe diff (a-b) CI/SE/z and P(maxDD of a shallower than b)."""
    sh = L.mk_sharpe(ann); rng = np.random.default_rng(seed); a = np.asarray(a); b = np.asarray(b); n = len(a); nb = -(-n // BLOCK)
    ds = []; sh_dd = 0
    for _ in range(B):
        st = rng.integers(0, n, nb); ix = ((st[:, None] + np.arange(BLOCK)) % n).ravel()[:n]
        ds.append(sh(a[ix]) - sh(b[ix])); sh_dd += L.maxdd(a[ix]) > L.maxdd(b[ix])
    ds = np.array(ds); dif = sh(a) - sh(b); se = float(ds.std(ddof=1))
    return dict(diff=float(dif), ci95=[float(np.percentile(ds, 2.5)), float(np.percentile(ds, 97.5))], se=se, z=float(dif / se) if se > 0 else 0.0, p_dd_shallower=float(sh_dd / B))

def period_eval(name, rule, mult, ser, cash, sl, period):
    ann = UNIV[name]["ann"]
    if period == "c": mask = np.ones(len(sl), bool)
    elif name == "CRYPTO":
        mid = sl[len(sl) // 2]; mask = (sl < mid) if period == "a" else (sl >= mid)
    else:
        mask = (sl < pd.Timestamp("2010-01-01")) if period == "a" else (sl >= pd.Timestamp("2010-01-01"))
    if mask.sum() < 150: return dict(empty=True, n=int(mask.sum()))
    ov, ovt, ove = [s.loc[sl[mask]] for s in ser[rule]]; b1, b1t, b1e = [s.loc[sl[mask]] for s in ser["B1"]]; c = cash.loc[sl[mask]]
    fr, ws = oos_frame(ov, b1, c); n = len(ov)
    # turnover/exposure for OOS days only
    keep = fr.index
    res = dict(empty=False, sample=[str(sl[mask][0].date()), str(sl[mask][-1].date())], n_days=int(mask.sum()), n_oos=len(fr), b2_w=ws,
               overlay=metrics(fr.ov, ann, ovt.loc[keep], ove.loc[keep]), B1=metrics(fr.b1, ann, b1t.loc[keep], b1e.loc[keep]), B2=metrics(fr.b2, ann),
               vs_B2=boot2(fr.ov.values, fr.b2.values, ann), vs_B1=boot2(fr.ov.values, fr.b1.values, ann))
    fd = []; sh = L.mk_sharpe(ann); pos = 0; off = 0
    for (t1, a, b) in folds_of(n):
        m = b - a; seg = fr.iloc[off:off + m]; off += m
        d = sh(seg.ov) - sh(seg.b2); fd.append(float(d)); pos += d > 0
    res["fold_sharpe_diff_vs_B2"] = fd; res["folds_positive"] = int(pos)
    return res

def verdicts(P1, P2):
    a, b, c = P1["a"], P1["b"], P1["c"]; a2, b2_ = P2["a"], P2["b"]
    out = {}
    if a.get("empty") or b.get("empty"): return dict(OBJ_S="N/A (period empty)", OBJ_R="N/A (period empty)")
    ci_a = a["vs_B2"]["ci95"][0] > 0; ci_b = b["vs_B2"]["ci95"][0] > 0
    s2x = (not (a2.get("empty") or b2_.get("empty"))) and P2["c"]["vs_B2"]["ci95"][0] > 0
    zok = c["vs_B2"]["z"] >= ZPROG; f3 = c["folds_positive"] >= 3
    prot = ci_a and ci_b and f3 and s2x and c["vs_B2"]["ci95"][0] > 0
    killS = a["vs_B2"]["diff"] < 0 or b["vs_B2"]["diff"] < 0
    out["OBJ_S"] = "PASS" if (zok and ci_a and ci_b and f3 and s2x) else ("CANDIDATE-EXPLORATORY" if prot else "NO-IMPROVEMENT")
    out["OBJ_S_checks"] = dict(z_full=c["vs_B2"]["z"], z_ge_bonf=zok, ci_excl0_a=ci_a, ci_excl0_b=ci_b, folds_ge3=f3, survives_2x=s2x, kill_diff_lt0_in_a_or_b=killS)
    def cg(p): return p["overlay"]["cagr"] >= p["B2"]["cagr"] - 0.05 * abs(p["B2"]["cagr"])
    r1 = a["vs_B2"]["p_dd_shallower"] >= 0.95 and b["vs_B2"]["p_dd_shallower"] >= 0.95
    r2 = cg(a) and cg(b)
    r3 = (not (a2.get("empty") or b2_.get("empty"))) and a2["vs_B2"]["p_dd_shallower"] >= 0.95 and b2_["vs_B2"]["p_dd_shallower"] >= 0.95 and cg(a2) and cg(b2_)
    killR = a["overlay"]["maxdd"] < a["B2"]["maxdd"] or b["overlay"]["maxdd"] < b["B2"]["maxdd"]
    out["OBJ_R"] = "RISK-OVERLAY-CANDIDATE" if (r1 and r2 and r3) else "NO-IMPROVEMENT"
    out["OBJ_R_checks"] = dict(p_dd_ge95_both=r1, cagr_ge_0p95_B2_both=r2, survives_2x=r3, kill_maxdd_deeper_in_a_or_b=killR)
    return out

def main():
    results = dict(program_N=242, bonferroni_z=ZPROG, studies={}); 
    for name in UNIV:
        px = load_px(name)
        info = {s: [str(px[s].first_valid_index().date()), int(px[s].notna().sum())] for s in px.columns}
        for rule in ("R_T", "R_V"):
            key = f"{name}_{rule}"; P = {}
            for lab, mult in (("net", 1.0), ("net_2x", 2.0), ("gross", 0.0)):
                ser, cash, sl = study_series(name, rule, mult, px)
                P[lab] = {p: period_eval(name, rule, mult, ser, cash, sl, p) for p in "abc"}
            v = verdicts(P["net"], P["net_2x"])
            # cost drag (full OOS cagr gross-net) and bear window
            drag = P["gross"]["c"]["overlay"]["cagr"] - P["net"]["c"]["overlay"]["cagr"]
            ser, cash, sl = study_series(name, rule, 1.0, px); bear = None
            w0, w1 = pd.Timestamp("2007-10-09"), pd.Timestamp("2009-03-09")
            if name == "COMMODITY" and sl[0] <= w0:
                m = (sl >= w0) & (sl <= w1); ovb = ser[rule][0].loc[sl[m]]; b1b = ser["B1"][0].loc[sl[m]]
                bear = dict(window=[str(w0.date()), str(w1.date())], overlay_maxdd=L.maxdd(ovb), B1_maxdd=L.maxdd(b1b))
            elif name == "COMMODITY": bear = f"window starts {sl[0].date()}, only partly covered; overlay evaluation begins after 210d warm-up"
            results["studies"][key] = dict(universe=name, rule=rule, data=info, eval_start=str(sl[0].date()), eval_end=str(sl[-1].date()), ann=UNIV[name]["ann"], cost=UNIV[name]["cost"],
                                           verdict=v, cost_drag_cagr_full=drag, bear_2007_09=bear, results=P)
            print(f"== {key} eval {sl[0].date()}..{sl[-1].date()} -> OBJ-S {v['OBJ_S']} | OBJ-R {v['OBJ_R']}")
            for p in "abc":
                q = P["net"][p]
                if q.get("empty"): print(f"  ({p}) empty n={q['n']}"); continue
                print(f"  ({p}) {q['sample'][0]}..{q['sample'][1]} oos={q['n_oos']} dSharpe vs B2 {q['vs_B2']['diff']:+.3f} CI[{q['vs_B2']['ci95'][0]:+.3f},{q['vs_B2']['ci95'][1]:+.3f}] z={q['vs_B2']['z']:+.2f} | "
                      f"maxDD ov {q['overlay']['maxdd']:.3f} B2 {q['B2']['maxdd']:.3f} B1 {q['B1']['maxdd']:.3f} P={q['vs_B2']['p_dd_shallower']:.3f} | CAGR ov {q['overlay']['cagr']:.3f} B2 {q['B2']['cagr']:.3f}")
    json.dump(results, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)

if __name__ == "__main__":
    if "--offline" not in sys.argv: print("note: always offline (local files only)")
    main()
