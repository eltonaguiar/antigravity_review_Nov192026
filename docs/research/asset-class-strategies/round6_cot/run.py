"""R6-02 COT managed-money on commodity ETFs. python run.py [--offline]. See HYPOTHESES.md."""
import sys, os, json, hashlib, argparse, urllib.request, urllib.parse, gzip
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "equity_etf", "round3"))
import lowvol_lib as L
MAP = {"GLD": "088691", "SLV": "084691", "USO": "067651", "UNG": "023651", "CPER": "085692", "DBA": "002602"}
ETFS = list(MAP); PUB_LAG_DAYS = 6; VARIANTS = ["M1", "M2", "M3", "M4"]; ZPROG = 3.7270
URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
COLS = "report_date_as_yyyy_mm_dd,cftc_contract_market_code,market_and_exchange_names,open_interest_all,m_money_positions_long_all,m_money_positions_short_all,prod_merc_positions_long,prod_merc_positions_short,futonly_or_combined"
RAW = os.path.join(HERE, "raw_cot_disagg.json.gz")
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()

def download():
    rows = []; off = 0; codes = ",".join(f"'{c}'" for c in MAP.values())
    while True:
        q = {"$select": COLS, "$where": f"cftc_contract_market_code in ({codes})", "$order": "report_date_as_yyyy_mm_dd,cftc_contract_market_code", "$limit": "5000", "$offset": str(off)}
        d = json.loads(urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(q), timeout=90).read())
        rows += d; off += 5000
        if len(d) < 5000: break
    with gzip.open(RAW, "wt") as f: json.dump(rows, f)
    return len(rows)

def load_cot():
    d = pd.DataFrame(json.load(gzip.open(RAW, "rt")))
    d["asof"] = pd.to_datetime(d.report_date_as_yyyy_mm_dd).dt.normalize()
    for c in COLS.split(",")[3:-1]: d[c] = pd.to_numeric(d[c], errors="coerce")
    out = {}
    for e, code in MAP.items():
        s = d[d.cftc_contract_market_code == code].drop_duplicates("asof", keep="last").set_index("asof").sort_index()
        out[e] = pd.DataFrame({"mm": (s.m_money_positions_long_all - s.m_money_positions_short_all) / s.open_interest_all,
                               "comm": (s.prod_merc_positions_long - s.prod_merc_positions_short) / s.open_interest_all}).dropna()
    return out

def prices():
    cols = {}
    for e in ETFS:
        p = os.path.join(ROOT, "cot", "cache_CPER.csv") if e == "CPER" else os.path.join(ROOT, "data_ohlcv", f"{e}_ohlcv.csv")
        d = pd.read_csv(p)
        if "ts" in d: d.index = pd.to_datetime(d.ts, unit="s").dt.normalize()
        else: d.index = pd.to_datetime(d.date)
        cols[e] = d[~d.index.duplicated(keep="last")]["adjclose"]
    return pd.DataFrame(cols).sort_index().dropna()

def pct_rank(x, W):
    def f(a): return (a < a[-1]).sum() / (len(a) - 1)
    return x.rolling(W, min_periods=W).apply(f, raw=True)
def band(p): return pd.Series(np.where(p <= 0.2, 1.0, np.where(p >= 0.8, 0.0, 0.5)), index=p.index).where(p.notna())

def weekly_pos(df, v):
    """position at the report (Tuesday) date using only data <= that date"""
    if v == "M1": return band(pct_rank(df["mm"], 156))
    if v == "M2": return band(pct_rank(df["mm"], 52))
    if v == "M3":
        ch = df["mm"] - df["mm"].shift(4); return pd.Series(np.where(ch > 0, 1.0, 0.0), index=df.index).where(ch.notna())
    if v == "M4":
        pc = pct_rank(df["comm"], 156); m1 = weekly_pos(df, "M1")
        return m1.where((pc > 0.2) & (pc < 0.8), 0.5).where(pc.notna())
    raise KeyError(v)

def to_daily(pw, idx, lag=PUB_LAG_DAYS):
    e = pw.copy(); e.index = pw.index + pd.Timedelta(days=lag)
    return e.reindex(e.index.union(idx)).ffill().reindex(idx)

