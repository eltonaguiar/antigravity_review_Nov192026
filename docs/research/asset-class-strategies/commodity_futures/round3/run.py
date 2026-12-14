import sys, os, json, hashlib, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lowvol_lib as L
DATA = os.path.join(HERE, "..")
SYMS = "GLD SLV USO UNG DBA DBB CPER PDBC".split()
VARIANTS = [f"W{w}_{r}" for w in (10, 20, 60) for r in ("monthly", "quarterly")]

def load():
    p = {s: os.path.join(DATA, f"cache_{s}.csv") for s in SYMS}
    px = {s: pd.read_csv(p[s], index_col=0, parse_dates=True)["adjclose"] for s in SYMS}
    return pd.DataFrame(px).sort_index(), {s: hashlib.sha256(open(p[s], "rb").read()).hexdigest() for s in SYMS}

def weights(name, px):
    w, _ = name.split("_"); w = int(w[1:]); sc = px.pct_change().rolling(w).std(); nv = sc.notna().sum(axis=1)
    k = np.floor(nv / 3).clip(lower=1); sel = L.sel_k(sc, k).astype(float)
    nvalid = px.notna().sum(axis=1).replace(0, np.nan); W = sel.div(nvalid, axis=0).fillna(0.0); W["CASH"] = (1 - W.sum(axis=1)).clip(lower=0); return W

def flags(name, idx): return L.month_end_flags(idx, 3 if name.endswith("quarterly") else 1)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.parse_args()
    px, sha = load()
    res = L.run_class("R3-12 COMMODITY low-vol (8 ETFs)", px, VARIANTS, weights, flags, 252, 5e-4, warm=60, min_assets=4, embargo=63)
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

