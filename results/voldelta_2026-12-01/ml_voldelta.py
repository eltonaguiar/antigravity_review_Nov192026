#!/usr/bin/env python3
"""
H-273 - Does a CHANGE in volatility predict price DIRECTION?

Hypothesis: the *delta* of realized volatility (not its level, not a vol-regime
label, not volume-confirmed trend, not gap reversion, not candle features)
carries directional information about next-1 and next-5 day returns.

Data: cached daily OHLCV in data/research_cache (SPY, QQQ, BTC_USD, ETH_USD, GLD).

Design (no lookahead):
  * All features computed from data up to and including close t.
  * Entry assumption: fill at close t (the same close used in the features);
    exit at close t+h. Targets are close_t -> close_t+h, consistent with it.
  * Walk-forward: rolling 750d train / 125d test, purge = h days at the tail of
    every training window, plus one final fold predicting the 30% OOS block.
  * Chronological 70% / 30% split; last 30% is untouched OOS.
  * Costs 5/10/12 bp per side charged on every position change.
  * Permutation test: contiguous blocks of (label, return) shuffled and the whole
    pipeline REFIT - block structure preserves local autocorrelation, so the null
    is not inflated by overlapping 5-day targets.
  * Benjamini-Hochberg FDR over the full family + Bonferroni.

Usage: python3 /tmp/ml_voldelta.py --perms 200 --jobs 5
"""
import argparse
import json
import math
import os
import time
import warnings

# pin BLAS/OMP threads: several worker processes would otherwise oversubscribe
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import (HistGradientBoostingClassifier,
                              HistGradientBoostingRegressor)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")

CACHE = Path.home() / "findtorontoevents_antigravity.ca/data/research_cache"
ASSETS = {"SPY": "SPY.csv", "QQQ": "QQQ.csv", "BTC-USD": "BTC_USD.csv",
          "ETH-USD": "ETH_USD.csv", "GLD": "GLD.csv"}
HORIZONS = (1, 5)
SIDES_BP = (5, 10, 12)
TRAIN_LEN = 750
TEST_LEN = 125
MIN_TRAIN = 250
ANN = 252.0
VOLFEATS = ["d_rv20", "d_logrv20", "d_rv5", "d_logrv5", "accel_rv20", "z_d_rv20",
            "d_rv20_l1", "d_logrv20_l1"]
RULE_COLS = {"rule_d_rv20": "d_rv20", "rule_d_logrv20": "d_logrv20",
             "rule_d_rv5": "d_rv5"}
MODELS = ["logit", "hgb", "logit_h272", "hgb_h272"]
VARIANTS = list(RULE_COLS) + MODELS
VARIANTS_ALL = VARIANTS + [v + "_inv" for v in VARIANTS]


# ---------------------------------------------------------------- data / feats
def load(sym):
    f = CACHE / ASSETS[sym]
    if not f.exists():
        raise FileNotFoundError(f"missing data for {sym}: {f}")
    df = pd.read_csv(f, parse_dates=["Date"]).sort_values("Date")
    df = df.drop_duplicates("Date").set_index("Date")
    df.columns = [c.capitalize() for c in df.columns]
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    return df[df["Close"] > 0]


def build(df):
    d = df.copy()
    close = d["Close"]
    lr = np.log(close / close.shift(1))
    d["ret1"] = close / close.shift(1) - 1.0
    rv5 = lr.rolling(5).std(ddof=1) * 1e4
    rv20 = lr.rolling(20).std(ddof=1) * 1e4
    d["rv5"], d["rv20"] = rv5, rv20
    d["d_rv20"] = rv20 - rv20.shift(1)
    d["d_rv5"] = rv5 - rv5.shift(1)
    d["d_logrv20"] = np.log(rv20 / rv20.shift(1))
    d["d_logrv5"] = np.log(rv5 / rv5.shift(1))
    d["accel_rv20"] = d["d_rv20"] - d["d_rv20"].shift(1)
    mu = rv20.rolling(250, min_periods=60).mean()
    sd = rv20.rolling(250, min_periods=60).std(ddof=1)
    d["z_d_rv20"] = (rv20 - mu) / sd
    d["d_rv20_l1"] = d["d_rv20"].shift(1)
    d["d_logrv20_l1"] = d["d_logrv20"].shift(1)
    for h in HORIZONS:
        fwd = close.shift(-h) / close - 1.0
        d[f"fwd{h}"] = fwd
        d[f"y{h}"] = np.where(fwd.isna(), np.nan, (fwd > 0).astype(float))
    return d.drop(columns=["Open", "High", "Low", "Volume"])


