# BTC and ETH intraday forecasts: exploratory baseline

Run date: 2026-12-13. **Research only; no order, paper position or forward
forecast was created.** This is a forecast accuracy test, not a trading
backtest. It does not show a profitable strategy or recommend a trade.

## Result

A regularized linear model was worse than simply predicting no price change
at every tested horizon. Numbers show out-of-sample RMSE in basis points of
price (lower is better). The percent is relative RMSE change versus no change;
negative means the model was worse.

| Pair | Horizon | No-change RMSE | Ridge RMSE | Relative improvement | Non-overlapping test observations |
|---|---:|---:|---:|---:|---:|
| BTCUSDT | 5 min | 38.09 | 38.14 | -0.14% | 2,880 |
| BTCUSDT | 15 min | 63.26 | 63.35 | -0.14% | 960 |
| BTCUSDT | 1 hour | 114.90 | 116.96 | -1.79% | 240 |
| BTCUSDT | 3 hours | 187.39 | 201.00 | -7.26% | 80 |
| ETHUSDT | 5 min | 32.28 | 32.34 | -0.20% | 2,880 |
| ETHUSDT | 15 min | 55.36 | 55.59 | -0.40% | 960 |
| ETHUSDT | 1 hour | 112.36 | 113.98 | -1.44% | 240 |
| ETHUSDT | 3 hours | 190.49 | 193.32 | -1.49% | 80 |

These are descriptive point estimates, not significance tests: 80 three-hour
observations and a single 10-day test period are too little to establish
general performance. Direction accuracies and baseline up rates are in
`results.json`; they are not net returns and can be affected by class
imbalance and time dependence. No strategy is promoted.

## Method and limitations

Public Binance spot 5-minute OHLCV bars: 8,928 consecutive, validated bars per
pair, opening 2026-11-12 00:00 UTC through 2026-12-12 23:55 UTC. At each
bar close, predict the future close / current close minus one for 5, 15, 60,
or 180 minutes. The baseline predicts zero return, equivalently the last
close as the future price. Features use only completed bars: returns over
1/3/12/36 bars, rolling 12/36-bar return volatility, and volume relative to
its trailing 36-bar mean. Seven features, standardized using training data
only, feed `Ridge(alpha=100)`. The model is fit once per pair/horizon.

Training decisions precede 2026-12-03 00:00 UTC, with training labels ending
no later than the split. Test decisions start at the split; test labels end no
later than 2026-12-13 00:00 UTC. Test labels are sampled once per horizon to
avoid overlapping outcomes. The split and model were set before this local
run, **not** registered externally or independently sealed; related past
research has explored other models, so do not treat these results as a fresh
confirmatory discovery. The data were collected after the dates tested.

Bar-close signals are theoretical: no inference or order latency, spreads,
fees, slippage, market impact, or fills are modeled. A close-price forecast
is not an executable price. No rolling retraining, volatility regimes,
confidence intervals, funding, or cross-venue verification were tested.
Zero-return RMSE is not itself a trading performance metric. Restrict any
potential future trading study to paper execution until separate cost-aware,
walk-forward and prospective gates pass.

## Reproduce

The two retained CSVs contain just the open timestamp, close and volume used
by the study. Their SHA-256 digests and complete machine-readable results are
in `results.json`. Python with numpy, pandas, requests and scikit-learn is
required; the run used numpy 2.2.6, pandas 3.1.2, requests 2.33.0 and
scikit-learn 1.8.0. In this directory:

```
python -m unittest discover -s . -p 'test_*.py'
python forecast.py --offline
```

The second command recomputes and overwrites `results.json`. Without
`--offline`, the script refetches the same bounded period from Binance and
overwrites both CSVs and results. Compare hashes before using refetched data.

## Next falsifiable steps

1. Before looking at a new period, register a fixed BTC/ETH experiment with
   multiple chronological walk-forward folds and a final untouched holdout;
   preserve the whole experiment ledger, including failed variants.
2. Compare no-change, training-only drift and the fixed ridge model before
   adding one well-motivated new model. Report RMSE/MAE, calibration and
   dependence-aware uncertainty per horizon, not just direction accuracy.
3. If forecast accuracy survives, separately specify a cost-aware next-bar
   execution simulation with realistic spot fees, spread, latency and turnover,
   and compare to no trade and appropriate buy-and-hold. No claim follows from
   forecast accuracy alone.
4. Forward-test only after immutable timestamped predictions and assumptions
   are recorded before outcomes. Paper fills, missed observations and every
   revision must be auditable; no forward result exists for this experiment.
5. Treat other asset classes independently with their own point-in-time data,
   benchmarks and execution costs; the present crypto result says nothing
   about equity, FX, bonds, commodities or sports.

Existing estate context: `docs/ML_ALGORITHMS_INVENTORY.md` documents prior ML
null results; `docs/EVALUATION_HARNESS.md` and `docs/FORWARD_CLAIM_RULES.md`
describe the stricter promotion and forward-evidence requirements.


## Walk-forward follow-up (2026-12-13, kilo branch)

The steps above were executed in `walkforward_horizons.py` (5 purged walk-forward
folds, 2026 full-year data, 5 model families + baselines, 11/20/25 bp cost tiers):
classifiers beat this baseline Ridge on AUC in 32/32 cells with fold-stable skill
(ETH 15m HGB AUC 0.546), but **0/40 ML cells pass** the pre-registered
net-of-cost bar (best gross +0.39 bp/decision at 15m). See
`docs/MEASURABLE_IMPROVEMENT_WALKFORWARD_RESULTS_2026-12-13.md` and
`results_walkforward.json`. No forward registration resulted.
