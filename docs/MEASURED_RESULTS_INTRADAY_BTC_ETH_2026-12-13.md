# Measured results: intraday BTC/ETH direction and volatility, 2026-12-13

Paper research only. No trade recommendations. All numbers below come from runs
executed on this machine on 2026-12-13; the harness lives in
`edgeml_repo/research/intraday_2026-12-13` and the raw output in
`results/latest.json` plus `_quick.log`.

## 1. Directional prediction: 48 variants, zero survivors

Data: Binance 1m klines, aggregated to 5m/15m/1h; BTCUSDT and ETHUSDT.
Models: ridge LOGIT and histogram gradient boosting (HGB); feature sets `base`
and `flow`; entry thresholds 0.55/0.60/0.65; evaluated at 10 bp round-trip cost.

Coverage note (added after the run): the 48-variant grid below covers BTCUSDT at
**60m and 180m** (3 years of history). A 5m BTCUSDT pass was also run and is
negative (LOGIT base sr -3.62, hit 0.552; LOGIT flow sr -5.21, hit 0.516, n=45795).
ETHUSDT 5m/15m and both assets' 15m grids were stopped before completion - they
are NOT measured and are not claimed here.

| horizon | best hit rate | best net Sharpe | pass gate | why it failed |
|---|---|---|---|---|
| 60m LOGIT base | 0.540 | +0.01 | no | n=63 trades, p >= alpha |
| 60m LOGIT flow | 0.533 | -0.49 | no | subperiods, p |
| 180m HGB base | 0.590 | -1.72 | no | no hit edge, subperiods |
| 180m LOGIT flow | 0.528 | -1.33 | no | no hit edge |
| 5m LOGIT base | 0.552 | -3.62 | no | net Sharpe far below 0 |

Gate (pre-registered before looking): n >= 150 trades, positive hit edge,
binomial p < Bonferroni alpha (1.04e-3), Sharpe > 1.0, 2/3 positive subperiods,
and beat both momentum and buy-and-hold. **0 of 48 variants passed.**
Hit rates 0.50-0.61 against a 50% coin flip look like signal; after 10 bp they
are not tradeable. This matches the published expectation of AUC 0.51-0.53 at
1h-3h almost exactly.

## 2. Volatility forecasting: a real, repeatable improvement

Question: can we forecast the next hour's realised variance better than "assume
it equals the last hour" (random walk)? Test: HAR-style log-RV regression on
[RV now, 24h mean, lagged 24h mean], walk-forward, 1-hour purge, one row per hour.

| symbol | n OOS | QLIKE HAR | QLIKE random walk | improvement | log-R2 HAR | log-R2 RW |
|---|---|---|---|---|---|---|
| BTCUSDT | 3417 | 0.6448 | 0.7915 | **18.5%** | 0.611 | 0.521 |
| ETHUSDT | 3418 | 0.7665 | 0.9375 | **18.2%** | 0.507 | 0.374 |

This is the one measurable win of the round: magnitude is forecastable, direction
is not. Vol forecasts are what position sizing, stop distance and "is this move
unusual?" filters need.

## 3. Does vol forecasting improve a strategy? Not by itself

Tested 24h time-series momentum, raw vs vol-targeted (15% annualised, leverage
capped at 3x, 10 bp cost), on the last 40% of the sample:

| symbol | raw Sharpe | raw maxDD | vol-targeted Sharpe | vol-targeted maxDD |
|---|---|---|---|---|
| BTCUSDT | -0.95 | -35.0% | -6.34 | -39.8% |
| ETHUSDT | -1.19 | -31.8% | -3.36 | -26.0% |

The window is a drawdown for both assets (buy-and-hold maxDD -52%/-53%), and
24h momentum had negative edge in it. Vol targeting rescales exposure, it does
not create edge - on a negative-edge strategy it makes results worse. Recorded as
a failed variant, not spun.

## 4. Self-audit: two leaks caught before they became claims

1. First vol test predicted the *current* bar instead of the next one, which
   produced R2 = 1.00 and QLIKE 0.0. Fixed by shifting the target to t+1.
2. First momentum test used a signal that included the bar being traded, which
   produced Sharpe 8.9-9.6. Fixed by shifting the signal one bar.

Both would have looked like spectacular discoveries. Any future result that looks
too good gets the same alignment check before it is reported.

## 5. What this means per asset class

- **Crypto (measured here)**: direction at 5m-3h has no edge after 10 bp with
  price/flow features alone. The open question is whether order-book imbalance,
  funding tails and open-interest deltas - none of which are in this dataset -
  carry the 5m signal the literature claims. That requires L2/tick data.
- **US equities, FX, prediction markets**: not tested in this round. The same gate
  (n >= 150, p < Bonferroni alpha, Sharpe > 1, beats momentum and buy-and-hold,
  2/3 subperiods) applies unchanged; the per-class boards in
  `audit_dashboard/data/validation_gate_by_class.json` remain the source of truth.

## 6. Next experiments, in priority order

1. Vol-forecast-driven risk: use the HAR forecast for stop distance and sizing on
   strategies that already show positive gross edge; measure whether it improves
   Calmar rather than returns.
2. Order-book features at 5m (imbalance, microprice) - the one family research
   says survives at that horizon. Needs L2 capture, not OHLCV.
3. Funding-extreme + OI-delta interaction at 1h-3h, conditioned on price direction.
4. Re-run the same gate per asset class on equities/FX/prediction markets and
   publish the board, so "improvement" means a verdict moved, not a preference.