# --------------------------------------------------------------------- folds
def make_folds(n, split_idx, horizon):
    folds, start = [], MIN_TRAIN
    while start + TEST_LEN <= split_idx:
        tr_end = start - horizon
        if tr_end < MIN_TRAIN:
            start += TEST_LEN
            continue
        folds.append((max(0, tr_end - TRAIN_LEN), tr_end, start, start + TEST_LEN))
        start += TEST_LEN
    tr_end = split_idx - horizon
    folds.append((max(0, tr_end - TRAIN_LEN), tr_end, split_idx, n))
    return folds


# --------------------------------------------------------------- H-272 model
def tgt_h272(df):
    close = df["Close"]
    lr = np.log(close / close.shift(1))
    v = df["Volume"]
    X = pd.DataFrame(index=df.index)
    X["rv5"] = lr.rolling(5).std() * 1e4
    X["rv10"] = lr.rolling(10).std() * 1e4
    X["rv20"] = lr.rolling(20).std() * 1e4
    X["rv_ratio"] = X["rv5"] / X["rv20"]
    X["vov"] = lr.rolling(10).std().diff().abs().rolling(10).mean() * 1e4
    for lag in (1, 2, 5, 10):
        X[f"ret_lag{lag}"] = lr.shift(lag)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    X["rsi14"] = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    X["vol_ratio"] = v / v.rolling(20).mean()
    X["dow"] = df.index.day_of_week
    y = (lr.rolling(20).std() * 1e4).shift(-1)
    return X.to_numpy(float), y.to_numpy(float)


def h272_forecast_col(Xh, yh, folds, n):
    """Per-fold next-day rv20 LEVEL forecast. Only test blocks get values, so the
    column never leaks into its own training rows."""
    out = np.full(n, np.nan)
    okh = np.all(np.isfinite(Xh), axis=1) & np.isfinite(yh)
    for (a, b, c, e) in folds:
        ra, rc = np.arange(a, b), np.arange(c, e)
        tr = ra[okh[ra]]
        te = rc[okh[rc]]
        if len(tr) < MIN_TRAIN or len(te) < 10:
            continue
        m = HistGradientBoostingRegressor(max_depth=3, max_iter=80,
                                          learning_rate=0.08,
                                          l2_regularization=1.0, random_state=42)
        m.fit(Xh[tr], yh[tr])
        out[te] = m.predict(Xh[te])
    return out


# ------------------------------------------------------------------ metrics
def sharpe(r):
    r = np.asarray(r, float)
    r = r[np.isfinite(r)]
    if len(r) < 30 or r.std(ddof=1) == 0:
        return float("nan")
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ANN))


def evaluate(score, y, fwd, ret1, mask, sides=SIDES_BP):
    s = np.asarray(score, float)
    pos = np.where(np.isfinite(s), np.sign(s), 0.0)
    ok = mask & np.isfinite(s) & np.isfinite(y)
    out = {"n_trades": int(np.sum((pos != 0) & mask)),
           "n_signal_days": int(np.sum(ok))}
    if ok.sum() < 30:
        return out
    up = (fwd[ok] - 1.0) > 0
    out["hit"] = float(np.mean((s[ok] > 0) == up))
    out["hit_long_baseline"] = float(np.mean(y[ok]))
    if len(np.unique(y[ok])) > 1:
        out["auc"] = float(roc_auc_score(y[ok], s[ok]))
    else:
        out["auc"] = float("nan")
    nxt = np.roll(ret1, -1)
    nxt[-1] = np.nan
    dpos = np.abs(np.diff(np.concatenate([[0.0], pos])))
    gross = pos * nxt
    for bp in sides:
        net = gross - dpos * (bp / 1e4)
        out[f"sharpe_{bp}bp"] = sharpe(net[mask])
        out[f"mean_bp_{bp}bp"] = float(np.nanmean(net[mask]) * 1e4)
    out["turnover_per_day"] = float(np.nanmean(dpos[mask]))
    return out


