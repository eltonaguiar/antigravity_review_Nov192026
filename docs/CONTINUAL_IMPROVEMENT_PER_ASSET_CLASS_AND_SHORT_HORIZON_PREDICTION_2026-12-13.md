# Continual improvement per asset class + short-horizon BTCUSDT/ETHUSDT prediction

Date: 2026-12-13 15:45:12 EST
Author: Hermes (subq-savant) research round
Status: research notes, paper-only, no trade recommendations

## ELI5: what this document is

We want two things: strategies that measurably get *better* over time in each asset
class (crypto, US equities, FX, prediction markets), and a short-horizon model that
predicts BTCUSDT/ETHUSDT moves over 5 minutes, 15 minutes, 1 hour and 3 hours.
This note lists what the research round said actually moves the needle, what is
honest about short-horizon prediction, and the exact tests we will run - each with
a "kill metric" so a good-looking backtest cannot quietly become a belief.

Sources: Google AI Mode and Brave Ask (web AI answers driven through BrowserOS neo).
They are summaries of public material, not primary evidence - every number below
that matters gets re-measured on our own data before we act on it.

## Part 1 - Six changes, ranked, each with a kill metric

1. **Realistic cost model instead of static slippage** (all classes; most for
   crypto/prediction markets, whose books are thin).
   Effect: Sharpe, CAGR and win rate will *drop* - that is the point; the survivors
   are real. Kill metric: out-of-sample net expectancy per trade < 1.5x the
   maker/taker fee spread.
2. **Purged combinatorial cross-validation (CPCV) with embargo** (all classes;
   essential wherever labels overlap - every multi-bar horizon in crypto and FX).
   Effect: smaller train/test Sharpe gap, lower *apparent* Sharpe, more stable
   folds. Kill metric: PBO > 0.40 or Deflated Sharpe p-value > 0.05.
3. **Volatility-normalised triple-barrier labels + meta-labelling** (crypto, FX).
   Effect: better profit factor and Sortino, fewer trades. Kill metric: the
   meta-model's OOS precision fails to beat the base model's unconditional win
   rate by >= 3 percentage points.
4. **Asset-specific liquidity/session regime filters** (FX Asian vs London/NY,
   equities open/close auctions, prediction-market pre-resolution illiquidity).
   Effect: higher Sharpe, lower drawdown, fewer trades. Kill metric: drops >50% of
   trades for <10% OOS Calmar improvement.
5. **Prediction-market resolution-decay constraints** (no holding into the final 5%
   of contract life where spread > 5% of mid). Effect: removes fake late-stage
   mean-reversion profits. Kill metric: strategy profit depends on that window.
6. **Cross-asset residualisation** (equities vs SPY/sector, alts vs BTC).
   Effect: cleaner alpha, lower raw return. Kill metric: rolling 30-day correlation
   to the benchmark > 0.25 out of sample.

Cross-model agreement: both sources independently ranked cost realism first and
proper CV second. That ordering is the consensus, not a measurement.

## Part 2 - What is honestly achievable for BTCUSDT/ETHUSDT direction

Ranges are from the research answers, and they should be treated as ceilings to
beat only with real evidence:

| horizon | realistic OOS AUC | directional hit rate | viability |
|---|---|---|---|
| 5 min | 0.515 - 0.535 | 51.0% - 53.0% | marginal; needs maker fills / zero-fee tier |
| 15 min | 0.515 - 0.530 | 51.0% - 52.5% | only in high-vol regimes |
| 1 hour | 0.510 - 0.525 | 50.5% - 52.0% | trend / liquidation-cascade setups |
| 3 hours | 0.505 - 0.520 | 50.5% - 51.8% | noisy; macro/spot flow dominates |

AUC ~0.52 sounds tiny, and it is: at these horizons most information is already in
the price. The question is never "can we hit 60%?" - it is "is the tiny edge
bigger than fees and adverse selection?"

### Which feature families carry signal where

- **Order-book imbalance / microprice**: real at 5 min and below, nearly gone by 15 min-1 h.
- **Funding rate**: no signal at 5-15 min (it updates every 8 h); weak contrarian
  carry only at extreme tails (>50% or <-20% annualised) at 1-3 h.
- **Open-interest delta**: useful only *interacted* with price direction
  (price up + OI down = squeeze exhaustion); alone it is noise.
- **Realised volatility (Garman-Klass/Parkinson)**: the strongest predictor of
  *magnitude*, not direction - use it for sizing and gating, not entries.
- **Cross-asset lead-lag**: spot-perp basis and spot-volume ratios at 5-15 min;
  ETH/BTC ratio and NQ futures at 1-3 h during US hours.

### Model families that fit

- Gradient-boosted trees (LightGBM/CatBoost) as the tabular baseline.
- Ridge/ElasticNet often *beat* trees at 1-3 h, where signal-to-noise is low and
  trees overfit noise splits.
- Sequence models (TCN/PatchTST) only with raw L2/tick sequences at 5 min - overkill
  on OHLCV at 1 h+.

### The three ways this looks great in backtest and dies forward

1. **Execution illusion**: mid-price fills on taker signals - you only get filled
   on the losing side (adverse selection).
2. **Regime/survivorship bias**: models trained on a bull run or cascade learn
   leverage-momentum rules that bleed in chop.
3. **Target leakage**: z-scoring over the full dataset, or overlapping forward
   labels without purging - trees memorise volatility regimes.

## Part 3 - What we will actually run (and how we judge it)

1. Data: Binance klines (keyless, paginated backwards with endTime), 1m bars for
   BTCUSDT and ETHUSDT, aggregated to 5m/15m/1h/3h. Store once; reuse everywhere.
2. Baselines first: majority class, always-long, and a shuffled-label model. Any
   model that cannot beat these is finished.
3. Walk-forward with purge + embargo equal to the horizon, one label per
   non-overlapping window (sample step = horizon) so AUC counts independent events.
4. Report AUC *and* net expectancy after taker fees, plus the era-matched null.
5. Pre-register the success criterion before looking: at 15 min, AUC >= 0.53 OOS
   AND net expectancy > 0 after fees in >= 2 of 3 folds; otherwise record it as a
   failed variant and move on.

Per asset class, the same gate applies to any strategy change: run it through
`tools/copy_trading_validation_gate.py` (n, PF, DSR, PBO, drawdown, bootstrap ruin)
and compare against the current board stored in
`audit_dashboard/data/validation_gate_by_class.json`. A change that does not move
a class's verdict board is not an improvement - it is a preference.
