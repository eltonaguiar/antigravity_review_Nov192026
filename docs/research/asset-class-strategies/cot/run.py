import sys, os, json, hashlib, argparse, urllib.request, math, io, zipfile, time, shutil, glob
import numpy as np, pandas as pd
from math import erf
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
COMM = os.path.join(ROOT, "commodity_futures")
DTB3 = os.path.join(ROOT, "data_fred", "DTB3.csv")
BPS = 5e-4
YEARS = list(range(2005, 2027))
MAP = {"GLD": "088691", "SLV": "084691", "USO": "067651", "UNG": "023651", "CPER": "085692", "DBA": "002602",
       "FXE": "099741", "FXY": "097741", "SPY": "13874A", "QQQ": "209742"}
ETFS = list(MAP)
LOG = []
PUB_LAG_DAYS = 6   # Tuesday as-of -> usable from the following Monday

# ---------------- data ----------------
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()

def download_cot(offline):
    shas = {}; fails = 0
    os.makedirs(os.path.join(HERE, "raw"), exist_ok=True)
    for y in YEARS:
        p = os.path.join(HERE, "raw", f"deacot{y}.zip")
        if not os.path.exists(p):
            if offline or fails >= 2: raise RuntimeError(f"missing {p}")
            try:
                req = urllib.request.Request(f"https://www.cftc.gov/files/dea/history/deacot{y}.zip", headers={"User-Agent": "Mozilla/5.0"})
                open(p, "wb").write(urllib.request.urlopen(req, timeout=60).read())
            except Exception as e:
                LOG.append(f"cot {y} fail {e}"); fails += 1; continue
        shas[f"deacot{y}.zip"] = sha(p)
    return shas

def load_cot():
    fr = []
    for y in YEARS:
        z = zipfile.ZipFile(os.path.join(HERE, "raw", f"deacot{y}.zip"))
        d = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), low_memory=False)
        d.columns = [c.strip() for c in d.columns]
        d = d.rename(columns={"As of Date in Form YYYY-MM-DD": "asof", "CFTC Contract Market Code": "code", "Open Interest (All)": "oi",
                              "Noncommercial Positions-Long (All)": "ncl", "Noncommercial Positions-Short (All)": "ncs",
                              "Commercial Positions-Long (All)": "cl", "Commercial Positions-Short (All)": "cs"})
        d["code"] = d["code"].astype(str).str.strip()
        fr.append(d[["asof", "code", "oi", "ncl", "ncs", "cl", "cs"]])
    d = pd.concat(fr); d["asof"] = pd.to_datetime(d["asof"])
    out = {}
    for etf, code in MAP.items():
        s = d[d.code == code].drop_duplicates("asof").set_index("asof").sort_index()
        df = pd.DataFrame({"spec": (s.ncl - s.ncs) / s.oi, "comm": (s.cl - s.cs) / s.oi})
        out[etf] = df.dropna()
    return out

def yahoo(sym, path):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=0&period2=1797000000&interval=1d"
    for k in range(2):
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            r = d["chart"]["result"][0]
            ts = pd.to_datetime(r["timestamp"], unit="s").normalize()
            adj = r["indicators"]["adjclose"][0]["adjclose"]
            df = pd.DataFrame({"date": ts, "close": r["indicators"]["quote"][0]["close"], "adjclose": adj}).dropna().drop_duplicates("date", keep="last")
            df.to_csv(path, index=False); return
        except Exception as e:
            LOG.append(f"{sym} attempt{k+1} fail {e}")
            if "429" in str(e) and k == 0: time.sleep(60)
    raise RuntimeError(f"yahoo failed twice for {sym}")

def load_prices(offline):
    cols = {}; shas = {}
    for s in ETFS:
        p = os.path.join(HERE, f"cache_{s}.csv")
        if not os.path.exists(p):
            src = os.path.join(COMM, f"cache_{s}.csv")
            if os.path.exists(src): shutil.copy(src, p)
            elif offline: raise RuntimeError(f"missing {p}")
            else: yahoo(s, p)
        shas[s] = sha(p)
        cols[s] = pd.read_csv(p, parse_dates=["date"]).set_index("date")["adjclose"]
    px = pd.DataFrame(cols).sort_index().dropna()
    return px, shas

