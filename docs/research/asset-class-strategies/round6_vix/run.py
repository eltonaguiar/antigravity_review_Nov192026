#!/usr/bin/env python3
"""R6-01 VIX futures term-structure carry. Usage: python -X utf8 run.py --offline  (uses data_cboe/, ..\data_fred, ..\data_ohlcv; nothing is fetched)."""
import argparse, glob, hashlib, json, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = os.path.dirname(HERE)
TICK = 0.05           # vol points per side
Z_BONF = 3.727
VARIANTS = ["V1", "V2", "V3", "V4", "V5", "V6"]


# ---------------- data ----------------
def load_contracts(dirn):
    man = json.load(open(os.path.join(dirn, "MANIFEST.json")))
    out = {}
    for k, v in man["expiries"].items():
        df = pd.read_csv(os.path.join(dirn, v["file"]))
        s = df.set_index(pd.to_datetime(df["Trade Date"]))["Settle"].astype(float)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        out[pd.Timestamp(v["expiry"])] = s[s > 0]
    return out, man


def read_fred(path):
    d = pd.read_csv(path)
    s = pd.to_numeric(d.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(d.iloc[:, 0])
    return s


# ---------------- curve ----------------
def build_curve(contracts):
    """Per date s: M1..M4 = the 4 earliest-expiry contracts with expiry > s (strict) and a settle at s.
    Also CM30 (30 calendar-day constant maturity by linear weights on M1/M2) and M1 contract id (expiry)."""
    exps = sorted(contracts)
    dates = sorted(set().union(*[set(contracts[e].index) for e in exps]))
    rows = []
    for s in dates:
        alive = [e for e in exps if e > s and s in contracts[e].index]
        if len(alive) < 2:
            continue
        r = {"date": s, "m1_exp": alive[0]}
        for j in range(4):
            r["M%d" % (j + 1)] = contracts[alive[j]][s] if j < len(alive) else np.nan
        d1, d2 = (alive[0] - s).days, (alive[1] - s).days
        w1 = min(max((d2 - 30) / (d2 - d1), 0.0), 1.0) if d2 > d1 else 1.0
        r["CM30"] = w1 * r["M1"] + (1 - w1) * r["M2"]
        rows.append(r)
    c = pd.DataFrame(rows).set_index("date")
    return c


# ---------------- signals (all known at settle s) ----------------
def signals(curve, vix):
    v = vix.reindex(curve.index.union(vix.index)).ffill().reindex(curve.index)   # past-only ffill
    med = vix.rolling(252, min_periods=252).median().reindex(curve.index.union(vix.index)).ffill().reindex(curve.index)
    slope = (curve["M2"] - curve["M1"]) / curve["M1"]
    contango_spot = curve["M1"] > v
    sig = {
        "V1": np.where(slope > 0, -1.0, 0.0),
        "V2": np.where(contango_spot, -1.0, 0.0),
        "V3": np.where(contango_spot, -0.5, 0.0),
        "V4": np.where(contango_spot & (v < med), -1.0, 0.0),
        "V5": np.full(len(curve), -1.0),
        "V6": np.where(slope < -0.03, 1.0, 0.0),
    }
    ok = (v.notna() & slope.notna()).values
    ok4 = (v.notna() & med.notna() & slope.notna()).values
    out = {}
    for k, a in sig.items():
        s = pd.Series(a, index=curve.index)
        s[~(ok4 if k == "V4" else ok)] = np.nan
        out[k] = s
    return out


# ---------------- backtest ----------------
def backtest(curve, contracts, sig, cash_rate, cost_mult=1.0, sign=1.0):
    """Trade date t = D[i]; weight = sig[D[i-1]] (one-day lag); held contract = M1 at t; earns settle(D[i+1])/settle(t)-1.
    Returns DataFrame indexed by earning date with columns w, ret_contract, cost, excess, cash, total, plus missing-settle count."""
    D = list(curve.index)
    w_prev, c_prev = 0.0, None
    recs, missing = [], 0
    for i in range(1, len(D) - 1):
        t, nxt = D[i], D[i + 1]
        w = sig.iloc[i - 1]
        if np.isnan(w):
            continue
        w *= sign
        c = curve["m1_exp"].iloc[i]
        F = curve["M1"].iloc[i]
        if c_prev is None or c == c_prev:
            traded = abs(w - w_prev)
        else:
            traded = abs(w_prev) + abs(w)
        cost = traded * TICK * cost_mult / F
        sc = contracts[c]
        if w != 0.0 and (nxt not in sc.index):
            r = 0.0; missing += 1
        elif w == 0.0:
            r = 0.0
        else:
            r = sc[nxt] / F - 1.0
        cash = cash_rate.loc[nxt]       # already lagged one business day in cash_daily
        cash = 0.0 if np.isnan(cash) else float(cash)
        recs.append((nxt, w, r, cost, w * r - cost, cash))
        w_prev, c_prev = w, c
    df = pd.DataFrame(recs, columns=["date", "w", "ret_c", "cost", "excess", "cash"]).set_index("date")
    df["total"] = np.maximum(df["excess"] + df["cash"], -1.0)
    df.attrs["missing"] = missing
    return df


def cash_daily(dtb3, index):
    """daily cash return = rate/100/252, ffill past only, LAGGED one business day: return earned on d uses the rate of the previous business day."""
    r = dtb3.reindex(dtb3.index.union(index)).ffill().reindex(index)
    return (r.shift(1) / 100.0 / 252.0)


# ---------------- stats ----------------
def sharpe(x):
    x = np.asarray(x, float)
    sd = x.std(ddof=1)
    return float(x.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0


def boot(x, n=3000, block=20, seed=1):
    x = np.asarray(x, float); T = len(x); rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block))
    starts = rng.integers(0, T, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % T
    xs = x[idx.reshape(n, -1)[:, :T]]
    m, s = xs.mean(1), xs.std(1, ddof=1)
    return np.where(s > 0, m / np.where(s > 0, s, 1) * np.sqrt(252), 0.0)


def boot_diff(x, y, n=3000, block=20, seed=1):
    x = np.asarray(x, float); y = np.asarray(y, float); T = len(x); rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block)); starts = rng.integers(0, T, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % T
    idx = idx.reshape(n, -1)[:, :T]
    f = lambda a: a[idx].mean(1) / a[idx].std(1, ddof=1) * np.sqrt(252)
    return f(x) - f(y)


def maxdd(total):
    eq = np.cumprod(1.0 + np.asarray(total, float))
    pk = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]
    return float(((eq / pk) - 1).min())


