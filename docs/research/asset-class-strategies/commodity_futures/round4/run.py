import sys, os, json, hashlib, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lowvol_lib as L
DATA = os.path.join(HERE, "..")
ETF = "GLD SLV USO UNG DBA DBB CPER PDBC".split()
FUT = "CL GC SI NG HG ZC ZW ZS ES NQ ZN".split()
VARIANTS = [f"W{w}_{r}" for w in (10, 20, 60) for r in ("monthly", "quarterly")]
ZPROG = L.bonf_z(226)

def clean_prices(raw):
    """round-1 rule: return = 0 where price<=0 or prev price<=0; rebuild index from cleaned returns."""
    bad = (raw <= 0) | (raw.shift(1) <= 0)
    r = raw.pct_change().mask(bad, 0.0)
    first = raw.apply(lambda s: s.first_valid_index())
    px = (1 + r.fillna(0)).cumprod() * 100
    for c in px.columns: px.loc[px.index < first[c], c] = np.nan
    return px, int(bad.sum().sum())

def load(syms, suffix, col, clean):
    p = {s: os.path.join(DATA, f"cache_{s}{suffix}.csv") for s in syms}
    raw = pd.DataFrame({s: pd.read_csv(p[s], index_col=0, parse_dates=True)[col] for s in syms}).sort_index()
    sha = {s: hashlib.sha256(open(p[s], "rb").read()).hexdigest() for s in syms}
    nbad = 0
    if clean: raw, nbad = clean_prices(raw)
    return raw, sha, nbad

def weights(name, px):
    w, _ = name.split("_"); w = int(w[1:]); sc = px.pct_change().rolling(w).std(); nv = sc.notna().sum(axis=1)
    k = np.floor(nv / 3).clip(lower=1); sel = L.sel_k(sc, k).astype(float)
    nvalid = px.notna().sum(axis=1).replace(0, np.nan); W = sel.div(nvalid, axis=0).fillna(0.0); W["CASH"] = (1 - W.sum(axis=1)).clip(lower=0); return W

def flags(name, idx): return L.month_end_flags(idx, 3 if name.endswith("quarterly") else 1)

def half_stats(S, M, S2, M1ew, bounds, cut):
    sh = L.mk_sharpe(252); out = {}
    for nm, sl in (("first_half", slice(0, cut)), ("second_half", slice(cut, None))):
        s, m, s2 = S.iloc[sl], M.iloc[sl], S2.iloc[sl]
        b = L.boot(s.values, m.values, sh); b2 = L.boot(s2.values, M.iloc[sl].values, sh)
        pieces = []
        for a, e in bounds:
            sub = s.loc[(s.index >= a) & (s.index <= e)]; mm = m.loc[sub.index]
            if len(sub) > 20: pieces.append(float(L.total(sub.values) - L.total(mm.values)))
        out[nm] = dict(dates=[str(s.index[0].date()), str(s.index[-1].date())], n=len(s), sel_sharpe=sh(s), ew_sharpe=sh(m), diff=b["diff"], ci95=b["ci95"], se=b["se"], z=b["z"],
                       sel_ret=L.total(s.values), ew_ret=L.total(m.values), sel_maxdd=L.maxdd(s.values), ew_maxdd=L.maxdd(m.values),
                       diff_2x=b2["diff"], ci95_2x=b2["ci95"], ret_2x=L.total(s2.values), pieces_excess=pieces, pieces_positive=int(sum(p > 0 for p in pieces)),
                       kill=dict(diff_lt_0p10=b["diff"] < 0.10, cost2x_ret_lt_ew=L.total(s2.values) < L.total(m.values)))
    return out