def load_cash(idx):
    t = pd.read_csv(DTB3, parse_dates=["observation_date"]).set_index("observation_date")["DTB3"]
    t = pd.to_numeric(t, errors="coerce")
    d = t.reindex(t.index.union(idx)).ffill().reindex(idx)
    return (d.shift(1) / 100.0 / 252.0).fillna(0.0), sha(DTB3)

# ---------------- signals (causal) ----------------
def pct_rank(x, W):
    # rank of latest value among trailing W observations (incl. itself); NaN until W obs
    def f(a): return (a < a[-1]).sum() / (len(a) - 1) if len(a) > 1 else np.nan
    return x.rolling(W, min_periods=W).apply(f, raw=True)

def band(p):  # contrarian map on a percentile: bottom quintile ->1, top quintile ->0
    return pd.Series(np.where(p <= 0.2, 1.0, np.where(p >= 0.8, 0.0, 0.5)), index=p.index).where(p.notna())

def weekly_positions(df, name):
    """positions at report (Tuesday) date, using only data up to that date"""
    if name.startswith("contra_"): return band(pct_rank(df["spec"], int(name.split("_")[1])))
    if name.startswith("trend_"):
        k = int(name.split("_")[1]); ch = df["spec"] - df["spec"].shift(k)
        return pd.Series(np.where(ch > 0, 1.0, 0.0), index=df.index).where(ch.notna())
    if name == "comm_156":
        p = pct_rank(df["comm"], 156)
        return pd.Series(np.where(p >= 0.8, 1.0, np.where(p <= 0.2, 0.0, 0.5)), index=p.index).where(p.notna())
    if name == "combo_156":
        return (weekly_positions(df, "contra_156") + weekly_positions(df, "comm_156")) / 2
    raise KeyError(name)

VARIANTS = ["contra_52", "contra_156", "contra_260", "trend_2", "trend_4", "trend_8", "comm_156", "combo_156"]

def to_daily(pos_w, idx):
    """publication-date lag: value as-of Tuesday usable from Tuesday+6d (Monday); weight dated d earns return of d+1."""
    eff = pos_w.copy(); eff.index = pos_w.index + pd.Timedelta(days=PUB_LAG_DAYS)
    u = eff.index.union(idx)
    return eff.reindex(u).ffill().reindex(idx)

def build_weights(cot, idx, name):
    n = len(ETFS)
    w = pd.DataFrame({e: to_daily(weekly_positions(cot[e], name), idx) for e in ETFS}).fillna(0.5)
    return w / n

# ---------------- simulation ----------------
def month_start(idx):
    m = pd.Series(idx.to_period("M"), index=idx); return (m != m.shift(1)).values

def ew(px):
    w = pd.DataFrame(1.0 / px.shape[1], index=px.index, columns=px.columns)
    return w.where(pd.Series(month_start(px.index), index=px.index), np.nan).ffill()

def simulate(w, rets, cash, cost):
    W = w.fillna(0.0).values; R = rets.fillna(0.0).values; C = cash.values
    T = W.shape[0]; net = np.zeros(T); gross = np.zeros(T); turn = np.zeros(T); held = np.zeros(W.shape[1])
    for t in range(T):
        tgt = W[t - 1] if t > 0 else np.zeros(W.shape[1])
        to = np.abs(tgt - held).sum()
        g = (tgt * R[t]).sum() + (1 - tgt.sum()) * C[t]
        gross[t] = g; turn[t] = to; net[t] = g - to * cost
        v = 1.0 + (tgt * R[t]).sum()
        held = tgt * (1.0 + R[t]) / v if v > 0 else np.zeros_like(tgt)
    return pd.Series(gross, w.index), pd.Series(net, w.index), pd.Series(turn, w.index)

