#!/usr/bin/env python3
"""Exploratory Binance spot forecasts; no order execution."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

START = pd.Timestamp("2026-11-12T00:00:00Z")
SPLIT = pd.Timestamp("2026-12-03T00:00:00Z")
END = pd.Timestamp("2026-12-13T00:00:00Z")
STEP = pd.Timedelta(minutes=5)
HORIZONS = (1, 3, 12, 36)
FEATURES = ("r1", "r3", "r12", "r36", "vol12", "vol36", "volume_ratio")
ROOT = Path(__file__).resolve().parent


def validate(df, symbol):
    expected = pd.date_range(START, END - STEP, freq=STEP)
    if not pd.DatetimeIndex(df.open_time).equals(expected):
        raise ValueError(f"{symbol}: missing, duplicate or unexpected bars")
    if (df.close <= 0).any() or (df.volume < 0).any():
        raise ValueError(f"{symbol}: invalid price or volume")


def fetch(symbol):
    rows = []
    start = int(START.timestamp() * 1000)
    end = int(END.timestamp() * 1000)
    while start < end:
        response = requests.get(
            "https://api.binance.com/api/v3/klines",
            params={"symbol": symbol, "interval": "5m", "startTime": start,
                    "endTime": end - 1, "limit": 1000},
            timeout=30,
        )
        response.raise_for_status()
        batch = response.json()
        if not batch:
            raise ValueError(f"{symbol}: empty batch at {start}")
        rows.extend(batch)
        next_start = int(batch[-1][0]) + int(STEP.total_seconds() * 1000)
        if next_start <= start:
            raise ValueError(f"{symbol}: non-advancing response")
        start = next_start
    df = pd.DataFrame({
        "open_time": pd.to_datetime([r[0] for r in rows], unit="ms", utc=True),
        "close": [float(r[4]) for r in rows],
        "volume": [float(r[5]) for r in rows],
    })
    validate(df, symbol)
    path = ROOT / f"{symbol}_5m.csv"
    df.to_csv(path, index=False, float_format="%.8f")
    return df, hashlib.sha256(path.read_bytes()).hexdigest()


def dataset(df, horizon):
    close = df.close
    ret = close.pct_change(fill_method=None)
    x = pd.DataFrame({
        "r1": ret, "r3": close.pct_change(3, fill_method=None),
        "r12": close.pct_change(12, fill_method=None),
        "r36": close.pct_change(36, fill_method=None),
        "vol12": ret.rolling(12).std(), "vol36": ret.rolling(36).std(),
        "volume_ratio": df.volume / df.volume.rolling(36).mean() - 1,
        "target": close.shift(-horizon) / close - 1,
        "decision": df.open_time + STEP,
    })
    x["target_time"] = x.decision + horizon * STEP
    return x.replace([np.inf, -np.inf], np.nan).dropna()


def split_dataset(d, horizon):
    train = d[(d.decision < SPLIT) & (d.target_time <= SPLIT)]
    test = d[(d.decision >= SPLIT) & (d.target_time <= END)].iloc[::horizon]
    if train.empty or test.empty:
        raise ValueError("empty train or test")
    return train, test


def measure(df, horizon):
    train, test = split_dataset(dataset(df, horizon), horizon)
    model = make_pipeline(StandardScaler(), Ridge(alpha=100.0))
    model.fit(train[list(FEATURES)], train.target)
    y = test.target.to_numpy()
    pred = model.predict(test[list(FEATURES)])
    zero_rmse = np.sqrt(np.mean(y ** 2))
    model_rmse = np.sqrt(np.mean((pred - y) ** 2))
    return {
        "horizon_minutes": horizon * 5, "train_n": len(train), "test_n_nonoverlap": len(test),
        "zero_rmse_bps": round(float(zero_rmse * 10000), 4),
        "ridge_rmse_bps": round(float(model_rmse * 10000), 4),
        "rmse_improvement_pct": round(float(100 * (1 - model_rmse / zero_rmse)), 3),
        "ridge_direction_accuracy_pct": round(float(100 * np.mean(np.sign(pred) == np.sign(y))), 2),
        "always_up_accuracy_pct": round(float(100 * np.mean(y > 0)), 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true",
                        help="read saved CSVs instead of downloading bars")
    args = parser.parse_args()
    result = {
        "source": "https://api.binance.com/api/v3/klines",
        "interval": "5m", "start": START.isoformat(), "split": SPLIT.isoformat(),
        "end_exclusive_bar_open": END.isoformat(), "model": "standardized Ridge(alpha=100)",
        "features": FEATURES, "symbols": {},
    }
    for symbol in ("BTCUSDT", "ETHUSDT"):
        if args.offline:
            path = ROOT / f"{symbol}_5m.csv"
            df = pd.read_csv(path, parse_dates=["open_time"])
            validate(df, symbol)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            df, digest = fetch(symbol)
        result["symbols"][symbol] = {
            "bars": len(df), "csv_sha256": digest,
            "results": [measure(df, h) for h in HORIZONS],
        }
    (ROOT / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
