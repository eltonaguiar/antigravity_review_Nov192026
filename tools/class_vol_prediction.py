#!/usr/bin/env python3
"""What is actually predictable per asset class, and does it buy anything?

Direction is a null in this estate: five independent formulations, no class survives. The
peer note of 2026-11-30 says the same thing from the other side -- volatility and magnitude
ARE predictable (BTC OOS R2 0.188, lift 3.1 on P(-10% in 16h) after a 2-sigma break). This
tool tests that claim per asset class and then converts it into sizing, because a volatility
forecast that cannot improve a portfolio is a curiosity, not an improvement.

Three questions, in order:

  1. PREDICTABLE?  OOS R2 of forward 10-day realized volatility from information available
     at t only (trailing vol at three horizons, a 2-sigma break flag, vol-of-vol, |last ret|).
     Fit window 2004-2019, prove window 2020-2026. Pooled per class, not per symbol.
  2. ACTIONABLE?   exposure = target_vol / predicted_vol clipped to [0, 1], charged class
     round-trip cost on every exposure change, compared against plain buy-and-hold AND
     against trailing-vol targeting (the version that needs no model at all).
  3. HONEST?       The model must beat the trailing baseline, not just buy-and-hold. Otherwise
     the "prediction" is one more lookback dressed up as foresight.

Paper only. Nothing here is wired to live sizing.

Usage
    python tools/class_vol_prediction.py                # run and print
    python tools/class_vol_prediction.py --write        # + docs/class_vol_prediction.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = os.environ.get("EDGE_DATA", r"C:/Users/zerou/diag/edge/data")
OUT = os.path.join(DOCS, "class_vol_prediction.json")

IS_END = "2019-12-31"
OOS_START = "2020-01-01"
HORIZON = 10                # forward window, trading days
TARGET_VOL = 0.15           # annualized exposure target
VOL_CAP = 1.0               # never lever up
TRADING_DAYS = 252

COST_BPS_RT = {
    "CRYPTO": 20.0, "EQUITY": 10.0, "ETF": 6.0, "FOREX": 4.0,
    "FUTURES": 4.0, "COMMODITY": 10.0, "BOND": 6.0, "PENNY": 40.0,
}

FEATURES = ["log_vol20", "log_vol60", "log_vol5", "break2s", "vol_of_vol", "abs_last_ret"]


def universes():
    import glob
    files = sorted(os.path.basename(f)[:-4] for f in glob.glob(os.path.join(DATA, "*.csv")))
    have = set(files)
    reserved = {"SPY", "QQQ", "IWM", "DIA", "EEM", "XLE", "XLF", "XLK",
                "GLD", "SLV", "USO", "TLT", "IEF", "LQD", "HYG"}
    u = {
        "CRYPTO": [s for s in files if s.endswith("-USD")],
        "FOREX": [s for s in files if s.endswith("_X")],
        "FUTURES": [s for s in files if s.endswith("_F")],
        "ETF": [s for s in ("SPY", "QQQ", "IWM", "DIA", "EEM", "XLE", "XLF", "XLK") if s in have],
        "COMMODITY": [s for s in ("GLD", "SLV", "USO") if s in have],
        "BOND": [s for s in ("TLT", "IEF", "LQD", "HYG") if s in have],
    }
    u["EQUITY"] = [s for s in files if not s.endswith(("-USD", "_X", "_F")) and s not in reserved]
    return {k: v for k, v in u.items() if v}


_CACHE = {}


def load(symbol):
    if symbol in _CACHE:
        return _CACHE[symbol]
    path = os.path.join(DATA, symbol + ".csv")
    df = None
    try:
        df = pd.read_csv(path, usecols=["Date", "Close"])
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df = df.dropna().drop_duplicates("Date").set_index("Date").sort_index()
        df = df[df["Close"] > 0]
        if len(df) <= 400:
            df = None
    except Exception:
        df = None
    _CACHE[symbol] = df
    return df


def frame(symbol):
    """Per-symbol feature/target table. Every feature uses information up to t; the target
    is the realized volatility of t+1..t+H, so it is strictly future and never a feature."""
    df = load(symbol)
    if df is None:
        return None
    r = df["Close"].pct_change()
    f = pd.DataFrame(index=df.index)
    r = r.replace([np.inf, -np.inf], np.nan)
    vol5 = r.rolling(5).std()
    vol20 = r.rolling(20).std()
    vol60 = r.rolling(60).std()
    f["log_vol5"] = np.log(vol5.replace(0, np.nan))
    f["log_vol20"] = np.log(vol20.replace(0, np.nan))
    f["log_vol60"] = np.log(vol60.replace(0, np.nan))
    # 2-sigma break: any |r| > 2 * trailing sigma within the last 3 days (peer's predictor)
    sd = vol20.replace(0, np.nan)
    f["break2s"] = ((r.abs() > 2.0 * sd).rolling(3).max()).astype(float)
    # vol-of-vol: dispersion of the 20d vol over the last 60 days, normalised
    f["vol_of_vol"] = (vol20.rolling(60).std() / vol20.rolling(60).mean()).replace([np.inf, -np.inf], np.nan)
    f["abs_last_ret"] = r.abs()
    # target: forward H-day realized vol, annualized, as log
    fwd = r.shift(-1).rolling(HORIZON).std().shift(-(HORIZON - 1))
    f["y_log"] = np.log(fwd.replace(0, np.nan) * np.sqrt(TRADING_DAYS))
    f["y_lvl"] = fwd * np.sqrt(TRADING_DAYS)
    f["ret_next"] = r.shift(-1)          # what tomorrow actually delivers, for the sizing test
    f["ret"] = r
    f["symbol"] = symbol
    return f.dropna(subset=["y_log"] + FEATURES)


def ols_fit(X, y):
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    Z = np.column_stack([np.ones(len(Z)), Z])
    beta, *_ = np.linalg.lstsq(Z, y, rcond=None)
    return {"mu": mu, "sd": sd, "beta": beta}


def ols_pred(model, X):
    Z = (X - model["mu"]) / model["sd"]
    Z = np.column_stack([np.ones(len(Z)), Z])
    return Z @ model["beta"]


def r2(y_true, y_pred):
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0


def perf(daily):
    d = pd.Series(daily).dropna()
    if len(d) < 60:
        return {"sharpe": None, "cagr_pct": None, "max_dd_pct": None, "n_days": int(len(d))}
    mu = float(d.mean()) * TRADING_DAYS
    sd = float(d.std())
    sharpe = mu / (sd * np.sqrt(TRADING_DAYS)) if sd > 0 else 0.0
    eq = (1.0 + d).cumprod()
    cagr = float(eq.iloc[-1] ** (TRADING_DAYS / len(d)) - 1.0) * 100.0
    dd = float((eq / eq.cummax() - 1.0).min()) * 100.0
    return {"sharpe": round(sharpe, 3), "cagr_pct": round(cagr, 2),
            "max_dd_pct": round(dd, 1), "n_days": int(len(d))}


def run_class(cls, symbols):
    frames = [frame(s) for s in symbols]
    frames = [f for f in frames if f is not None and len(f) > 300]
    if len(frames) < 1:
        return {"symbols": symbols, "error": "no usable panels"}
    allf = pd.concat(frames).sort_index()

    is_mask = allf.index <= IS_END
    oos_mask = allf.index >= OOS_START
    X_is, y_is = allf.loc[is_mask, FEATURES].to_numpy(float), allf.loc[is_mask, "y_log"].to_numpy(float)
    X_oos, y_oos = allf.loc[oos_mask, FEATURES].to_numpy(float), allf.loc[oos_mask, "y_log"].to_numpy(float)
    if len(X_is) < 500 or len(X_oos) < 200:
        return {"symbols": symbols, "error": "insufficient rows", "n_is": int(len(X_is)), "n_oos": int(len(X_oos))}

    model = ols_fit(X_is, y_is)
    pred_oos = ols_pred(model, X_oos)
    # baseline that needs no model: trailing 20d vol carries forward (random-walk in log vol)
    # BASELINE HONESTY: a nested model fitted on IS using ONLY trailing vol at three horizons.
    # Comparing against raw trailing log-vol (an unfitted level) produces absurd R2 like -19
    # because of a constant bias, which flatters the full model. This is the fair comparison.
    base_feats = ["log_vol5", "log_vol20", "log_vol60"]
    base_model = ols_fit(allf.loc[is_mask, base_feats].to_numpy(float), y_is)
    base_oos = ols_pred(base_model, allf.loc[oos_mask, base_feats].to_numpy(float))
    # direction check, for completeness: does the same information predict the SIGN of tomorrow?
    dir_r2 = r2(np.sign(allf.loc[oos_mask, "ret_next"].to_numpy(float)),
                np.sign(ols_pred(ols_fit(X_is, np.sign(allf.loc[is_mask, "ret_next"].to_numpy(float))), X_oos)))

    # --- sizing test: predicted vol vs trailing vol vs static, same universe, same costs
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4
    daily = {"static": [], "trailing": [], "model": []}
    idx_all = None
    per_symbol = {}
    for f in frames:
        f = f.sort_index()
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        w_model = np.clip(TARGET_VOL / pv, 0.0, VOL_CAP)
        w_trail = np.clip(TARGET_VOL / np.exp(f["log_vol20"].to_numpy(float)), 0.0, VOL_CAP)
        r_next = f["ret_next"].to_numpy(float)
        oos = (f.index >= OOS_START)
        w_model = np.where(oos, w_model, 0.0)
        w_trail = np.where(oos, w_trail, 0.0)
        r_next = np.where(oos, r_next, 0.0)
        # exposure decided at t is applied to the return of t+1 (already aligned: ret_next)
        s = pd.Series(np.zeros(len(f)), index=f.index)
        t = pd.Series(np.zeros(len(f)), index=f.index)
        st = pd.Series(np.zeros(len(f)), index=f.index)
        prev_m = prev_t = 0.0
        for i in range(len(f)):
            wm, wt = w_model[i], w_trail[i]
            s.iat[i] = r_next[i]
            t.iat[i] = wt * r_next[i] - abs(wt - prev_t) * cost
            st.iat[i] = wm * r_next[i] - abs(wm - prev_m) * cost
            prev_m, prev_t = wm, wt
        per_symbol[f["symbol"].iloc[0]] = (s, t, st)
    # equal-weight portfolio across symbols
    keys = list(per_symbol)
    frame_all = pd.DataFrame({k: per_symbol[k][0] for k in keys})
    frame_tr = pd.DataFrame({k: per_symbol[k][1] for k in keys})
    frame_md = pd.DataFrame({k: per_symbol[k][2] for k in keys})
    oos_all = (frame_all.index >= OOS_START)
    daily["static"] = frame_all.loc[oos_all].mean(axis=1)
    daily["trailing"] = frame_tr.loc[oos_all].mean(axis=1)
    daily["model"] = frame_md.loc[oos_all].mean(axis=1)

    res = {
        "symbols": symbols,
        "n_is": int(len(X_is)), "n_oos": int(len(X_oos)),
        "oos_r2_log_vol_model": round(r2(y_oos, pred_oos), 4),
        "oos_r2_log_vol_baseline": round(r2(y_oos, base_oos), 4),
        "oos_r2_delta_over_baseline": round(r2(y_oos, pred_oos) - r2(y_oos, base_oos), 4),
        "baseline_definition": "IS-fitted OLS on trailing log vol at 5/20/60d only",
        "oos_r2_direction": round(dir_r2, 4),
        "coef": {k: round(float(v), 4) for k, v in zip(["intercept"] + FEATURES, model["beta"])},
    }
    for name, series in daily.items():
        res[name] = perf(series)
    # paired advantage of model over trailing baseline on daily returns
    d = (daily["model"] - daily["trailing"]).dropna()
    if len(d) > 60 and d.std() > 0:
        res["model_minus_trailing"] = {
            "mean_bps_yr": round(float(d.mean()) * TRADING_DAYS * 1e4, 1),
            "t": round(float(d.mean() / (d.std() / np.sqrt(len(d)))), 2),
        }
    res["verdict"] = classify(res)
    return res


def classify(r):
    if r.get("oos_r2_log_vol_model") is None:
        return "NO DATA"
    beats_base_pred = (r.get("oos_r2_delta_over_baseline") or 0) > 0.01
    m, t_, s = r.get("model") or {}, r.get("trailing") or {}, r.get("static") or {}
    if not beats_base_pred:
        return "vol forecast adds nothing over trailing vol"
    if m.get("sharpe") is None:
        return "no sizing result"
    if m["sharpe"] < t_.get("sharpe", -9):
        return "predictable but not actionable (loses to trailing targeting)"
    if m["sharpe"] < s.get("sharpe", -9):
        return "predictable but loses to buy-and-hold"
    mt = r.get("model_minus_trailing") or {}
    if mt.get("t", 0) is None or mt.get("t", 0) < 1.64:
        return "predictable, better than both, not significant (t<1.64)"
    return "PREDICTABLE AND ACTIONABLE (paper)"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", default=None)
    args = ap.parse_args(argv)

    u = universes()
    if args.only:
        u = {k: v for k, v in u.items() if k == args.only.upper()}
    out = {"generated_at_utc": pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
           "is_window": ".." + IS_END, "prove_window": OOS_START + "..",
           "horizon_days": HORIZON, "target_vol": TARGET_VOL,
           "features": FEATURES, "classes": {}}
    for cls, syms in u.items():
        try:
            r = run_class(cls, syms)
        except Exception as e:  # a class must not take the run down
            r = {"symbols": syms, "error": "%s: %s" % (type(e).__name__, e)}
        out["classes"][cls] = r
        rr = r.get("oos_r2_log_vol_model")
        print("%-10s R2 model %-8s base %-8s dir %-8s | sharpe static %-7s trail %-7s model %-7s | %s"
              % (cls, rr, r.get("oos_r2_log_vol_baseline"), r.get("oos_r2_direction"),
                 (r.get("static") or {}).get("sharpe"), (r.get("trailing") or {}).get("sharpe"),
                 (r.get("model") or {}).get("sharpe"), r.get("verdict", r.get("error", ""))))
    if args.write:
        os.makedirs(DOCS, exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", OUT)
    return out


if __name__ == "__main__":
    main()
