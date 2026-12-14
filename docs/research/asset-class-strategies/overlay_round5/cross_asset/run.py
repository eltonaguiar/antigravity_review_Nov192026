"""Round 5 CROSS-ASSET overlay study (paper only). python run.py --offline  (local files only)."""
import os, sys, json, math, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "commodity_futures", "round4"))
import lowvol_lib as L  # unmodified helper reuse (cash_returns, boot, bonf_z, sharpe...)

UNIV = "SPY EFA EEM TLT IEF LQD GLD DBC VNQ FXE".split()
PY = 252; COST = 0.0005; WARM = 228; VT = 0.15; EMB = 21; TRAIN_FRAC = 0.35; B = 2000
Z_BONF = L.bonf_z(242)
sharpe = L.mk_sharpe(PY)

def load_px(syms=UNIV):
    cols = {}; miss = []; shas = {}
    for s in syms:
        p = os.path.join(ROOT, "data_ohlcv", f"{s}_ohlcv.csv")
        if not os.path.exists(p): miss.append(s); continue
        d = pd.read_csv(p); shas[s] = hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
        ix = pd.to_datetime(d.ts, unit="s").dt.normalize()
        sr = pd.Series(d.adjclose.values, index=ix); cols[s] = sr[~sr.index.duplicated(keep="last")]
    px = pd.DataFrame(cols).sort_index()
    return px, miss, shas

def month_end(idx):
    m = np.array(idx.month); f = np.zeros(len(idx), bool); f[:-1] = m[:-1] != m[1:]; return f

def base_weights(R, kind):
    k = R.shape[1]
    if kind == "EW": return pd.DataFrame(1.0 / k, index=R.index, columns=R.columns)
    iv = 1.0 / R.rolling(60).std(); return iv.div(iv.sum(axis=1), axis=0)

def sim(R, cashr, T, flags, cost):
    """R,T: n x k arrays; cashr n. Trade at close j to T[j] if flags[j]; earn from j+1. Returns net, gross, turnover, held risky weight, post-trade weights."""
    n, k = R.shape; w = np.zeros(k); net = np.zeros(n); gr = np.zeros(n); tn = np.zeros(n); hw = np.zeros(n); post = np.zeros((n, k))
    for j in range(n):
        pr = np.nan_to_num(R[j]); hw[j] = w.sum(); g = w @ pr + (1 - w.sum()) * cashr[j]; gr[j] = g; net[j] = g
        w = w * (1 + pr) / (1 + g)
        if flags[j]:
            tgt = np.nan_to_num(T[j]); t = np.abs(tgt - w).sum(); tn[j] = t; net[j] -= t * cost; w = tgt.copy()
        post[j] = w
    return net, gr, tn, hw, post

def build(px, wt, rule, cmult=1.0):
    """returns dict of series aligned on evaluated index (after warm-up): ov (overlay net), b1 (net), cash, etc."""
    px = px.dropna(); R = px.pct_change(); idx = px.index; n = len(idx)
    cashr = L.cash_returns(idx, PY).values
    BW = base_weights(R, wt).values; me = month_end(idx)
    E = WARM; p0 = 61
    flagsB = me.copy(); flagsB[p0] = True; flagsB[E] = True
    Rv = R.values; cost = COST * cmult
    sl = slice(p0, None)
    # B1 on rows p0..
    b1n, b1g, b1t, b1h, b1post = sim(Rv[sl], cashr[sl], BW[sl], flagsB[sl], cost)
    if rule == "T":
        sma = px.rolling(210).mean(); sig = (px > sma).astype(float).values
        T = BW * sig; ovn, ovg, ovt, ovh, _ = sim(Rv[sl], cashr[sl], T[sl], flagsB[sl], cost)
    else:
        gs = pd.Series(b1g); vol = gs.rolling(20).std() * math.sqrt(PY)
        e = np.minimum(1.0, VT / vol).fillna(0.0).values
        T = b1post * e[:, None]; ovn, ovg, ovt, ovh, _ = sim(Rv[sl], cashr[sl], T, np.ones(n - p0, bool), cost)
    ix = idx[sl]; keep = np.arange(len(ix)) > (E - p0)  # evaluated rows strictly after anchor E
    S = lambda a: pd.Series(a, ix).iloc[keep]
    return dict(ov=S(ovn), b1=S(b1n), cash=S(cashr[sl]), ov_turn=S(ovt), b1_turn=S(b1t), ov_hw=S(ovh), b1_hw=S(b1h), ov_g=S(ovg))