def sharpe_ex(r, cash=None):
    s = r.std(); return float(r.mean() / s * np.sqrt(252)) if s > 0 else 0.0
def total(r): return float((1 + r).prod() - 1)
def maxdd(r): c = (1 + r).cumprod(); return float((c / c.cummax() - 1).min())
def stats(r): return dict(sharpe=sharpe_ex(r), total_return=total(r), ann_return=float((1 + r).prod() ** (252 / len(r)) - 1), maxdd=maxdd(r), ann_vol=float(r.std() * np.sqrt(252)))

def boot_ci(a, b, B=2000, block=21, seed=7, alphas=(0.05, 0.05 / 8)):
    rng = np.random.default_rng(seed); x = a.values; y = b.values; n = len(x); nb = int(math.ceil(n / block)); d = np.empty(B)
    for i in range(B):
        st = rng.integers(0, n - block + 1, nb); ix = (st[:, None] + np.arange(block)).ravel()[:n]
        xs, ys = x[ix], y[ix]; d[i] = xs.mean() / xs.std() * np.sqrt(252) - ys.mean() / ys.std() * np.sqrt(252)
    return {f"{(1 - al) * 100:.2f}%": [float(np.quantile(d, al / 2)), float(np.quantile(d, 1 - al / 2))] for al in alphas}

def dsr(r, N, srs):
    from statistics import NormalDist
    nd = NormalDist(); T = len(r); sr = r.mean() / r.std()
    sk = float(((r - r.mean()) ** 3).mean() / r.std() ** 3); ku = float(((r - r.mean()) ** 4).mean() / r.std() ** 4)
    v = np.var(srs); g = 0.5772156649
    emax = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr ** 2))
    return float(nd.cdf((sr - emax) * math.sqrt(T - 1) / den)), float(emax * math.sqrt(252))

