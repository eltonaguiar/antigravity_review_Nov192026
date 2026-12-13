#!/usr/bin/env python3
"""Exploratory one-hour variance forecast on retained five-minute closes."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent
SPLIT = pd.Timestamp("2026-12-03T00:00:00Z")


def make_dataset(bars):
    if not bars.open_time.diff().iloc[1:].eq(pd.Timedelta(minutes=5)).all():
        raise ValueError(f"{symbol}: non-contiguous bars")
    # Each five-minute close becomes available at open_time + 5 minutes.
    bars["close_time"] = bars.open_time + pd.Timedelta(minutes=5)
    bars["squared_return"] = np.log(bars.close).diff().pow(2)
    rv = bars.set_index("close_time").squared_return.resample(
        "1h", label="right", closed="right"
    ).sum(min_count=12)
    data = pd.DataFrame({
        "current": rv,
        "day": rv.rolling(24).mean(),
        "previous_day": rv.shift(24).rolling(24).mean(),
        "target": rv.shift(-1),
    }).dropna()
    if (data <= 0).any().any():
        raise ValueError(f"{symbol}: non-positive variance")
    return data, bars.close_time.max()


def run(symbol):
    bars = pd.read_csv(ROOT / f"{symbol}_5m.csv", parse_dates=["open_time"])
    data, last_close = make_dataset(bars)
    train = data[data.index + pd.Timedelta(hours=1) <= SPLIT]
    test = data[(data.index >= SPLIT) &
                (data.index + pd.Timedelta(hours=1) <= last_close)]
    columns = ["current", "day", "previous_day"]
    model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
    xtrain = np.log(train[columns])
    model.fit(xtrain, np.log(train.target))
    # Log-to-level correction uses training residuals only.
    smear = np.exp(np.log(train.target) - model.predict(xtrain)).mean()
    pred = np.exp(model.predict(np.log(test[columns]))) * smear
    actual = test.target.to_numpy()
    baseline = test.current.to_numpy()

    def qlike(forecast):
        ratio = actual / forecast
        return float(np.mean(ratio - np.log(ratio) - 1))

    a, b = qlike(pred), qlike(baseline)
    return {"symbol": symbol, "train_hours": len(train), "test_hours": len(test),
            "first_decision": test.index.min().isoformat(),
            "last_decision": test.index.max().isoformat(),
            "har_qlike": round(a, 6), "last_hour_qlike": round(b, 6),
            "relative_loss_reduction_pct": round(100 * (b - a) / b, 3)}


if __name__ == "__main__":
    print(json.dumps([run("BTCUSDT"), run("ETHUSDT")], indent=2))