# ------------------------------------------------------------------ pipeline
def fit_scores(df, horizon, folds, feats, kind):
    n = len(df)
    X = df[feats].to_numpy(float)
    y = df[f"y{horizon}"].to_numpy(float)
    score = np.full(n, np.nan)
    for (a, b, c, e) in folds:
        tr, te = np.arange(a, b), np.arange(c, e)
        tr = tr[np.all(np.isfinite(X[tr]), axis=1) & np.isfinite(y[tr])]
        te = te[np.all(np.isfinite(X[te]), axis=1)]
        if len(tr) < MIN_TRAIN or len(te) < 10 or len(np.unique(y[tr])) < 2:
            continue
        mu, sd = X[tr].mean(0), X[tr].std(0)
        sd[sd == 0] = 1.0
        Xtr, Xte = (X[tr] - mu) / sd, (X[te] - mu) / sd
        if kind == "logit":
            m = LogisticRegression(C=0.5, max_iter=2000)
        else:
            m = HistGradientBoostingClassifier(max_depth=3, max_iter=120,
                                               learning_rate=0.06,
                                               l2_regularization=1.0,
                                               random_state=42)
        m.fit(Xtr, y[tr])
        score[te] = m.decision_function(Xte)
    return score


def all_scores(df, horizon, folds):
    s = {}
    for tag, col in RULE_COLS.items():
        v = df[col].to_numpy(float).copy()
        v[~np.isfinite(v)] = np.nan
        s[tag] = v
    s["logit"] = fit_scores(df, horizon, folds, VOLFEATS, "logit")
    s["hgb"] = fit_scores(df, horizon, folds, VOLFEATS, "hgb")
    s["logit_h272"] = fit_scores(df, horizon, folds, VOLFEATS + ["d_fcst_rv20"], "logit")
    s["hgb_h272"] = fit_scores(df, horizon, folds, VOLFEATS + ["d_fcst_rv20"], "hgb")
    return s


# --------------------------------------------------------------- permutation
def block_perm(n_rows, block, rng):
    nb = int(math.ceil(n_rows / block))
    order = rng.permutation(nb)
    idx = np.concatenate([np.arange(b * block, min((b + 1) * block, n_rows))
                          for b in order])
    return idx[:n_rows]