def b2_series(b1, cash, wgt): return wgt * b1 + (1 - wgt) * cash

def fold_bounds(n):
    tr = int(TRAIN_FRAC * n); per = (n - tr) // 5
    return [(tr + k * per, n if k == 4 else tr + (k + 1) * per) for k in range(5)]

def oos_b2(d):
    """returns concatenated OOS (overlay, b1, b2) and per-fold info; w from train only"""
    ix = d["ov"].index; n = len(ix); O = []; Bm = []; B2 = []; info = []
    for k, (a, b) in enumerate(fold_bounds(n)):
        tr = slice(0, a - EMB); w = min(1.0, d["ov"].iloc[tr].std() / d["b1"].iloc[tr].std())
        te = slice(a, b); o = d["ov"].iloc[te]; b1 = d["b1"].iloc[te]; b2 = b2_series(b1, d["cash"].iloc[te], w)
        O.append(o); Bm.append(b1); B2.append(b2)
        info.append(dict(fold=k + 1, test=[str(o.index[0].date()), str(o.index[-1].date())], w=float(w), sharpe_ov=sharpe(o.values), sharpe_b2=sharpe(b2.values), sharpe_b1=sharpe(b1.values)))
    return pd.concat(O), pd.concat(Bm), pd.concat(B2), info

def cagr(r): r = np.asarray(r); return float(np.prod(1 + r) ** (PY / len(r)) - 1)
def worst20(r): c = pd.Series(1 + np.asarray(r)).rolling(20).apply(np.prod, raw=True) - 1; return float(c.min())
def metrics(r, turn=None, hw=None):
    r = np.asarray(r); m = dict(sharpe=sharpe(r), cagr=cagr(r), maxdd=L.maxdd(r)); m["calmar"] = m["cagr"] / abs(m["maxdd"]) if m["maxdd"] < 0 else None
    m["worst20d"] = worst20(r); m["skew"] = float(pd.Series(r).skew())
    if turn is not None: m["turnover_per_yr"] = float(np.sum(turn) / (len(r) / PY)); m["cost_drag_per_yr"] = m["turnover_per_yr"] * COST
    if hw is not None: m["frac_in_market"] = float(np.mean(hw))
    return m