def window(df, a, b):
    w = df.loc[a:b]
    if len(w) == 0:
        return None
    return {"n_days": int(len(w)), "cum_return": float(np.prod(1 + w["total"]) - 1), "worst_day": float(w["total"].min()),
            "worst_day_date": str(w["total"].idxmin().date())}


def evaluate(df, spy_excess, n_boot):
    ex = df["excess"].values
    b = boot(ex, n_boot)
    sh = sharpe(ex)
    se = float(b.std(ddof=1))
    chunks = np.array_split(np.arange(len(df)), 6)
    folds = []
    for k in range(1, 6):
        e = ex[chunks[k]]
        folds.append({"fold": k, "start": str(df.index[chunks[k][0]].date()), "end": str(df.index[chunks[k][-1]].date()),
                      "train_days": int(sum(len(c) for c in chunks[:k])), "mean_excess_daily": float(e.mean()), "positive": bool(e.mean() > 0)})
    pnl = df["total"].values
    top10 = float(np.sort(pnl)[-10:].sum() / pnl.sum()) if pnl.sum() != 0 else None
    pos_ex = df["excess"].values
    top10_ex = float(np.sort(pos_ex)[-10:].sum() / pos_ex.sum()) if pos_ex.sum() > 0 else None
    sp = spy_excess.reindex(df.index).fillna(0.0).values
    bd = boot_diff(ex, sp, n_boot)
    return {"excess_sharpe": sh, "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))], "boot_se": se,
            "z": float(sh / se) if se > 0 else None, "maxdd": maxdd(df["total"]), "worst_day": float(df["total"].min()),
            "worst_day_date": str(df["total"].idxmin().date()),
            "cagr": float(np.prod(1 + df["total"]) ** (252 / len(df)) - 1), "ann_excess_return": float(ex.mean() * 252),
            "turnover_cost_drag_ann": float(df["cost"].mean() * 252), "frac_in_market": float((df["w"] != 0).mean()),
            "n_days": int(len(df)), "start": str(df.index[0].date()), "end": str(df.index[-1].date()),
            "ruin": bool((np.cumprod(1 + df["total"].values) <= 0.0).any()),
            "best10_share_of_total_pnl": top10, "best10_share_of_excess_pnl": top10_ex,
            "feb2018": window(df, "2018-01-26", "2018-02-28"), "mar2020": window(df, "2020-02-14", "2020-03-31"),
            "folds": folds, "folds_positive": int(sum(f["positive"] for f in folds)),
            "vs_spy_sharpe_diff": float(sharpe(ex) - sharpe(sp)), "vs_spy_diff_ci95": [float(np.percentile(bd, 2.5)), float(np.percentile(bd, 97.5))],
            "missing_settle_days": int(df.attrs.get("missing", 0))}