def worker(job):
    sym, horizon, perms, seed = job
    raw = load(sym)
    df = build(raw)
    n = len(df)
    split_idx = int(0.7 * n)
    folds = make_folds(n, split_idx, horizon)
    Xh, yh = tgt_h272(raw.reindex(df.index))
    df["fcst_rv20"] = h272_forecast_col(Xh, yh, folds, n)
    df["d_fcst_rv20"] = df["fcst_rv20"] - df["rv20"]
    df["d_logfcst"] = np.log(df["fcst_rv20"].clip(lower=1e-6) / df["rv20"])

    y = df[f"y{horizon}"].to_numpy(float)
    fwd = 1.0 + df[f"fwd{horizon}"].to_numpy(float)
    ret1 = df["ret1"].to_numpy(float)
    wf = np.zeros(n, bool)
    for (a, b, c, e) in folds[:-1]:
        wf[c:e] = True
    oos = np.zeros(n, bool)
    oos[split_idx:] = True

    obs = all_scores(df, horizon, folds)
    obs_all = {}
    for tag, s in obs.items():
        obs_all[tag] = {"walkforward": evaluate(s, y, fwd, ret1, wf),
                        "oos30": evaluate(s, y, fwd, ret1, oos)}
        obs_all[tag + "_inv"] = {"walkforward": evaluate(-s, y, fwd, ret1, wf),
                                 "oos30": evaluate(-s, y, fwd, ret1, oos)}

    # H-272 vol-LEVEL forecast skill - context for the parent finding
    from scipy.stats import spearmanr
    c = raw["Close"].reindex(df.index)
    real = (np.log(c / c.shift(1)).rolling(20).std() * 1e4).shift(-1).to_numpy(float)
    fcv = df["fcst_rv20"].to_numpy(float)
    rv20v = df["rv20"].to_numpy(float)
    mm = np.isfinite(fcv) & np.isfinite(real)
    h272_ctx = {}
    if mm.sum() > 50:
        h272_ctx = {"n": int(mm.sum()),
                    "spearman_ic": float(spearmanr(fcv[mm], real[mm]).statistic),
                    "r2": float(1 - np.sum((real[mm] - fcv[mm]) ** 2) /
                                np.sum((real[mm] - real[mm].mean()) ** 2)),
                    "naive_persistence_r2": float(1 - np.sum((real[mm] - rv20v[mm]) ** 2) /
                                                  np.sum((real[mm] - real[mm].mean()) ** 2))}

    block = max(10, horizon * 4)
    usable = np.where(np.isfinite(y))[0]
    null = {t: {"sharpe_12bp": [], "auc": [], "hit": []} for t in VARIANTS_ALL}
    rng = np.random.default_rng(seed)
    t0 = time.time()
    for p in range(perms):
        pi = block_perm(len(usable), block, rng)
        y_perm = y.copy()
        fwd_perm = fwd.copy()
        y_perm[usable] = y[usable][pi]
        fwd_perm[usable] = fwd[usable][pi]
        d2 = df.copy()
        d2[f"y{horizon}"] = y_perm
        sc = all_scores(d2, horizon, folds)
        for tag, s in sc.items():
            for t, v in ((tag, s), (tag + "_inv", -s)):
                ev = evaluate(v, y_perm, fwd_perm, ret1, oos)
                null[t]["sharpe_12bp"].append(ev.get("sharpe_12bp", np.nan))
                null[t]["auc"].append(ev.get("auc", np.nan))
                null[t]["hit"].append(ev.get("hit", np.nan))
        if p == 0:
            print(f"  {sym} h={horizon}: {time.time()-t0:.2f}s/perm -> est "
                  f"{perms*(time.time()-t0)/60:.1f} min", flush=True)

    res = {"asset": sym, "horizon": horizon, "rows": n,
           "start": str(df.index[0].date()), "end": str(df.index[-1].date()),
           "n_folds": len(folds), "split_idx": split_idx,
           "oos_span": [str(df.index[split_idx].date()), str(df.index[-1].date())],
           "oos_rows": int(oos.sum()),
           "h272_forecast_context": h272_ctx,
           "perm_seconds": round(time.time() - t0, 1), "variants": {}}

    for tag in VARIANTS_ALL:
        o = obs_all[tag]
        v12 = o["oos30"].get("sharpe_12bp", np.nan)
        a_null = np.array(null[tag]["auc"], float)
        a_null = a_null[np.isfinite(a_null)]
        s_null = np.array(null[tag]["sharpe_12bp"], float)
        s_null = s_null[np.isfinite(s_null)]
        h_null = np.array(null[tag]["hit"], float)
        h_null = h_null[np.isfinite(h_null)]
        obs_auc = o["oos30"].get("auc", np.nan)
        obs_hit = o["oos30"].get("hit", np.nan)
        p_s = float((np.sum(s_null >= v12) + 1) / (len(s_null) + 1)) if len(s_null) and np.isfinite(v12) else np.nan
        p_a = float((np.sum(a_null >= obs_auc) + 1) / (len(a_null) + 1)) if len(a_null) and np.isfinite(obs_auc) else np.nan
        p_h = float((np.sum(h_null >= obs_hit) + 1) / (len(h_null) + 1)) if len(h_null) and np.isfinite(obs_hit) else np.nan
        res["variants"][tag] = {
            **o,
            "perm": {"null_sharpe_12bp_mean": float(np.mean(s_null)) if len(s_null) else np.nan,
                     "null_sharpe_12bp_p95": float(np.percentile(s_null, 95)) if len(s_null) else np.nan,
                     "null_auc_mean": float(np.mean(a_null)) if len(a_null) else np.nan,
                     "p_sharpe_12bp": p_s, "p_auc": p_a, "p_hit": p_h,
                     "n_null": int(len(s_null))}}
    return res


