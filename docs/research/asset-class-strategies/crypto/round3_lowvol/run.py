import sys, os, json, hashlib, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lowvol_lib as L
DATA = os.path.join(HERE, "..")
SYMS = "BTC ETH BNB XRP LTC ADA DOGE LINK TRX SOL".split()
VARIANTS = [f"k{k}_W{w}" for k in (3, 5) for w in (30, 60, 90)]

def load():
    px = {s: pd.read_csv(os.path.join(DATA, s + "USDT_1d.csv"), index_col=0, parse_dates=True)["close"] for s in SYMS}
    sha = {s: hashlib.sha256(open(os.path.join(DATA, s + "USDT_1d.csv"), "rb").read()).hexdigest() for s in SYMS}
    return pd.DataFrame(px).sort_index(), sha

def vol(px, w): return px.pct_change().rolling(w).std()

def weights(name, px):
    k, w = name.split("_"); k = int(k[1:]); w = int(w[1:]); sc = vol(px, w); sel = L.sel_k(sc, k).astype(float)
    nvalid = px.notna().sum(axis=1).replace(0, np.nan); W = sel.div(nvalid, axis=0).fillna(0.0); W["CASH"] = (1 - W.sum(axis=1)).clip(lower=0); return W

def ew_bh_dd(px):
    """recompute EW buy-and-hold max drawdown from data: (a) daily-rebalanced EW, (b) true buy-and-hold of 1/10 per coin at each coin's first date (entry at start)."""
    R = px.pct_change().fillna(0); ewd = R.mean(axis=1); a = float(L.maxdd(ewd.values))
    norm = px / px.bfill().iloc[0]; bh = norm.mean(axis=1); b = float((bh / bh.cummax() - 1).min())
    return dict(ew_daily_rebalanced_maxdd=a, ew_true_buyhold_maxdd=b, btc_maxdd=float((px["BTC"] / px["BTC"].cummax() - 1).min()))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.parse_args()
    px, sha = load(); dd = ew_bh_dd(px); print("RECOMPUTED crypto EW drawdowns (full sample):", dd)
    res = L.run_class("R3-02 CRYPTO low-vol (10 pairs)", px, VARIANTS, weights, lambda v, idx: L.month_end_flags(idx), 365, 20e-4, warm=90, min_assets=5, embargo=30)
    v = L.verdict(res, z_prog=L.bonf_z(209)); v["strategy_maxdd_lt_55pct"] = res["net"]["sel"]["maxdd"] > -0.55; v["kill"]["maxdd_ge_55pct"] = not v["strategy_maxdd_lt_55pct"]; v["killed"] = any(v["kill"].values())
    res["verdict"] = v; res["ew_drawdown_recomputed"] = dd; res["data_sha256"] = sha; res["bonf_z_program_209"] = L.bonf_z(209); res["bonf_z_family_18"] = L.bonf_z(18)
    report(res, v); print("  OOS-window EW(monthly,20bp) maxDD %.3f" % res["net"]["ew"]["maxdd"]); json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
def report(res, v):
    n = res["net"]; print(res["name"], v["label"], "| sel", {k: round(x, 3) for k, x in n["sel"].items()}, "| EW", {k: round(x, 3) for k, x in n["ew"].items()})
    print("  dSharpe %.3f CI %s SE-z %.2f (z_prog %.4f) 2x-cost dSharpe %.3f folds+ %d/5 decisions %d DSR %.3f" % (n["boot"]["diff"], [round(c, 3) for c in n["boot"]["ci95"]], n["boot"]["z"], v["z_program"], res["net_2x"]["boot"]["diff"], n["folds_positive_excess"], n["n_decisions"], n["dsr_N6"]))
    print("  gross sel sharpe %.3f ret %.3f | EW daily-free sharpe %.3f | 2x sel ret %.3f vs EW1x ret %.3f" % (res["gross"]["sel"]["sharpe"], res["gross"]["sel"]["total_return"], n["ew_daily_free_sharpe"], res["net_2x"]["sel"]["total_return"], n["ew"]["total_return"]))
    print("  checks", v["protocol_bar_checks"], "kill", v["kill"])
    for f in n["folds"]: print("  fold", f["fold"], f["test"], f["selected"], "ex_ret=%.3f" % f["excess_return"])
    print("  variants OOS:", {k: (round(x["sharpe"], 2), round(x["maxdd"], 2)) for k, x in n["variants"].items()})
if __name__ == '__main__': main()