def strip(d):
    return {k: strip(v) for k, v in d.items() if not k.startswith("_")} if isinstance(d, dict) else d

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.parse_args()
    # ---- futures
    fpx, fsha, nbad = load(FUT, "_F", "close", True)
    fres = L.run_class("R4-04 FUTURES low-vol (11 continuous, unadjusted)", fpx, VARIANTS, weights, flags, 252, 5e-4, warm=60, min_assets=6, embargo=63)
    fv = L.verdict(fres, z_prog=ZPROG); fres["verdict"] = fv; fres["bad_return_days_zeroed"] = nbad; fres["data_sha256"] = fsha
    # ---- ETF halves (round-3 spec, unchanged)
    epx, esha, _ = load(ETF, "", "adjclose", False)
    eres = L.run_class("R3-12 ETF low-vol (8 ETFs) for halves", epx, VARIANTS, weights, flags, 252, 5e-4, warm=60, min_assets=4, embargo=63)
    n, n2 = eres["net"], eres["net_2x"]; S, M, S2 = n["_S"], n["_M"], n2["_S"]; cut = len(S) // 2
    halves = half_stats(S, M, S2, None, n["_fold_bounds"], cut)
    fn, fn2 = fres["net"], fres["net_2x"]
    fkill = dict(sharpe_diff_lt_0p10=fn["boot"]["diff"] < 0.10, folds_lt3=fn["folds_positive_excess"] < 3, cost2x_ret_lt_ew=fn2["sel"]["total_return"] < fn["ew"]["total_return"])
    signs = dict(futures=fn["boot"]["diff"] > 0, etf_h1=halves["first_half"]["diff"] > 0, etf_h2=halves["second_half"]["diff"] > 0)
    out = dict(futures=strip(fres), futures_verdict=fv, futures_kill=fkill, etf_full_diff=n["boot"]["diff"], etf_halves=halves, sign_agreement=dict(signs, all_agree=len(set(signs.values())) == 1),
               z_program_226=ZPROG, etf_data_sha256=esha, futures_note="roll-spliced unadjusted; negative-price days zeroed")
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=str)
    report(fres, fv, fkill, halves, signs, nbad, n)
def report(fres, fv, fkill, halves, signs, nbad, en):
    n = fres["net"]; print(fres["name"], "sample", fres["sample"], "days", fres["n_days"], "| zeroed return days:", nbad)
    print("  sel", {k: round(x, 3) for k, x in n["sel"].items()}, "| EW(11,5bp)", {k: round(x, 3) for k, x in n["ew"].items()})
    print("  dSharpe %.3f CI %s SE %.3f z %.2f (z_prog226 %.4f) 2x dSharpe %.3f CI %s folds+ %d/5 DSR %.3f" % (n["boot"]["diff"], [round(c, 3) for c in n["boot"]["ci95"]], n["boot"]["se"], n["boot"]["z"], ZPROG, fres["net_2x"]["boot"]["diff"], [round(c, 3) for c in fres["net_2x"]["boot"]["ci95"]], n["folds_positive_excess"], n["dsr_N6"]))
    print("  2x sel ret %.3f vs EW ret %.3f | gross sel sharpe %.3f | EW daily-free sharpe %.3f" % (fres["net_2x"]["sel"]["total_return"], n["ew"]["total_return"], fres["gross"]["sel"]["sharpe"], n["ew_daily_free_sharpe"]))
    print("  protocol", fv["protocol_bar_checks"], "LABEL", fv["label"], "kill", fkill)
    for f in n["folds"]: print("  fold", f["fold"], f["test"], f["selected"], "ex_ret=%.3f" % f["excess_return"])
    print("  variants OOS:", {k: (round(x["sharpe"], 2), round(x["maxdd"], 2)) for k, x in n["variants"].items()})
    print("ETF full-window diff %.3f" % en["boot"]["diff"])
    for k, h in halves.items(): print(" ETF", k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in h.items() if a not in ("ci95", "ci95_2x", "pieces_excess")}, "CI", [round(c, 3) for c in h["ci95"]], "CI2x", [round(c, 3) for c in h["ci95_2x"]], "pieces", [round(p, 3) for p in h["pieces_excess"]])
    print("SIGNS (diff>0):", signs, "all agree:", len(set(signs.values())) == 1)
if __name__ == "__main__": main()