def weights(cot, idx, v, n=len(ETFS)):
    W = pd.DataFrame({e: to_daily(weekly_pos(cot[e], v), idx) for e in ETFS}).fillna(0.5) / n
    W["CASH"] = 1 - W.sum(axis=1); return W

def flags_for(W):
    ch = (W[ETFS].diff().abs().sum(axis=1) > 1e-12).values.copy()
    ch[0] = True; return ch

def main(offline):
    log = {}
    if not os.path.exists(RAW):
        if offline: raise RuntimeError("raw cache missing")
        log["downloaded_rows"] = download()
    cot = load_cot(); px = prices()
    px = px[px.index >= "2011-11-01"]
    cov = {e: [str(cot[e].index[0].date()), str(cot[e].index[-1].date()), len(cot[e])] for e in ETFS}
    W = {v: weights(cot, px.index, v) for v in VARIANTS}
    class FW:  # adapters for run_class
        pass
    out = L.run_class("R6-02 COT managed money", px, VARIANTS, lambda v, p: W[v], lambda v, idx: flags_for(W[v]), 252, 5e-4, 60, len(ETFS), 21)
    vd = L.verdict(out, z_prog=ZPROG); n, n2 = out["net"], out["net_2x"]
    kill = dict(sharpe_diff_lt_0p10=n["boot"]["diff"] < 0.10, folds_lt_3=n["folds_positive_excess"] < 3,
                cost2x_ret_lt_ew=n2["sel"]["total_return"] < n["ew"]["total_return"], maxdd_worse_by_5pp=not vd["protocol_bar_checks"]["dd_ok"])
    # SPY side number
    spy = pd.read_csv(os.path.join(ROOT, "data_ohlcv", "SPY_ohlcv.csv")); spy.index = pd.to_datetime(spy.ts, unit="s").dt.normalize()
    sr = spy["adjclose"].pct_change().reindex(pd.DatetimeIndex(sorted(set(px.index)))).dropna()
    oos_start = pd.Timestamp(out["folds_def"][0][0]); sr = sr[sr.index >= oos_start]
    res = dict(study="R6-02", N_trials=4, program_N=258, z_bonferroni=ZPROG, deviation="FXE,FXY,SPY,QQQ dropped: no managed-money data in disaggregated dataset; universe = 6 commodity ETFs",
               source=URL, raw_file=os.path.basename(RAW), raw_sha256=sha(RAW), dtb3_sha256=sha(L.os.path.join(ROOT, "data_fred", "DTB3.csv")),
               cot_coverage=cov, pub_lag_days=PUB_LAG_DAYS, fetch_log=log, verdict=vd["label"], kill=kill, killed=any(kill.values()), verdict_detail=vd,
               spy_oos_sharpe=L.mk_sharpe(252)(sr.values), result=out)
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=str)
    print("coverage", cov); print("sample", out["sample"], "n_days", out["n_days"], "folds", out["folds_def"])
    print("raw sha256", res["raw_sha256"])
    for lab in ("gross", "net", "net_2x"):
        r = out[lab]; print(lab, "sel sharpe %.3f ret %.3f dd %.3f | EW sharpe %.3f ret %.3f dd %.3f | diff %.3f CI %s se %.3f z %.2f | folds+ %d" % (
            r["sel"]["sharpe"], r["sel"]["total_return"], r["sel"]["maxdd"], r["ew"]["sharpe"], r["ew"]["total_return"], r["ew"]["maxdd"],
            r["boot"]["diff"], [round(x, 3) for x in r["boot"]["ci95"]], r["boot"]["se"], r["boot"]["z"], r["folds_positive_excess"]))
    for f in n["folds"]: print("fold", f["fold"], f["test"], f["selected"], "excess %.3f" % f["excess_return"])
    for v, x in n["variants"].items(): print(v, "sharpe %.3f ret %.3f dd %.3f turn %.2f" % (x["sharpe"], x["total_return"], x["maxdd"], x["turnover_per_year"]))
    print("SPY oos sharpe", round(res["spy_oos_sharpe"], 3)); print("checks", vd["protocol_bar_checks"]); print("kill", kill); print("VERDICT", vd["label"], "z", round(vd["z"], 2))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); main(ap.parse_args().offline)



