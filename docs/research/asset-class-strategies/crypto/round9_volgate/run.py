import json, math, pathlib, hashlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]   # ...\asset-class-strategies
COST = 0.0020
Z_PROG, N_PROG = 3.7475, 280
FOLD_EDGES = (0.40, 0.52, 0.64, 0.76, 0.88, 1.0)
VARIANTS = ["V1_trend", "V2_trend_vp40", "V3_trend_vp60", "V4_trend_vp80", "V5_vp60_only", "V6_trend_vp60_inv"]


def load():
    d = pd.read_csv(ROOT / "crypto" / "BTCUSDT_1d.csv")
    d.index = pd.to_datetime(d.date).dt.normalize()
    px = d.close.sort_index()
    tb = pd.read_csv(ROOT / "data_fred" / "DTB3.csv")
    tb["d"] = pd.to_datetime(tb.observation_date)
    cash = pd.to_numeric(tb.set_index("d")["DTB3"], errors="coerce").ffill().shift(1) / 100 / 365
    cash = cash.reindex(px.index).ffill().fillna(0.0)
    return px, cash


def sharpe(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    return 0.0 if len(x) < 30 or x.std() == 0 else x.mean() / x.std() * math.sqrt(365)


def signals(px):
    ret = px.pct_change()
    sma = px.rolling(100).mean()
    vol = ret.rolling(20).std() * math.sqrt(365)
    vp = vol.rolling(252).rank(pct=True)
    trend = (px > sma)
    return {
        "V1_trend": trend,
        "V2_trend_vp40": trend & (vp < 0.40),
        "V3_trend_vp60": trend & (vp < 0.60),
        "V4_trend_vp80": trend & (vp < 0.80),
        "V5_vp60_only": (vp < 0.60),
        "V6_trend_vp60_inv": trend & (vp > 0.60),
    }


def simulate(px, cash, sig, cost=COST):
    ret = px.pct_change().fillna(0.0)
    pos = sig.astype(float).shift(1).fillna(0.0)          # next-bar execution
    turn = pos.diff().abs().fillna(pos.abs())
    return pos * ret + (1 - pos) * cash - turn * cost


def bench(px, cash, cost=COST):
    ret = px.pct_change().fillna(0.0)
    out = ret.copy()
    out.iloc[0] -= cost
    return out


def boot_se(a, b, n=2000, blk=20, seed=0):
    rng = np.random.default_rng(seed)
    x = pd.concat([a, b], axis=1).dropna().values
    m = len(x); out = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + blk) % m for s in rng.integers(0, m, m // blk + 1)])[:m]
        s = x[idx]; out.append(sharpe(s[:, 0]) - sharpe(s[:, 1]))
    return float(np.std(out, ddof=1))


def mdd(x):
    c = (1 + x).cumprod(); return float((c / c.cummax() - 1).min())


def main():
    px, cash = load()
    sig = signals(px)
    per = {k: simulate(px, cash, s) for k, s in sig.items()}
    b = bench(px, cash)
    start = per["V1_trend"].index[300]
    per = {k: v[start:] for k, v in per.items()}; b = b[start:]
    n = len(b); edges = [int(round(e * n)) for e in FOLD_EDGES]
    oos, oosb, picks, fold_exc = pd.Series(dtype=float), pd.Series(dtype=float), [], []
    for k in range(5):
        tr = slice(0, edges[k]); te = slice(edges[k], edges[k + 1])
        best = max(per, key=lambda v: sharpe(per[v].iloc[tr]))
        picks.append(best)
        oos = pd.concat([oos, per[best].iloc[te]]); oosb = pd.concat([oosb, b.iloc[te]])
        fold_exc.append(sharpe(per[best].iloc[te]) - sharpe(b.iloc[te]))
    diff = sharpe(oos) - sharpe(oosb); se = boot_se(oos, oosb); z = diff / se if se else 0.0
    per_v = {}
    for k, s in per.items():
        per_v[k] = {"net_sharpe": round(sharpe(s), 3), "bh_sharpe": round(sharpe(b), 3),
                    "diff": round(sharpe(s) - sharpe(b), 3),
                    "ann_return_pct": round(float((1 + s).prod() ** (365 / len(s)) - 1) * 100, 2),
                    "maxdd_pct": round(mdd(s) * 100, 1), "time_in_market": round(float((sig[k].shift(1).fillna(0))[start:].mean()), 3),
                    "turnover_per_year": round(float(sig[k].diff().abs()[start:].sum()) / (n / 365), 1)}
    oos2 = pd.Series(dtype=float)
    for k in range(5):
        te = slice(edges[k], edges[k + 1])
        s = simulate(px, cash, sig[picks[k]], cost=2 * COST)[start:]
        oos2 = pd.concat([oos2, s.iloc[te]])
    res = {
        "id": "R9-01", "study": "BTC vol-percentile x SMA100 regime gate", "window": [str(per["V1_trend"].index[0].date()), str(per["V1_trend"].index[-1].date())],
        "n_days_oos_start": n, "n_variants": len(VARIANTS), "n_program": N_PROG, "z_program": Z_PROG,
        "walkforward": {"picks": picks, "net_sharpe": round(sharpe(oos), 3), "bh_sharpe": round(sharpe(oosb), 3),
                        "diff": round(diff, 3), "boot_se": round(se, 3), "z": round(z, 3),
                        "ci95": [round(diff - 1.96 * se, 3), round(diff + 1.96 * se, 3)],
                        "fold_excess": [round(x, 3) for x in fold_exc], "folds_positive": int(sum(1 for x in fold_exc if x > 0)),
                        "ann_return_pct": round(float((1 + oos).prod() ** (365 / len(oos)) - 1) * 100, 2),
                        "bh_ann_return_pct": round(float((1 + oosb).prod() ** (365 / len(oosb)) - 1) * 100, 2),
                        "maxdd_pct": round(mdd(oos) * 100, 1), "bh_maxdd_pct": round(mdd(oosb) * 100, 1),
                        "x2_net_sharpe": round(sharpe(oos2), 3),
                        "x2_ann_return_pct": round(float((1 + oos2).prod() ** (365 / len(oos2)) - 1) * 100, 2)},
        "per_variant_full_window": per_v,
        "data_sha256_16": hashlib.sha256((ROOT / "crypto" / "BTCUSDT_1d.csv").read_bytes()).hexdigest()[:16],
    }
    wf = res["walkforward"]
    kill = {"diff_lt_0.10": bool(wf["diff"] < 0.10), "ci_includes_0": bool(wf["ci95"][0] <= 0),
            "x2_return_below_bench": bool(wf["x2_ann_return_pct"] < wf["bh_ann_return_pct"]), "folds_lt_3": bool(wf["folds_positive"] < 3)}
    res["kill_rules_fired"] = kill
    if wf["diff"] > 0 and wf["ci95"][0] > 0 and wf["z"] >= Z_PROG and wf["folds_positive"] >= 3 and not kill["x2_return_below_bench"]:
        res["verdict"] = "PASS"
    elif wf["diff"] > 0 and wf["ci95"][0] > 0:
        res["verdict"] = "CANDIDATE-EXPLORATORY"
    else:
        res["verdict"] = "NO-IMPROVEMENT"
    (pathlib.Path(__file__).parent / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("VERDICT", res["verdict"], "| z", wf["z"], "| diff", wf["diff"], "CI", wf["ci95"], "| folds+", wf["folds_positive"], "/5")
    print("picks", picks, "| Sharpe", wf["net_sharpe"], "vs B&H", wf["bh_sharpe"], "| ret", wf["ann_return_pct"], "vs", wf["bh_ann_return_pct"], "| maxDD", wf["maxdd_pct"], "vs", wf["bh_maxdd_pct"], "| 2x", wf["x2_net_sharpe"], wf["x2_ann_return_pct"])
    print("kill", kill)
    for k, v in per_v.items():
        print(k, v)


if __name__ == "__main__":
    main()
