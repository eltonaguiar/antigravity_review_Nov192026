import sys, json, hashlib, time, os, urllib.request
import numpy as np, pandas as pd
D = os.path.dirname(os.path.abspath(__file__))
FRED = os.path.join(D, "..", "..", "data_fred", "DTB3.csv")
SYMS = ["BTC","ETH","BNB","SOL","XRP","ADA","DOGE","LTC","LINK","TRX"]
H8 = 8 * 3600 * 1000
PPY = 1095
COST = 0.0020  # per unit |delta weight|: 4 legs x 10bp per round trip = 20bp per entry or exit

def _get(u):
    last = None
    for _ in range(2):
        try:
            return json.load(urllib.request.urlopen(u, timeout=30))
        except Exception as e:
            last = e; time.sleep(1)
    raise RuntimeError(f"fetch failed twice: {u} {last}")

def fetch(sym):
    start = int(pd.Timestamp("2019-09-01", tz="UTC").timestamp() * 1000)
    out = {}
    cur = start; f = []
    while True:
        g = _get(f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}USDT&startTime={cur}&limit=1000")
        if not g: break
        f += g; cur = g[-1]["fundingTime"] + 1
        if len(g) < 1000: break
        time.sleep(0.2)
    pd.DataFrame([[r["fundingTime"], float(r["fundingRate"])] for r in f], columns=["t", "rate"]).to_csv(os.path.join(D, f"{sym}_funding.csv"), index=False)
    for kind, base in (("spot", "https://api.binance.com/api/v3/klines"), ("perp", "https://fapi.binance.com/fapi/v1/klines")):
        cur = start; rows = []
        while True:
            g = _get(f"{base}?symbol={sym}USDT&interval=8h&startTime={cur}&limit=1000")
            if not g: break
            rows += g; cur = g[-1][0] + H8
            if len(g) < 1000: break
            time.sleep(0.2)
        pd.DataFrame([[r[0], float(r[4])] for r in rows], columns=["t", "close"]).drop_duplicates("t").to_csv(os.path.join(D, f"{sym}_{kind}_8h.csv"), index=False)

def load(offline):
    sha = {}; fb = {}; sp = {}; pp = {}
    for s in SYMS:
        names = [f"{s}_funding.csv", f"{s}_spot_8h.csv", f"{s}_perp_8h.csv"]
        if not (offline and all(os.path.exists(os.path.join(D, n)) for n in names)): fetch(s)
        for n in names: sha[n] = hashlib.sha256(open(os.path.join(D, n), "rb").read()).hexdigest()
        f = pd.read_csv(os.path.join(D, names[0]))
        fb[s] = funding_to_bins(f["t"].values, f["rate"].values)
        a = pd.read_csv(os.path.join(D, names[1])).set_index("t")["close"]; sp[s] = a
        b = pd.read_csv(os.path.join(D, names[2])).set_index("t")["close"]; pp[s] = b
    return fb, sp, pp, sha

def funding_to_bins(t, rate):
    """Funding settled at T accrues to the bar OPENING at T-8h (bar ends at T). Sum within bar."""
    tr = np.round(np.asarray(t) / 60000.0) * 60000
    open_ = (np.ceil(tr / H8) * H8 - H8).astype(np.int64)
    return pd.Series(rate, index=open_).groupby(level=0).sum()

def build(fb, sp, pp):
    idx = None
    for s in SYMS:
        i = sp[s].index.intersection(pp[s].index).intersection(fb[s].index)
        idx = i if idx is None else idx.intersection(i)
    idx = idx.sort_values()
    F = pd.DataFrame({s: fb[s].reindex(idx) for s in SYMS})
    sr = pd.DataFrame({s: sp[s].reindex(idx) for s in SYMS}).pct_change()
    pr = pd.DataFrame({s: pp[s].reindex(idx) for s in SYMS}).pct_change()
    ts = pd.to_datetime(idx, unit="ms")
    for x in (F, sr, pr): x.index = ts
    ok = idx[1:]
    return F.iloc[1:], (sr - pr).iloc[1:], sr.iloc[1:]

def cash_series(index):
    d = pd.read_csv(FRED, na_values=["."]).dropna()
    s = pd.Series(d["DTB3"].values / 100.0, index=pd.to_datetime(d["observation_date"])).shift(1)  # lag 1 business day
    s = s.reindex(s.index.union(index.normalize().unique())).ffill()
    return s.reindex(index.normalize()).values / PPY

# ---------- causal target weights: row t uses funding settled <= bar open t ----------
def w_always(F, cols):
    W = pd.DataFrame(0.0, index=F.index, columns=F.columns); W[cols] = 1.0 / len(cols); return W
def trail_ann(F, n=21):
    return F.rolling(n).mean().shift(1) * PPY  # shift(1): bar t's own funding (paid at its end) excluded
def w_thr(F, thr):
    return (trail_ann(F) > thr).astype(float) / F.shape[1]