def bh_fdr(pvals):
    p = np.array([x if (x is not None and np.isfinite(x)) else 1.0 for x in pvals], float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order] * n / (np.arange(n) + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(adj, 1.0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perms", type=int, default=200)
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--out", default="/tmp/ml_voldelta_results.json")
    args = ap.parse_args()

    jobs = [(s, h, args.perms, 1234 + 17 * i + h)
            for i, s in enumerate(ASSETS) for h in HORIZONS]
    t0 = time.time()
    if args.jobs > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.jobs) as ex:
            runs = list(ex.map(worker, jobs))
    else:
        runs = [worker(j) for j in jobs]

    out = {"hypothesis": "H-273 vol-delta -> price direction",
           "config": {"assets": list(ASSETS), "horizons": list(HORIZONS),
                      "costs_bp_per_side": list(SIDES_BP),
                      "walk_forward": {"train_len": TRAIN_LEN, "test_len": TEST_LEN,
                                       "purge_days": "= horizon"},
                      "split": "70% walk-forward / 30% untouched final OOS",
                      "permutations": args.perms,
                      "perm_method": "contiguous blocks len=max(10,4h) of "
                                     "(label,return) shuffled, whole pipeline refit",
                      "entry_assumption": "fill at close t (feature close); exit close t+h",
                      "variants": VARIANTS_ALL},
           "runs": runs, "runtime_s": round(time.time() - t0, 1)}

    fam = []
    for r in runs:
        for tag, v in r["variants"].items():
            fam.append({"asset": r["asset"], "horizon": r["horizon"], "variant": tag,
                        "sharpe_12bp": v["oos30"].get("sharpe_12bp"),
                        "sharpe_10bp": v["oos30"].get("sharpe_10bp"),
                        "sharpe_5bp": v["oos30"].get("sharpe_5bp"),
                        "wf_sharpe_12bp": v["walkforward"].get("sharpe_12bp"),
                        "hit": v["oos30"].get("hit"),
                        "auc": v["oos30"].get("auc"),
                        "n_trades": v["oos30"].get("n_trades"),
                        "p_sharpe": v["perm"]["p_sharpe_12bp"],
                        "p_auc": v["perm"]["p_auc"]})
    adj = bh_fdr([f["p_sharpe"] for f in fam])
    for f, a in zip(fam, adj):
        f["p_sharpe_bh"] = float(a)
        f["p_sharpe_bonferroni"] = (float(min(1.0, f["p_sharpe"] * len(fam)))
                                    if f["p_sharpe"] is not None and np.isfinite(f["p_sharpe"]) else np.nan)
    fam.sort(key=lambda x: -(x["sharpe_12bp"] if x["sharpe_12bp"] is not None
                             and np.isfinite(x["sharpe_12bp"]) else -99))
    out["test_family"] = fam
    out["n_tests"] = len(fam)
    out["n_survive_bh"] = int(sum(1 for f in fam if np.isfinite(f["p_sharpe_bh"]) and f["p_sharpe_bh"] < 0.05))
    Path(args.out).write_text(json.dumps(out, indent=2))
    print(f"\nwrote {args.out} tests={len(fam)} survive_BH={out['n_survive_bh']} runtime={out['runtime_s']}s", flush=True)
    for f in fam[:15]:
        print(f"{f['asset']:8s} h={f['horizon']} {f['variant']:18s} "
              f"Sh12={f['sharpe_12bp']:+.2f} hit={f['hit']:.3f} AUC={f['auc']:.3f} "
              f"p={f['p_sharpe']:.3f} BH={f['p_sharpe_bh']:.3f} n={f['n_trades']}", flush=True)


if __name__ == "__main__":
    main()