def kill_rules(r1, r2):
    k = {"excess_sharpe<0.5": r1["excess_sharpe"] < 0.5, "ci_lo<=0": r1["ci95"][0] <= 0,
         "worst_day<-30%": r1["worst_day"] < -0.30, "maxdd>50%": r1["maxdd"] < -0.50,
         "2x_sharpe<half_of_1x": r2["excess_sharpe"] < 0.5 * r1["excess_sharpe"], "folds_pos<3/5": r1["folds_positive"] < 3}
    return k


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.add_argument("--boot", type=int, default=3000)
    a = ap.parse_args()
    contracts, man = load_contracts(os.path.join(HERE, "data_cboe"))
    curve = build_curve(contracts)
    curve = curve.dropna(subset=["M1", "M2", "M3", "M4"])
    vix = read_fred(os.path.join(ASSET, "data_fred", "VIXCLS.csv")).dropna()
    dtb3 = read_fred(os.path.join(ASSET, "data_fred", "DTB3.csv")).dropna()
    spy = pd.read_csv(os.path.join(ASSET, "data_ohlcv", "SPY_ohlcv.csv"))
    spy = spy.set_index(pd.to_datetime(spy["ts"], unit="s").dt.normalize())["adjclose"]
    sigs = signals(curve, vix)
    cash = cash_daily(dtb3, curve.index)
    out = {"N_trials": 6, "program_N": 258, "bonferroni_z": Z_BONF, "tick_vol_pts": TICK, "curve_start": str(curve.index[0].date()),
           "curve_end": str(curve.index[-1].date()), "n_contracts": len(contracts), "failed_expiries": man["failed"],
           "data_sha256": {v["file"]: v["sha256"] for v in man["expiries"].values()},
           "inputs_sha256": {f: hashlib.sha256(open(os.path.join(ASSET, f), "rb").read()).hexdigest()
                             for f in ["data_fred/VIXCLS.csv", "data_fred/DTB3.csv", "data_ohlcv/SPY_ohlcv.csv"]},
           "variants": {}}
    spy_tot = spy.pct_change()
    for v in VARIANTS:
        runs = {}
        for name, cm, sg in [("1x", 1.0, 1.0), ("2x", 2.0, 1.0), ("gross", 0.0, 1.0), ("flipped_sign_1x", 1.0, -1.0)]:
            runs[name] = backtest(curve, contracts, sigs[v], cash, cm, sg)
        spy_ex = (spy_tot - cash).reindex(runs["1x"].index)
        res = {k: evaluate(d, spy_ex, a.boot) for k, d in runs.items()}
        kr = kill_rules(res["1x"], res["2x"])
        passbar = not any(kr.values())
        verdict = "NO-IMPROVEMENT" if not passbar else ("PASS" if res["1x"]["z"] >= Z_BONF else "CANDIDATE-EXPLORATORY")
        spy_win = runs["1x"].index
        out["variants"][v] = {"runs": res, "kill_rules_fired": kr, "verdict": verdict,
                              "spy_bh_excess_sharpe_same_window": sharpe(spy_ex.fillna(0).values),
                              "spy_bh_maxdd": maxdd(spy_tot.reindex(spy_win).fillna(0).values),
                              "spy_feb2018": window(pd.DataFrame({"total": spy_tot.reindex(spy_win).fillna(0)}), "2018-01-26", "2018-02-28"),
                              "spy_mar2020": window(pd.DataFrame({"total": spy_tot.reindex(spy_win).fillna(0)}), "2020-02-14", "2020-03-31")}
        r = res["1x"]
        print("%s %-22s exSharpe %6.3f CI[%6.3f,%6.3f] z %6.2f maxDD %7.1f%% worst %7.1f%% (%s) 2xSh %6.3f folds %d/5 Feb18 %s Mar20 %s best10 %s ruin %s"
              % (v, verdict, r["excess_sharpe"], *r["ci95"], r["z"], 100 * r["maxdd"], 100 * r["worst_day"], r["worst_day_date"],
                 res["2x"]["excess_sharpe"], r["folds_positive"],
                 "%.1f%%" % (100 * r["feb2018"]["cum_return"]) if r["feb2018"] else "n/a",
                 "%.1f%%" % (100 * r["mar2020"]["cum_return"]) if r["mar2020"] else "n/a",
                 "%.2f" % r["best10_share_of_total_pnl"] if r["best10_share_of_total_pnl"] is not None else "n/a", r["ruin"]))
        print("   killed by:", [k for k, x in kr.items() if x])
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print("curve", out["curve_start"], out["curve_end"], "contracts", len(contracts), "failed", man["failed"])


if __name__ == "__main__":
    main()