def w_top3(F):
    sc = F.rolling(90).mean().shift(1)
    W = pd.DataFrame(0.0, index=F.index, columns=F.columns)
    cur = None; last_m = None
    for i, t in enumerate(F.index):
        m = (t.year, t.month)
        if m != last_m:
            last_m = m; r = sc.iloc[i]
            cur = np.zeros(F.shape[1]) if r.isna().all() else (r.rank(ascending=False, method="first") <= 3).values.astype(float) / 3
        W.iloc[i] = cur
    return W

def carry(W, F, B, cost=COST):
    """Per-bar return on total capital excluding cash leg: sum_s w*(funding + basis) - cost*turnover. Pure."""
    gross = (W * (F + B)).sum(axis=1)
    turn = W.diff().abs().sum(axis=1)
    turn.iloc[0] = W.iloc[0].abs().sum()
    return gross - cost * turn, gross, turn

def total(W, F, B, cash, cost=COST):
    n, g, t = carry(W, F, B, cost)
    idle = 1.0 - W.sum(axis=1)
    return n + idle * cash, n, g, t

# ---------- stats ----------
def daily(r): return r.groupby(r.index.normalize()).apply(lambda x: (1 + x).prod() - 1)
def sharpe(d): return float(d.mean() / d.std(ddof=1) * np.sqrt(365)) if len(d) > 2 and d.std(ddof=1) > 0 else float("nan")
def maxdd(r):
    e = (1 + r).cumprod(); return float((e / e.cummax() - 1).min())
def worst30(r):
    d = daily(r); e = np.log1p(d).rolling(30).sum(); return float(np.expm1(e.min()))
def boot_ci(d, B=3000, blk=20, seed=7):
    x = d.values; n = len(x); rng = np.random.default_rng(seed); k = int(np.ceil(n / blk)); s = []
    for _ in range(B):
        st = rng.integers(0, n - blk + 1, k)
        z = np.concatenate([x[a:a + blk] for a in st])[:n]
        s.append(z.mean() / z.std(ddof=1) * np.sqrt(365) if z.std(ddof=1) > 0 else 0)
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))]
def dsr(sr_ann, d, N):
    from math import erf, sqrt
    from statistics import NormalDist
    T = len(d); sk = float(((d - d.mean()) ** 3).mean() / d.std(ddof=0) ** 3); ku = float(((d - d.mean()) ** 4).mean() / d.std(ddof=0) ** 4)
    nd = NormalDist(); em = 0.5772
    sr0 = np.sqrt(1.0 / 365) * ((1 - em) * nd.inv_cdf(1 - 1 / N) + em * nd.inv_cdf(1 - 1 / (N * np.e))) * 0  # trials' SR variance unknown -> use SR0 below
    srd = sr_ann / np.sqrt(365)
    sd = np.sqrt((1 - sk * srd + (ku - 1) / 4 * srd ** 2) / (T - 1))
    z0 = ((1 - em) * nd.inv_cdf(1 - 1 / N) + em * nd.inv_cdf(1 - 1 / (N * np.e))) * (0.5 / np.sqrt(365))  # assumed cross-trial daily SR std = 0.5/sqrt(365)
    return float(nd.cdf((srd - z0) / sd))
def stats(r, cash, label):
    ex = r - cash
    de = daily(pd.Series(ex.values, index=r.index)); d = daily(r)
    return dict(label=label, sharpe_excess=sharpe(de), sharpe_total=sharpe(d), ann_ret=float((1 + r).prod() ** (PPY / len(r)) - 1),
                excess_ann=float(ex.mean() * PPY), maxdd=maxdd(r), worst30d=worst30(r), n_periods=len(r))

