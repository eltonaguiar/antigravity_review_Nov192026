import sys, os, json, hashlib, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lowvol_lib as L
CACHE = os.path.join(HERE, "..", "cache")
EQ = "AAPL MSFT AMZN GOOGL NVDA JPM BAC WFC C GS XOM CVX COP JNJ PFE MRK ABT UNH LLY PG KO PEP WMT COST HD MCD NKE DIS CAT BA GE HON UPS INTC CSCO ORCL T VZ".split()
VARIANTS = [f"{f}_q{q}" for f in ("vol60", "vol120", "beta250") for q in (20, 33)]

def load():
    px = {s: pd.read_csv(os.path.join(CACHE, s + ".csv"), index_col=0, parse_dates=True).iloc[:, 0] for s in EQ}
    sha = {s: hashlib.sha256(open(os.path.join(CACHE, s + ".csv"), "rb").read()).hexdigest() for s in EQ}
    return pd.DataFrame(px).sort_index().ffill(limit=5), sha

def feature(f, px):
    R = px.pct_change()
    if f == "vol60": return R.rolling(60).std()
    if f == "vol120": return R.rolling(120).std()
    if f == "beta250":
        m = R.mean(axis=1); return R.rolling(250).cov(m).div(m.rolling(250).var(), axis=0)
    raise ValueError(f)

def weights(name, px):
    f, q = name.split("_"); q = int(q[1:]) / 100; sc = feature(f, px); nv = sc.notna().sum(axis=1)
    k = np.floor(nv * q).clip(lower=1); sel = L.sel_k(sc, k).astype(float)
    W = sel.div(sel.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0); W["CASH"] = (1 - W.sum(axis=1)).clip(lower=0); return W

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.parse_args()
    px, sha = load()
    res = L.run_class("R3-01 EQUITY low-vol/low-beta (38 stocks)", px, VARIANTS, weights, lambda v, idx: L.month_end_flags(idx), 252, 5e-4, warm=250, min_assets=20, embargo=21)
    v = L.verdict(res, z_prog=L.bonf_z(209)); res["verdict"] = v; res["data_sha256"] = sha; res["bonf_z_program_209"] = L.bonf_z(209); res["bonf_z_family_18"] = L.bonf_z(18)
    report(res, v); json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
def report(res, v):
    n = res["net"]; print(res["name"], v["label"], "| sel", {k: round(x, 3) for k, x in n["sel"].items()}, "| EW", {k: round(x, 3) for k, x in n["ew"].items()})
    print("  dSharpe %.3f CI %s SE-z %.2f (z_prog %.4f) 2x-cost dSharpe %.3f folds+ %d/5 decisions %d DSR %.3f" % (n["boot"]["diff"], [round(c, 3) for c in n["boot"]["ci95"]], n["boot"]["z"], v["z_program"], res["net_2x"]["boot"]["diff"], n["folds_positive_excess"], n["n_decisions"], n["dsr_N6"]))
    print("  gross sel sharpe %.3f ret %.3f | EW daily-free sharpe %.3f | 2x sel ret %.3f vs EW1x ret %.3f" % (res["gross"]["sel"]["sharpe"], res["gross"]["sel"]["total_return"], n["ew_daily_free_sharpe"], res["net_2x"]["sel"]["total_return"], n["ew"]["total_return"]))
    print("  checks", v["protocol_bar_checks"], "kill", v["kill"])
    for f in n["folds"]: print("  fold", f["fold"], f["test"], f["selected"], "ex_ret=%.3f" % f["excess_return"])
    print("  variants OOS:", {k: (round(x["sharpe"], 2), round(x["maxdd"], 2)) for k, x in n["variants"].items()})
if __name__ == '__main__': main()