def boot_dd(a, b, B=B, block=21, seed=11):
    rng = np.random.default_rng(seed); a = np.asarray(a); b = np.asarray(b); n = len(a); nb = -(-n // block); wins = 0.0
    for lo in range(0, B, 250):
        m = min(250, B - lo); st = rng.integers(0, n, (m, nb)); ix = ((st[:, :, None] + np.arange(block)) % n).reshape(m, -1)[:, :n]
        def dd(x):
            c = np.cumprod(1 + x[ix], axis=1); return (c / np.maximum.accumulate(c, axis=1)).min(axis=1) - 1
        wins += float((dd(a) > dd(b)).sum())
    return wins / B

def period_eval(ov, b1, b2, label, flag=""):
    ov = ov.values if hasattr(ov, "values") else ov; b1v = b1.values; b2v = b2.values
    bs2 = L.boot(ov, b2v, sharpe, B=B); bs1 = L.boot(ov, b1v, sharpe, B=B)
    return dict(label=label, n=len(ov), note=flag, ov=metrics(ov), b1=metrics(b1v), b2=metrics(b2v), sharpe_diff_vs_B2=bs2, sharpe_diff_vs_B1=bs1,
                p_dd_shallower_vs_B2=boot_dd(ov, b2v), cagr_ratio_vs_B2=float((1 + cagr(ov)) / (1 + cagr(b2v)) if False else cagr(ov) / cagr(b2v) if cagr(b2v) != 0 else float("nan")))

def sub_study(d, cuts):
    """cuts: list of (label, lo, hi). First segment B2 weight in-sample (flagged); later segments use the weight from the previous segment's train."""
    out = []; w_prev = None
    for i, (lab, lo, hi) in enumerate(cuts):
        s = slice(lo, hi); ov = d["ov"].iloc[s]; b1 = d["b1"].iloc[s]; ca = d["cash"].iloc[s]
        if i == 0 or w_prev is None:
            w = min(1.0, ov.std() / b1.std()); note = "B2 weight in-sample (no earlier data; favours B2)"
        else: w = w_prev; note = "B2 weight from previous segment (train only)"
        if i == 0: w_prev = w
        r = period_eval(ov, b1, b2_series(b1, ca, w), lab, note); r["b2_w"] = float(w); out.append(r)
    return out

def crisis(d, w):
    ix = d["ov"].index; lo, hi = pd.Timestamp("2007-10-09"), pd.Timestamp("2009-03-09"); m = (ix >= lo) & (ix <= hi)
    if m.sum() < 60: return dict(note="crisis window not covered", n=int(m.sum()))
    ov = d["ov"][m]; b1 = d["b1"][m]; b2 = b2_series(b1, d["cash"][m], w)
    return dict(n=int(m.sum()), start=str(ov.index[0].date()), ov_maxdd=L.maxdd(ov.values), b1_maxdd=L.maxdd(b1.values), b2_maxdd=L.maxdd(b2.values), b2_w=float(w),
                p_dd_shallower_vs_B2=boot_dd(ov.values, b2.values), ov_total=L.total(ov.values), b2_total=L.total(b2.values), b1_total=L.total(b1.values))

def study(px, wt, rule):
    name = f"{wt}-R_{rule}"; res = dict(name=name, wt=wt, rule=rule)
    D = {m: build(px, wt, rule, m) for m in (1.0, 2.0)}
    for lab, m in (("net", 1.0), ("net_2x", 2.0)):
        d = D[m]; ix = d["ov"].index; n = len(ix); mid = n // 2
        O, B1, B2, info = oos_b2(d)
        c = dict(n=len(O), start=str(O.index[0].date()), end=str(O.index[-1].date()), ov=metrics(O.values), b1=metrics(B1.values), b2=metrics(B2.values),
                 sharpe_diff_vs_B2=L.boot(O.values, B2.values, sharpe, B=B), sharpe_diff_vs_B1=L.boot(O.values, B1.values, sharpe, B=B), folds=info,
                 folds_positive=int(sum(f["sharpe_ov"] > f["sharpe_b2"] for f in info)))
        mids = [("a_first_half", 0, mid), ("b_second_half", mid, n)]
        pre = int((ix < pd.Timestamp("2010-01-01")).sum()); sides = [("pre2010", 0, pre), ("2010plus", pre, n)]
        res[lab] = dict(c_oos=c, subperiods=sub_study(d, mids), side_pre2010=sub_study(d, sides) if pre > 120 else [], crisis=crisis(d, sub_study(d, mids)[0]["b2_w"]),
                        sample=[str(ix[0].date()), str(ix[-1].date())], mid_date=str(ix[mid].date()))
        if lab == "net":
            res["full_sample_ov"] = metrics(d["ov"].values, d["ov_turn"].values, d["ov_hw"].values); res["full_sample_b1"] = metrics(d["b1"].values, d["b1_turn"].values, d["b1_hw"].values)
    # verdicts
    n_, x_ = res["net"], res["net_2x"]; a, b = n_["subperiods"]; a2, b2_ = x_["subperiods"]
    ci_ok = lambda p: p["sharpe_diff_vs_B2"]["ci95"][0] > 0
    s_checks = dict(z_full_ge_bonf=n_["c_oos"]["sharpe_diff_vs_B2"]["z"] >= Z_BONF, ci_excl0_a=ci_ok(a), ci_excl0_b=ci_ok(b), folds_ge3=n_["c_oos"]["folds_positive"] >= 3,
                    survives_2x=x_["c_oos"]["sharpe_diff_vs_B2"]["ci95"][0] > 0)
    s_kill = a["sharpe_diff_vs_B2"]["diff"] < 0 or b["sharpe_diff_vs_B2"]["diff"] < 0
    s_prot = all(v for k, v in s_checks.items() if k != "z_full_ge_bonf")
    res["OBJ_S"] = dict(label="PASS" if all(s_checks.values()) else ("CANDIDATE-EXPLORATORY" if s_prot else "NO-IMPROVEMENT"), checks=s_checks, killed=bool(s_kill), z_bar=Z_BONF)
    rc = lambda p: p["p_dd_shallower_vs_B2"] >= 0.95 and p["cagr_ratio_vs_B2"] >= 0.95
    r_checks = dict(base_a=rc(a), base_b=rc(b), x2_a=rc(a2), x2_b=rc(b2_))
    r_kill = a["ov"]["maxdd"] < a["b2"]["maxdd"] or b["ov"]["maxdd"] < b["b2"]["maxdd"]
    res["OBJ_R"] = dict(label="RISK-OVERLAY-CANDIDATE" if all(r_checks.values()) else "NO-IMPROVEMENT", checks=r_checks, killed=bool(r_kill))
    return res

def sixty_forty(px):
    p = px[["SPY", "IEF"]].dropna(); R = p.pct_change(); idx = p.index; cashr = L.cash_returns(idx, PY).values
    T = np.tile([0.6, 0.4], (len(idx), 1)); fl = month_end(idx); fl[0] = True
    net = sim(R.values, cashr, T, fl, COST)[0]; return pd.Series(net, idx)

def main():
    px, miss, shas = load_px(); print("missing:", miss, "| first common date:", px.dropna().index[0].date(), "| last:", px.index[-1].date())
    pxc = px.dropna(); res = dict(universe=UNIV, missing=miss, sha256_16=shas, N_program=242, z_bonferroni=Z_BONF, common_start=str(pxc.index[0].date()), studies={})
    for wt in ("EW", "IV"):
        for rule in ("T", "V"):
            r = study(px, wt, rule); res["studies"][r["name"]] = r
            print(r["name"], "OBJ-S", r["OBJ_S"]["label"], "OBJ-R", r["OBJ_R"]["label"], "| OOS diff vs B2", round(r["net"]["c_oos"]["sharpe_diff_vs_B2"]["diff"], 3), "z", round(r["net"]["c_oos"]["sharpe_diff_vs_B2"]["z"], 2), flush=True)
    # 60/40 over each study's evaluated window (EW-T sample; same dates for all)
    sf = sixty_forty(px); d0 = build(px, "EW", "T"); ix = d0["ov"].index; n = len(ix); sf = sf.loc[ix]; cash = d0["cash"]
    res["sixty_forty"] = dict(note="60% SPY/40% IEF monthly rebalanced 5bp; side benchmark, not a trial",
        full=metrics(sf.values), a_first_half=metrics(sf.iloc[: n // 2].values), b_second_half=metrics(sf.iloc[n // 2:].values))
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    write_result(res)

def f(x, p=2): return "n/a" if x is None else f"{x:.{p}f}"
def write_result(res):
    S = res["studies"]; any_ = next(iter(S.values())); L_ = []
    L_.append("# ROUND 5 CROSS-ASSET overlay result (paper only; risk objective, NOT alpha)")
    L_.append(f"Universe {','.join(res['universe'])}; missing: {res['missing'] or 'none'}. Common start {res['common_start']}; evaluated {any_['net']['sample'][0]}..{any_['net']['sample'][1]} (midpoint {any_['net']['mid_date']}).")
    L_.append("PRE-2010 COVERAGE IS SHORT (~3 yrs: 2007-2009 only). Program N=242, Bonferroni z=%.4f. Costs 5bp/side (2x=10bp). B2 for first half is IN-SAMPLE weight (favours B2)." % res["z_bonferroni"])
    L_.append("")
    L_.append("| study | OBJ-S | OBJ-R | OOS dSh vs B2 [CI] z | vs B1 dSh z | folds+ | 2x CI lo |"); L_.append("|---|---|---|---|---|---|---|")
    for k, r in S.items():
        c = r["net"]["c_oos"]; d2 = c["sharpe_diff_vs_B2"]; d1 = c["sharpe_diff_vs_B1"]
        L_.append(f"| {k} | {r['OBJ_S']['label']} | {r['OBJ_R']['label']} | {f(d2['diff'],3)} [{f(d2['ci95'][0],3)},{f(d2['ci95'][1],3)}] z={f(d2['z'])} | {f(d1['diff'],3)} z={f(d1['z'])} | {c['folds_positive']}/5 | {f(r['net_2x']['c_oos']['sharpe_diff_vs_B2']['ci95'][0],3)} |")
    L_.append(""); L_.append("## Midpoint sub-periods: Sharpe diff vs B2 [CI]; maxDD overlay / B2 / B1; P(dd shallower); CAGR ov/B2")
    L_.append("| study | per | dSh B2 [CI] | maxDD ov/B2/B1 | P(dd<) | CAGR ov/B2 | ov Sh/B2 Sh |"); L_.append("|---|---|---|---|---|---|---|")
    for k, r in S.items():
        for p in r["net"]["subperiods"]:
            d = p["sharpe_diff_vs_B2"]
            L_.append(f"| {k} | {p['label'][:1]} n={p['n']} | {f(d['diff'],3)} [{f(d['ci95'][0],2)},{f(d['ci95'][1],2)}] | {f(p['ov']['maxdd']*100,1)}/{f(p['b2']['maxdd']*100,1)}/{f(p['b1']['maxdd']*100,1)} | {f(p['p_dd_shallower_vs_B2'],3)} | {f(p['ov']['cagr']*100,1)}/{f(p['b2']['cagr']*100,1)} | {f(p['ov']['sharpe'])}/{f(p['b2']['sharpe'])} |")
    L_.append(""); L_.append("## 2007-10..2009-03 crisis maxDD (ov / B2 / B1, P(ov shallower than B2))")
    for k, r in S.items():
        c = r["net"]["crisis"]
        L_.append(f"- {k}: " + (f"{f(c['ov_maxdd']*100,1)}% / {f(c['b2_maxdd']*100,1)}% / {f(c['b1_maxdd']*100,1)}%, P={f(c['p_dd_shallower_vs_B2'],3)}, total ov {f(c['ov_total']*100,1)}% B2 {f(c['b2_total']*100,1)}% (n={c['n']})" if "ov_maxdd" in c else c["note"]))
    L_.append(""); L_.append("## Full-sample stats (overlay | B1): Sharpe CAGR maxDD Calmar turn/yr costdrag/yr inMkt worst20d skew")
    for k, r in S.items():
        o, b = r["full_sample_ov"], r["full_sample_b1"]
        fm = lambda m: f"{f(m['sharpe'])} {f(m['cagr']*100,1)}% {f(m['maxdd']*100,1)}% {f(m['calmar'])} {f(m['turnover_per_yr'])} {f(m['cost_drag_per_yr']*100,2)}% {f(m['frac_in_market'])} {f(m['worst20d']*100,1)}% {f(m['skew'])}"
        L_.append(f"- {k}: {fm(o)} | {fm(b)}")
    L_.append(""); L_.append("## Side benchmark 60/40 SPY/IEF monthly (not a trial): Sharpe / CAGR / maxDD")
    for nm in ("full", "a_first_half", "b_second_half"):
        m = res["sixty_forty"][nm]; L_.append(f"- {nm}: {f(m['sharpe'])} / {f(m['cagr']*100,1)}% / {f(m['maxdd']*100,1)}%")
    L_.append(""); L_.append("OBJ-S PASS needs z>=bar AND CI>0 in both halves AND >=3/5 folds AND 2x survival; OBJ-R needs P(dd<)>=0.95 and CAGR>=0.95xB2 in both halves at 1x and 2x. See results.json for pre-2010/2010+ side tables and checks.")
    open(os.path.join(HERE, "RESULT.md"), "w").write("\n".join(L_) + "\n")

if __name__ == "__main__":
    main()
