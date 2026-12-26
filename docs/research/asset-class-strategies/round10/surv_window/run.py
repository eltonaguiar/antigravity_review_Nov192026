import glob, json, math, pathlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE = ROOT / "equity_etf" / "cache"
INDEX_ETF = {"SPY", "QQQ", "IWM", "EFA", "EEM", "XLF", "XLE", "XLK", "XLV", "XLU", "XLP", "XLY", "XLI", "XLB", "TLT", "IEF", "SHY", "LQD", "HYG", "AGG", "TIP", "GLD"}


def load():
    cols = {}
    for f in sorted(glob.glob(str(CACHE / "*.csv"))):
        name = pathlib.Path(f).stem
        if name in INDEX_ETF:
            continue
        d = pd.read_csv(f)
        d.index = pd.to_datetime(d.iloc[:, 0]).dt.normalize()
        cols[name] = d[name]
    ew = pd.DataFrame(cols).sort_index().pct_change(fill_method=None).mean(axis=1, skipna=True)
    sp = pd.read_csv(ROOT / "data_ohlcv" / "SPY_ohlcv.csv")
    sp.index = pd.to_datetime(sp.ts, unit="s").dt.normalize()
    spy = sp.sort_index().adjclose.pct_change()
    return ew, spy, len(cols)


def sharpe(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    return 0.0 if len(x) < 30 or x.std() == 0 else x.mean() / x.std() * math.sqrt(252)


def boot_se(a, b, n=2000, blk=20, seed=0):
    rng = np.random.default_rng(seed)
    x = pd.concat([a, b], axis=1).dropna().values
    m = len(x); out = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + blk) % m for s in rng.integers(0, m, m // blk + 1)])[:m]
        s = x[idx]; out.append(sharpe(s[:, 0]) - sharpe(s[:, 1]))
    return float(np.std(out, ddof=1)), np.array(out)


def period(ew, spy, a, b):
    j = pd.concat([ew, spy], axis=1).dropna()
    j = j[(j.index >= a) & (j.index <= b)]
    d = sharpe(j.iloc[:, 0]) - sharpe(j.iloc[:, 1])
    se, boots = boot_se(j.iloc[:, 0], j.iloc[:, 1])
    return {"window": [a, b], "n_days": int(len(j)), "ew_sharpe": round(sharpe(j.iloc[:, 0]), 3),
            "spy_sharpe": round(sharpe(j.iloc[:, 1]), 3), "diff": round(d, 3), "boot_se": round(se, 3),
            "z": round(d / se, 3), "ci95": [round(d - 1.96 * se, 3), round(d + 1.96 * se, 3)],
            "ew_ann_ret_pct": round(float(j.iloc[:, 0].mean() * 252 * 100), 2), "spy_ann_ret_pct": round(float(j.iloc[:, 1].mean() * 252 * 100), 2)}


def main():
    ew, spy, nnames = load()
    main_p = period(ew, spy, "2020-01-02", "2026-12-11")
    ctx = period(ew, spy, "2010-01-04", "2019-12-31")
    res = {"id": "R10-01", "n_stocks": nnames, "primary_2020_plus": main_p, "context_pre2020": ctx,
           "hypothesis": "2020+ Sharpe(EW38)-Sharpe(SPY) < +0.10", "z_program": 3.7484, "n_program": 281}
    res["hypothesis_supported"] = bool(main_p["diff"] < 0.10)
    res["kill_rule_fired"] = bool(main_p["diff"] >= 0.30)
    res["verdict"] = "HYPOTHESIS-SUPPORTED" if res["hypothesis_supported"] else "HYPOTHESIS-REJECTED"
    json.dump(res, open(pathlib.Path(__file__).parent / "results.json", "w"), indent=2)
    print("VERDICT", res["verdict"], "| 2020+ diff", main_p["diff"], "CI", main_p["ci95"], "z", main_p["z"])
    print("2020+ Sharpe EW38", main_p["ew_sharpe"], "vs SPY", main_p["spy_sharpe"], "| pre-2020 (context) diff", ctx["diff"], "CI", ctx["ci95"])


if __name__ == "__main__":
    main()