def main(offline):
    cot_sha = download_cot(offline); cot = load_cot()
    px, px_sha = load_prices(offline)
    px = px[px.index >= "2011-11-01"]
    rets = px.pct_change(); px = px.iloc[1:]; rets = rets.iloc[1:]
    cash, cash_sha = load_cash(px.index)
    cov = {e: [str(cot[e].index[0].date()), str(cot[e].index[-1].date()), len(cot[e])] for e in ETFS}
    V = {k: build_weights(cot, px.index, k) for k in VARIANTS}
    bw = ew(px); N = len(VARIANTS)
    sims = {}
    for c, tag in ((BPS, "1x"), (2 * BPS, "2x")):
        for k, w in V.items(): sims[(k, tag)] = simulate(w, rets, cash, c)
        sims[("EW", tag)] = simulate(bw, rets, cash, c)
    n = len(px); i0 = int(n * 0.3); edges = [i0 + int(round((n - i0) * j / 5)) for j in range(6)]; emb = 21
    folds = []; oos = {k: [] for k in ("s1", "s2", "e1", "e2", "g")}; trades = 0
    for f in range(5):
        a, b = edges[f], edges[f + 1]
        sel = max(V, key=lambda k: sharpe_ex(sims[(k, "1x")][1].iloc[:a - emb]))
        sl = slice(a, b)
        parts = dict(s1=sims[(sel, "1x")][1].iloc[sl], s2=sims[(sel, "2x")][1].iloc[sl], e1=sims[("EW", "1x")][1].iloc[sl],
                     e2=sims[("EW", "2x")][1].iloc[sl], g=sims[(sel, "1x")][0].iloc[sl])
        for k, v in parts.items(): oos[k].append(v)
        trades += int((sims[(sel, "1x")][2].iloc[sl] > 1e-4).sum())
        folds.append(dict(fold=f + 1, test=[str(px.index[a].date()), str(px.index[b - 1].date())], selected=sel,
                          strat_net=stats(parts["s1"]), ew_net=stats(parts["e1"]),
                          excess_return=total(parts["s1"]) - total(parts["e1"]), sharpe_diff=sharpe_ex(parts["s1"]) - sharpe_ex(parts["e1"])))
    O = {k: pd.concat(v) for k, v in oos.items()}
    ci = boot_ci(O["s1"], O["e1"])
    srs = [sharpe_ex(sims[(k, "1x")][1].iloc[edges[0]:]) / np.sqrt(252) for k in V]
    d, emax = dsr(O["s1"], N, srs)
    st1, ste1, st2, ste2 = stats(O["s1"]), stats(O["e1"]), stats(O["s2"]), stats(O["e2"])
    # independent decisions: weekly signal changes of the selected variants' positions in OOS
    crit = dict(a_ci_excludes0=ci["95.00%"][0] > 0, b_return_ge_ew=st1["total_return"] >= ste1["total_return"],
                c_dd_ok=abs(st1["maxdd"]) <= abs(ste1["maxdd"]) + 0.05,
                d_survives_2x=(st2["sharpe"] > ste2["sharpe"]) and (st2["total_return"] >= ste2["total_return"]),
                e_folds_pos=sum(1 for x in folds if x["excess_return"] > 0) >= 3, f_decisions_ge_100=trades >= 100)
    tbl = {}
    for k in V:
        tbl[k] = dict(gross=stats(sims[(k, "1x")][0].iloc[i0:]), net=stats(sims[(k, "1x")][1].iloc[i0:]), net_2x=stats(sims[(k, "2x")][1].iloc[i0:]),
                      ann_turnover=float(sims[(k, "1x")][2].iloc[i0:].mean() * 252))
    tbl["EW"] = dict(gross=stats(sims[("EW", "1x")][0].iloc[i0:]), net=stats(sims[("EW", "1x")][1].iloc[i0:]), net_2x=stats(sims[("EW", "2x")][1].iloc[i0:]))
    spy = rets["SPY"].iloc[edges[0]:edges[-1]]
    res = dict(source="CFTC legacy futures-only deacot<year>.zip", mapping=MAP, pub_lag_days=PUB_LAG_DAYS, cot_coverage=cov, window=[str(px.index[0].date()), str(px.index[-1].date())],
               oos_window=[str(O["s1"].index[0].date()), str(O["s1"].index[-1].date())], N=N, bonferroni_alpha=0.05 / N,
               sha256=dict(cot=cot_sha, prices=px_sha, dtb3=cash_sha), fetch_log=LOG, folds=folds, oos_strategy_net=st1, oos_strategy_gross=stats(O["g"]),
               oos_strategy_net_2x=st2, oos_ew_net=ste1, oos_ew_net_2x=ste2, single_index_SPY=stats(spy), sharpe_diff=st1["sharpe"] - ste1["sharpe"],
               bootstrap_ci_sharpe_diff=ci, dsr_prob=d, expected_max_sharpe_null_ann=emax, oos_decision_days=trades,
               criteria=crit, PASS=all(crit.values()), all_variants_from_first_test=tbl)
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print("cot coverage", cov); print("window", res["window"], "oos", res["oos_window"])
    print("OOS strat net", {k: round(v, 4) for k, v in st1.items()}); print("OOS EW net   ", {k: round(v, 4) for k, v in ste1.items()})
    print("OOS strat gross sharpe", round(res["oos_strategy_gross"]["sharpe"], 3), "| 2x strat", round(st2["sharpe"], 3), "2x EW", round(ste2["sharpe"], 3))
    print("SPY", {k: round(v, 3) for k, v in res["single_index_SPY"].items()})
    print("sharpe diff", round(res["sharpe_diff"], 3), ci, "DSR p", round(d, 3))
    print("folds", [(f["selected"], round(f["excess_return"], 3)) for f in folds], "decision days", trades)
    print("criteria", crit, "PASS", res["PASS"])
    for k, v in tbl.items(): print(k, "net sharpe", round(v["net"]["sharpe"], 3), "ret", round(v["net"]["total_return"], 3), "dd", round(v["net"]["maxdd"], 3))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); main(ap.parse_args().offline)