def main(offline):
    fb, sp, pp, sha = load(offline)
    F, B, SR = build(fb, sp, pp)
    cash = pd.Series(cash_series(F.index), index=F.index)
    W = {"V1": w_always(F, ["BTC", "ETH"]), "V2": w_always(F, SYMS), "V4": w_top3(F)}
    for th in (0.0, 0.05, 0.10): W[f"V3_{int(th*100)}"] = w_thr(F, th)
    res = dict(N=7, start=str(F.index[0]), end=str(F.index[-1]), sha256=sha, variants={}, folds=[])
    full = {}
    for k, w in W.items():
        for m, c in (("1x", COST), ("2x", 2 * COST)):
            r, n, g, t = total(w, F, B, cash, c)
            res["variants"][f"{k}_{m}"] = dict(full=stats(r, cash, k), gross_sharpe_excess=sharpe(daily(g + (1 - w.sum(axis=1)) * cash - cash)), turnover_per_yr=float(t.sum() / len(t) * PPY))
            full[(k, m)] = r
    bounds = [("2022-01-01", "2023-01-01"), ("2023-01-01", "2024-01-01"), ("2024-01-01", "2025-01-01"), ("2025-01-01", "2030-01-01")]
    oos = {"1x": [], "2x": []}; names = ["V3_0", "V3_5", "V3_10"]
    for a, b in bounds:
        tr = F.index < a; te = (F.index >= a) & (F.index < b)
        sc = {nm: sharpe(daily((full[(nm, "1x")] - cash)[tr])) for nm in names}
        pick = max(sc, key=lambda z: (sc[z] if sc[z] == sc[z] else -9))
        rf = dict(test=[a, b], train_sharpes=sc, picked=pick)
        for m in ("1x", "2x"):
            r = full[(pick, m)][te]; oos[m].append(r)
            rf[m] = dict(excess_return=float((r - cash[te]).sum()), **stats(r, cash[te], pick))
        res["folds"].append(rf)
    oc = {}
    for m in ("1x", "2x"):
        r = pd.concat(oos[m]); c = cash.loc[r.index]
        s = stats(r, c, f"WF_V3_{m}"); de = daily(pd.Series((r - c).values, index=r.index))
        s["ci95_sharpe_excess"] = boot_ci(de); s["dsr_N7"] = dsr(s["sharpe_excess"], de, 7)
        s["folds_positive_excess"] = sum(f[m]["excess_return"] > 0 for f in res["folds"]); res[f"WF_V3_{m}"] = s; oc[m] = r
    # fixed variants on same OOS window
    idx = oc["1x"].index
    for k in ("V1", "V2", "V4"):
        for m in ("1x", "2x"):
            r = full[(k, m)].loc[idx]; c = cash.loc[idx]; s = stats(r, c, k)
            de = daily(pd.Series((r - c).values, index=r.index)); s["ci95_sharpe_excess"] = boot_ci(de); s["dsr_N7"] = dsr(s["sharpe_excess"], de, 7)
            fo = []
            for a, b in bounds:
                te = (r.index >= a) & (r.index < b); fo.append(float((r[te] - c[te]).sum()))
            s["fold_excess_returns"] = fo; s["folds_positive_excess"] = sum(x > 0 for x in fo); res[f"OOS_{k}_{m}"] = s
    btc = SR["BTC"].loc[idx]; res["OOS_BTC_buyhold"] = stats(btc, cash.loc[idx], "BTC B&H")
    res["OOS_cash"] = dict(ann_ret=float((1 + cash.loc[idx]).prod() ** (PPY / len(idx)) - 1))
    # regime + negative funding
    reg = {}
    for y in sorted(set(F.index.year)):
        m = F.index.year == y
        reg[int(y)] = dict(mean_funding_ann_btc_eth=float(F.loc[m, ["BTC", "ETH"]].mean().mean() * PPY), mean_funding_ann_10=float(F.loc[m].mean().mean() * PPY),
                           v2_net_excess_sharpe=sharpe(daily((full[("V2", "1x")] - cash)[m])), v2_net_ret=float((full[("V2", "1x")][m]).sum()))
    res["regime_by_year"] = reg
    be = F[["BTC", "ETH"]].mean(axis=1); neg = (be < 0)
    tr7 = be.rolling(21).mean(); run = 0; mx = 0
    for v in (tr7 < 0).values:
        run = run + 1 if v else 0; mx = max(mx, run)
    res["negative_funding"] = dict(share_periods_negative_btc_eth=float(neg.mean()), share_periods_negative_all10=float((F < 0).values.mean()),
                                   longest_negative_trailing7d_days=mx / 3, worst_single_period_btc_eth=float(be.min()))
    json.dump(res, open(os.path.join(D, "results.json"), "w"), indent=1, default=float)
    p = lambda s: f"Sharpe_ex {s['sharpe_excess']:.2f} ann {s['ann_ret']*100:.2f}% DD {s['maxdd']*100:.2f}% worst30 {s['worst30d']*100:.2f}%"
    for m in ("1x", "2x"):
        s = res[f"WF_V3_{m}"]; print(f"WF_V3 {m}:", p(s), "CI", [round(x, 2) for x in s["ci95_sharpe_excess"]], "folds+", s["folds_positive_excess"], "DSR", round(s["dsr_N7"], 3))
    for f in res["folds"]: print("fold", f["test"][0], f["picked"], f["train_sharpes"], "excess", round(f["1x"]["excess_return"] * 100, 2), "%")
    for k in ("V1", "V2", "V4"): print(k, p(res[f"OOS_{k}_1x"]), "CI", [round(x, 2) for x in res[f"OOS_{k}_1x"]["ci95_sharpe_excess"]], "| 2x", round(res[f"OOS_{k}_2x"]["sharpe_excess"], 2), "CI2x", [round(x, 2) for x in res[f"OOS_{k}_2x"]["ci95_sharpe_excess"]], "folds%", [round(x*100,2) for x in res[f"OOS_{k}_1x"]["fold_excess_returns"]], "DSR", round(res[f"OOS_{k}_1x"]["dsr_N7"],3))
    print("BTC B&H", p(res["OOS_BTC_buyhold"]), "cash ann", round(res["OOS_cash"]["ann_ret"] * 100, 2))
    print("negfund", res["negative_funding"]); print("regime", json.dumps({y: {a: round(b, 3) for a, b in v.items()} for y, v in reg.items()}))
    print("window", res["start"], res["end"])

if __name__ == "__main__":
    main("--offline" in sys.argv)
