#!/usr/bin/env python3
"""Walk-forward BTC/ETH short-horizon ML experiment (paper research only).

Pre-registered protocol (fixed before this run; see the 2026-12-13 findings doc):
- Data: Binance spot 5m klines, BTCUSDT + ETHUSDT, 2026-01-01 -> 2026-12-13 (excl).
- Horizons (bars ahead on 5m data): 1, 3, 12, 36  ==  5m, 15m, 1h, 3h.
- Decisions sampled once per horizon (step = H) so labels never overlap.
- Expanding-window walk-forward, 5 chronological test folds (fractions
  0.40/0.52/0.64/0.76/0.88/1.00 of the decision count). Training rows must
  satisfy target_time <= test_start - H bars (purge H + embargo H).
- Models: always_up, momentum_r3, drift (baselines); ridge_reg (the prior
  study's Ridge(alpha=100) on returns); logreg, hgb, lgbm, xgb classifiers.
  5 ML families x 2 symbols x 4 horizons = 40 ML cells. Bonferroni bar:
  |t| >= Phi^-1(1 - 0.05/(2*40)) ~= 3.23 on per-decision net bps @25bp.
- Costs: round-trip per decision, tiers 11 / 20 / 25 bps (perp-like / spot /
  house). Position is always +/-1 (sign of prediction), held one horizon.
- Primary pass bar (from the landed 2026-12-13 plan doc, adapted 3->5 folds):
  pooled OOS AUC >= 0.53 AND pooled net@25bp > 0 AND net@25bp > 0 in >= 3/5 folds.
No orders are placed; this is forecast/backtest measurement only.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

try:
    from scipy.stats import norm
    BONF_T = float(norm.ppf(1 - 0.05 / (2 * 40)))
except Exception:  # pragma: no cover
    BONF_T = 3.23

try:
    from lightgbm import LGBMClassifier
except Exception:  # pragma: no cover
    LGBMClassifier = None
try:
    from xgboost import XGBClassifier
except Exception:  # pragma: no cover
    XGBClassifier = None

START = pd.Timestamp("2026-01-01T00:00:00Z")
END = pd.Timestamp("2026-12-13T00:00:00Z")
STEP = pd.Timedelta(minutes=5)
HORIZONS = (1, 3, 12, 36)
WARMUP = 100
FOLD_EDGES = (0.40, 0.52, 0.64, 0.76, 0.88, 1.00)
COST_TIERS = (11, 20, 25)
FEATURES = (
    "r1", "r3", "r12", "r36", "r72", "vol12", "vol36", "volume_ratio",
    "rsi14", "ema_spread", "bb_pos20", "donchian_pos20", "hour_sin", "hour_cos",
)
BASES = ("https://api.binance.com/api/v3/klines", "https://data-api.binance.vision/api/v3/klines")
ROOT = Path(__file__).resolve().parent


def validate(df, symbol):
    expected = pd.date_range(START, END - STEP, freq=STEP)
    if len(df) > len(expected):
        df = df.iloc[: len(expected)].reset_index(drop=True)
    if not pd.DatetimeIndex(df.open_time).equals(expected[: len(df)]):
        raise ValueError(f"{symbol}: missing, duplicate or unexpected bars")
    if (df.close <= 0).any() or (df.volume < 0).any():
        raise ValueError(f"{symbol}: invalid price or volume")
    return df


def fetch(symbol):
    rows = []
    start = int(START.timestamp() * 1000)
    end = int(END.timestamp() * 1000)
    last_err = None
    session = requests.Session()
    while start < end:
        batch = None
        for base in BASES:
            try:
                r = session.get(base, params={"symbol": symbol, "interval": "5m",
                                              "startTime": start, "endTime": end - 1,
                                              "limit": 1000}, timeout=30)
                r.raise_for_status()
                batch = r.json()
                break
            except Exception as exc:  # try next base
                last_err = exc
        if not batch:
            raise ValueError(f"{symbol}: empty batch at {start}: {last_err}")
        rows.extend(batch)
        nxt = int(batch[-1][0]) + int(STEP.total_seconds() * 1000)
        if nxt <= start:
            raise ValueError(f"{symbol}: non-advancing response")
        start = nxt
    df = pd.DataFrame({
        "open_time": pd.to_datetime([r[0] for r in rows], unit="ms", utc=True),
        "close": [float(r[4]) for r in rows],
        "volume": [float(r[5]) for r in rows],
    })
    df = validate(df, symbol)
    path = ROOT / f"walkforward_{symbol}_5m.csv"
    df.to_csv(path, index=False, float_format="%.8f")
    return df, hashlib.sha256(path.read_bytes()).hexdigest()


def build_features(df):
    c = df.close
    ret = c.pct_change(fill_method=None)
    delta = c.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rsi = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    sma20 = c.rolling(20).mean()
    std20 = c.rolling(20).std()
    hi20 = df["high"] if "high" in df else c.rolling(20).max()
    lo20 = df["low"] if "low" in df else c.rolling(20).min()
    donch_range = (hi20 - lo20).replace(0, np.nan)
    hour = df.open_time.dt.hour + df.open_time.dt.minute / 60.0
    f = pd.DataFrame(index=df.index)
    f["r1"] = ret
    f["r3"] = c.pct_change(3, fill_method=None)
    f["r12"] = c.pct_change(12, fill_method=None)
    f["r36"] = c.pct_change(36, fill_method=None)
    f["r72"] = c.pct_change(72, fill_method=None)
    f["vol12"] = ret.rolling(12).std()
    f["vol36"] = ret.rolling(36).std()
    f["volume_ratio"] = df.volume / df.volume.rolling(36).mean() - 1
    f["rsi14"] = rsi
    f["ema_spread"] = (ema12 - ema26) / c
    f["bb_pos20"] = (c - sma20) / (2 * std20)
    f["donchian_pos20"] = (c - lo20) / donch_range - 0.5
    f["hour_sin"] = np.sin(2 * np.pi * hour / 24.0)
    f["hour_cos"] = np.cos(2 * np.pi * hour / 24.0)
    return f.replace([np.inf, -np.inf], np.nan)


def make_decisions(df, feats, horizon):
    idx = np.arange(WARMUP, len(df) - horizon, horizon)
    close = df.close.to_numpy()
    fwd = close[idx + horizon] / close[idx] - 1.0
    dec = pd.DataFrame(feats.iloc[idx].to_numpy(), columns=list(FEATURES))
    opens = pd.DatetimeIndex(df.open_time)
    if opens.tz is not None:
        opens = opens.tz_convert("UTC").tz_localize(None)
    open_ns = opens.as_unit("ns").asi8
    dec_times = pd.to_datetime(open_ns[idx] + STEP.value)  # naive UTC ns
    dec["decision"] = dec_times
    dec["target_time"] = dec_times + horizon * STEP
    dec["fwd_ret"] = fwd
    dec["y"] = (fwd > 0).astype(int)
    return dec.dropna(subset=list(FEATURES)).reset_index(drop=True)


def train_mask(dec, test_start, horizon):
    return dec.target_time <= (test_start - horizon * STEP)


def make_model(name):
    if name == "ridge_reg":
        return make_pipeline(StandardScaler(), Ridge(alpha=100.0)), "regressor"
    if name == "logreg":
        return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000)), "classifier"
    if name == "hgb":
        return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05,
                                               max_depth=3, random_state=0), "classifier"
    if name == "lgbm":
        if LGBMClassifier is None:
            return None, None
        return LGBMClassifier(n_estimators=200, learning_rate=0.05, num_leaves=31,
                              subsample=0.8, colsample_bytree=0.8,
                              random_state=0, verbose=-1), "classifier"
    if name == "xgb":
        if XGBClassifier is None:
            return None, None
        return XGBClassifier(n_estimators=200, learning_rate=0.05, max_depth=3,
                             subsample=0.8, colsample_bytree=0.8,
                             tree_method="hist", random_state=0), "classifier"
    raise ValueError(name)


ML_MODELS = ("ridge_reg", "logreg", "hgb", "lgbm", "xgb")
BASE_MODELS = ("always_up", "momentum_r3", "drift")


def predict_cell(name, kind, tr, te):
    """Return (score, prob_or_None, pred_ret_or_None)."""
    if name == "always_up":
        return np.ones(len(te)), None, None
    if name == "momentum_r3":
        return te.r3.to_numpy(), None, None
    if name == "drift":
        m = float(tr.fwd_ret.mean())
        return np.full(len(te), m), None, np.full(len(te), m)
    est, k = make_model(name)
    if est is None:
        return None, None, None
    if k == "regressor":
        est.fit(tr[list(FEATURES)], tr.fwd_ret)
        pred = est.predict(te[list(FEATURES)])
        return pred, None, pred
    est.fit(tr[list(FEATURES)], tr.y)
    p = est.predict_proba(te[list(FEATURES)])[:, 1]
    return p, p, None


def cell_metrics(name, y, fwd, score, prob, pred_ret, fold_id):
    if score is None or len(np.unique(y)) < 2:
        return None
    try:
        auc = float(roc_auc_score(y, score))
    except Exception:
        auc = 0.5
    sig = np.where(score >= (0.5 if prob is not None else 0.0), 1, -1)
    if name == "always_up":
        sig = np.ones(len(y), dtype=int)
    hit = float(np.mean(sig == np.where(y == 1, 1, -1)))
    gross = sig * fwd * 10000.0
    out = {
        "model": name,
        "n": int(len(y)),
        "base_up_rate": round(float(np.mean(y)), 4),
        "hit_rate": round(hit, 4),
        "hit_minus_base_pp": round(100 * (hit - float(np.mean(y))), 2),
        "auc": round(auc, 4),
        "brier": round(float(np.mean((prob - y) ** 2)), 4) if prob is not None else None,
        "gross_bps_decision": round(float(np.mean(gross)), 3),
        "always_long_gross_bps_decision": round(float(np.mean(fwd * 10000.0)), 3),
    }
    for tier in COST_TIERS:
        out[f"net@{tier}bp_bps_decision"] = round(float(np.mean(gross - tier)), 3)
    net25 = gross - 25
    sd = float(np.std(net25, ddof=1)) if len(net25) > 1 else 0.0
    mean = float(np.mean(net25))
    out["t_net@25bp"] = round(mean / (sd / np.sqrt(len(net25))), 3) if sd > 0 else None
    out["required_n_for_net25"] = int(np.ceil(7.85 * (sd / mean) ** 2)) if mean > 0 and sd > 0 else None
    if pred_ret is not None:
        out["rmse_bps"] = round(float(np.sqrt(np.mean((pred_ret - fwd) ** 2)) * 10000), 3)
        out["zero_rmse_bps"] = round(float(np.sqrt(np.mean(fwd ** 2)) * 10000), 3)
    folds = []
    for k in sorted(set(fold_id.tolist())):
        m = fold_id == k
        try:
            fa = round(float(roc_auc_score(y[m], score[m])), 4) if len(np.unique(y[m])) == 2 else None
        except Exception:
            fa = None
        folds.append({
            "fold": int(k), "n": int(m.sum()), "auc": fa,
            "hit_rate": round(float(np.mean(sig[m] == np.where(y[m] == 1, 1, -1))), 4),
            "net@25bp_bps_decision": round(float(np.mean(gross[m] - 25)), 3),
            "net@11bp_bps_decision": round(float(np.mean(gross[m] - 11)), 3),
        })
    out["folds"] = folds
    out["folds_net25_positive"] = int(sum(1 for f in folds if f["net@25bp_bps_decision"] > 0))
    out["pass_prereg"] = bool(out["auc"] >= 0.53 and out["net@25bp_bps_decision"] > 0
                             and out["folds_net25_positive"] >= 3)
    return out


def evaluate_symbol(df, symbol):
    feats = build_features(df)
    results = []
    for horizon in HORIZONS:
        dec = make_decisions(df, feats, horizon)
        m = len(dec)
        edges = [int(round(f * m)) for f in FOLD_EDGES]
        stores = {name: {"y": [], "fwd": [], "score": [], "prob": [], "pred": [], "fold": []}
                  for name in BASE_MODELS + ML_MODELS}
        for k in range(5):
            lo, hi = edges[k], edges[k + 1]
            te = dec.iloc[lo:hi]
            tr = dec.iloc[:lo][train_mask(dec.iloc[:lo], te.decision.iloc[0], horizon)]
            if len(tr) < 500 or len(te) == 0:
                continue
            for name in BASE_MODELS + ML_MODELS:
                score, prob, pred = predict_cell(name, None, tr, te)
                if score is None:
                    continue
                st = stores[name]
                st["y"].append(te.y.to_numpy())
                st["fwd"].append(te.fwd_ret.to_numpy())
                st["score"].append(np.asarray(score, dtype=float))
                st["prob"].append(np.asarray(prob, dtype=float) if prob is not None else np.full(len(te), np.nan))
                st["pred"].append(np.asarray(pred, dtype=float) if pred is not None else np.full(len(te), np.nan))
                st["fold"].append(np.full(len(te), k, dtype=int))
        for name, st in stores.items():
            if not st["y"]:
                continue
            y = np.concatenate(st["y"]); fwd = np.concatenate(st["fwd"])
            score = np.concatenate(st["score"]); fold_id = np.concatenate(st["fold"])
            prob = np.concatenate(st["prob"]); pred = np.concatenate(st["pred"])
            prob_arg = prob if not np.all(np.isnan(prob)) else None
            pred_arg = pred if not np.all(np.isnan(pred)) else None
            met = cell_metrics(name, y, fwd, score, prob_arg, pred_arg, fold_id)
            if met:
                met["symbol"] = symbol
                met["horizon_minutes"] = horizon * 5
                results.append(met)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use cached walkforward CSVs")
    ap.add_argument("--max-bars", type=int, default=None, help="truncate bars (smoke test)")
    ap.add_argument("--out", default="results_walkforward.json")
    args = ap.parse_args()
    t0 = time.time()
    result = {
        "protocol": "expanding WF, 5 folds, purge+embargo=H bars, step=H decisions",
        "data_start": START.isoformat(), "data_end_exclusive": END.isoformat(),
        "horizons_minutes": [h * 5 for h in HORIZONS],
        "features": list(FEATURES),
        "cost_tiers_bps_roundtrip": list(COST_TIERS),
        "bonferroni_t_crit_40_ml_cells": round(BONF_T, 3),
        "pass_bar": "AUC>=0.53 AND net@25bp>0 pooled AND >0 in >=3/5 folds",
        "symbols": {},
    }
    for symbol in ("BTCUSDT", "ETHUSDT"):
        if args.offline:
            path = ROOT / f"walkforward_{symbol}_5m.csv"
            df = pd.read_csv(path, parse_dates=["open_time"])
            df = validate(df, symbol)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            df, digest = fetch(symbol)
        if args.max_bars:
            df = df.iloc[: args.max_bars].reset_index(drop=True)
        cells = evaluate_symbol(df, symbol)
        result["symbols"][symbol] = {"bars": len(df), "csv_sha256": digest, "cells": cells}
        for c in cells:
            print(f"{symbol} {c['horizon_minutes']:>3}m {c['model']:<12} n={c['n']:>6} "
                  f"AUC={c['auc']:.4f} hit={c['hit_rate']:.3f} (base {c['base_up_rate']:.3f}) "
                  f"gross={c['gross_bps_decision']:>8.2f} net@25={c['net@25bp_bps_decision']:>8.2f} "
                  f"t={c['t_net@25bp']} folds+={c['folds_net25_positive']}/5 PASS={c['pass_prereg']}")
    result["runtime_seconds"] = round(time.time() - t0, 1)
    (ROOT / args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    passes = [f"{s}:{c['horizon_minutes']}m:{c['model']}"
              for s, v in result["symbols"].items() for c in v["cells"] if c["pass_prereg"]]
    print("PREREG_PASSES:", passes)
    print(f"wrote {args.out} in {result['runtime_seconds']}s")


if __name__ == "__main__":
    main()
