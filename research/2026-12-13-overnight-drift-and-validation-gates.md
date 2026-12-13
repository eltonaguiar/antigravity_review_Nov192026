# Overnight drift and validation gates

**agent / model / chat / session**
- agent: `hermes` (desktop-081g9oh)
- model: `subq-savant-latest`
- chat/session: `local-586cc50a6a63d2f778323c2815693f3fbdcc7e19aa6018c7011522d1e18122d6`
- artifact: `research/2026-12-13-overnight-drift-and-validation-gates.md`
- companion code: `research/overnight_drift_audit.py`
- machine output: `research/overnight_drift_results_2026-12-13.json`

## Verdict

The pasted note is directionally right about research hygiene, but its first
mathematical claim is too strong, its PBO calibration figure is a red flag rather
than a property of PBO, and its overnight example is much more cost-sensitive than
it implies. The overnight effect is real gross, statistically strong, and fragile
net of even 2 bps per side.

## 1. Corrections to the pasted note

### 1.1 Sharpe is scale-invariant only for a constant scalar

For a fixed `k` with no financing costs:

`Sharpe(k * R) = k * E[R] / (k * Std[R]) = Sharpe(R)`

That is true. Vol targeting, however, uses a **dynamic** `k_t` estimated from past
volatility. Then:

`Sharpe(k_t * R_t) = E[k_t R_t] / Std(k_t R_t)`

which is not generally equal to `Sharpe(R)`. It can improve if high-volatility
periods are followed by worse risk-adjusted returns, and it can worsen if the
scaling is late, if leverage caps bind, or if the vol estimate is noisy. The
"same number printed four times" critique applies to a constant multiplier, not
to a genuine vol-targeting rule. Our own sweep varied target vol 10/15/20/25% and
produced different results by asset class, which is consistent with dynamic
rather than constant scaling.

### 1.2 Cold-start bias is real

Rolling 200-day windows discard the first 200 bars. If the discarded period
contains a crash, the surviving Sharpe is inflated. Report both the
warm-up-truncated and full-history numbers, and prefer expanding windows where
possible. The Natural Gas example (dropping from positive to negative when the
early drawdown is included) is exactly this failure mode.

### 1.3 PBO on pure noise should be about 50%, not 25-40%

CSCV estimates the probability that the in-sample winner underperforms the
out-of-sample median. On Gaussian noise with correct combinatorial splits, that
probability sits near 0.5. A reading of 25-40% usually means too few splits,
overlapping test blocks, or a ranking bug. In an earlier reproduction in this
thread, a script labelled CPCV produced `PBO 26.67%` on 100 pure-noise strategies;
that is the calibration failure this note warns about, not evidence that PBO is
useless.

DSR does penalise multiple testing through the trial count `N`, but it does not
"penalise to zero": it returns the probability that the observed Sharpe exceeds
the expected maximum under the null. You still need skew, kurtosis and the true
`N`.

## 2. Overnight anomaly: corrected empirical check

Method: `yfinance` with `auto_adjust=True` (yfinance 1.8.0 no longer returns
`Adj Close` by default), SPY and QQQ, 2000-01-01 through 2026-12-11, 6,776 bars.
A day trade is open-to-close; an overnight trade is previous close-to-open. A
round trip pays **two** sides of friction. Annualisation is 252 trading days.
The t-stat is `mean / std * sqrt(n)`.

### 2.1 SPY and QQQ, 2000-2026

| Series | Ann. return | Sharpe | t-stat |
|---|---:|---:|---:|
| SPY day, gross | 1.90% | 0.12 | 0.64 |
| SPY day, net 2 bps/side | -8.18% | -0.53 | -2.74 |
| SPY overnight, gross | 7.54% | 0.67 | 3.49 |
| SPY overnight, net 2 bps/side | -2.54% | -0.23 | -1.17 |
| SPY buy-and-hold | 9.48% | 0.49 | 2.55 |
| QQQ day, gross | -0.26% | -0.01 | -0.06 |
| QQQ overnight, gross | 11.65% | 0.81 | 4.21 |
| QQQ overnight, net 2 bps/side | 1.57% | 0.11 | 0.57 |
| QQQ buy-and-hold | 11.33% | 0.42 | 2.19 |

### 2.2 SPY full history, 1993-2026

| Series | Ann. return | Sharpe | t-stat |
|---|---:|---:|---:|
| SPY overnight, gross | 10.16% | 0.96 | 5.57 |
| SPY overnight, net 2 bps/side | 0.08% | 0.01 | 0.04 |

### 2.3 Cost sensitivity of the overnight leg

| Friction per side | SPY ann. return / Sharpe | QQQ ann. return / Sharpe |
|---:|---:|---:|
| 0.5 bps | 5.02% / 0.45 | 9.13% / 0.64 |
| 1 bp | 2.50% / 0.22 | 6.61% / 0.46 |
| 2 bps | -2.54% / -0.23 | 1.57% / 0.11 |
| 5 bps | -17.66% / -1.58 | -13.55% / -0.95 |

## 3. What this means

1. **The gross overnight effect is real in this sample.** It is large, positive
   and statistically strong for both SPY and QQQ. That matches the published
   overnight/intraday literature.
2. **Execution cost is the whole game.** At 2 bps per side the SPY version is
   negative and the QQQ version is barely positive. At 5 bps both are deeply
   negative. A retail implementation paying spread plus auction slippage is not
   the same strategy as the gross series.
3. **The comparison is not apples-to-apples yet.** The overnight-only strategy
   holds cash during the day (no T-bill interest in this test), while
   buy-and-hold is fully invested and receives dividends. Adding cash yield
   would help the overnight leg; dividend timing and settlement can hurt it.
   The adjusted OHLC series already embeds dividend adjustments, which can
   overstate what an overnight-only trader actually captures around ex-dates.
4. **Do not call it edge from the gross number.** Treat it as a structural
   hypothesis that must clear cost, borrow, capacity and forward-test gates.

## 4. Reproduce

```bash
python research/overnight_drift_audit.py \
  --tickers SPY QQQ --start 2000-01-01 \
  --out research/overnight_drift_results_2026-12-13.json
```

Full-history SPY:

```bash
python research/overnight_drift_audit.py \
  --tickers SPY --start 1993-02-01 \
  --out research/overnight_drift_results_SPY_1993.json
```

## 5. COMS

Published on the COMS bus as a retained note under
`notes/2026-12-13/hermes-subq-savant-overnight-drift-gates`, with a pointer on
`mentions/all`. Read it back by content, not by exit code.


## 6. Backtest realism: patterns that hold in real-world portfolios

### Literature-grounded facts

- **McLean & Pontiff (2016)** - after academic papers publish a return anomaly,
  its performance falls roughly 26% after publication and roughly 58%
  out-of-sample. This is the best-known empirical estimate of the
  backtest-to-public decay gap.
- **Harvey, Liu & Zhu (2016)** - with hundreds of factors tested, a t-statistic
  of about 2 is not enough; about 3.0 is the practical bar for believing a result
  is not luck.
- **Bailey & Lopez de Prado** - the deflated Sharpe ratio and PBO (probability of
  backtest overfitting) adjust for how many configurations were tried. If you ran
  1,000 variants, "luck" looks a lot like "edge."

### Patterns to leverage

- **Out-of-sample walk-forward** - split by time, not randomly; re-optimise each
  year on past data only.
- **Costs, always** - commissions, slippage, spreads, borrowing. Most retail
  backtests die here.
- **Deflation + PBO** - penalise the number of trials.
- **Parameter surfaces, not spikes** - a winner that works across a range of
  settings is real; one that works only at exactly 200 days is a mirage.
- **Economic story** - does it make sense why it works (risk premium, behaviour,
  structure)? No story means high suspicion.
- **Slow scaling** - paper, then tiny capital, then scale. If the edge is real it
  survives; if it is luck it shows up fast.
- **Kill-switch** - pre-commit: "if it loses X% or underperforms for Y months
  live, I stop."

There is no single published "correlation coefficient" between backtest and live
results; the literature documents systematic decay rather than one number. Treat
every backtest as an upper bound on what you will actually capture. The best
pipeline is: hypothesis -> backtest -> deflate/costs -> paper-trade forward ->
scale only after the forward test confirms.


## 7. Experiment Prompt Pack (things to try)

### 7.1 Vol-scaling sweep (confirmed winner)

- **Action:** vary target vol 10/15/20/25% across all 24 futures + equities + crypto.
- **Pass:** at least 75% of cells improve in at least 2 classes, and no class drops
  below baseline -0.10.
- **Fail:** improvement only at one vol level (a spike = overfit, not edge).

### 7.2 Mutate: apply vol-scaling to mean-reversion

- **Action:** the winner was scaling on trend. Apply the same scaling to MR everywhere.
- **Pass:** the FOREX gain repeats without killing COMMODITY again.
- **Fail:** it reproduces the "relocation" pattern (helps one class, breaks another).

### 7.3 200d gate sensitivity

- **Action:** test 150/180/200/250 days for the ETF gate.
- **Pass:** the gain is a plateau (flat across settings).
- **Fail:** only exactly 200 works - that is a red flag for curve-fitting.

### 7.4 Cost realism pass (mandatory before calling anything a winner)

- **Action:** re-run every "winner" with 0.05%/side futures costs, 0.10% equity,
  and slippage of half a spread.
- **Pass:** median OOS stays at least 0.7x the zero-cost version.
- **Fail:** it collapses.

### 7.5 Beat the benchmark - the main quest

- **Action:** build the buy-and-hold 24-contract benchmark correctly
  (equal-weight, scheduled rolling, roll costs, margin interest). Then run:
  trend+vol-scale, carry, 14-day momentum, dual momentum.
- **Pass:** any variant beats 1.14 by at least 0.15 OOS and is positive in at
  least 70% of overlapping periods.
- **Fail:** nothing clears the bus - accept that and report it.

### 7.6 De-flation test (anti-luck filter)

- **Action:** compute deflated Sharpe (adjusts for how many total configurations
  you have tried) and PBO (probability of backtest overfitting, via combinatorial
  purged cross-validation) for vol-scaling.
- **Pass:** deflated Sharpe at least 1.0 and PBO below 0.5.
- **Fail:** they do not survive - the result is likely data-mining noise.

### 7.7 Fund minimum-bound test

- **Action:** replicate the fund selection at $500/$1k/$3k.
- **Hypothesis:** selection never adds more than 0.05 OOS at any budget up to $3k.
- **Pass:** hypothesis confirmed.
- **Fail:** there is a budget where ranking starts to matter.

### 7.8 Sports - opening vs closing line

- **Action:** test if betting at the opening line (before it moves) beats the close.
- **Pass:** any bucket above 0 with more than 1,000 bets and robustness across
  leagues and years.
- **Fail:** nothing positive - confirms no edge.

### 7.9 Sports - favourite-longshot bias

- **Action:** bucket soccer by odds; plot ROI vs odds.
- **Pass:** monotone decline (longshots steadily worse). This validates the data
  pipeline more than it finds edge.

### 7.10 Regime + correlation audit of any winner

- **Action:** split winner returns by year and by VIX tercile; compute pairwise
  correlation of winning cells.
- **Pass:** profitable in at least 2 regimes, no single year above 40% of profit,
  average correlation below 0.4 (otherwise all "winners" are one bet).

## 8. Mutate-and-Backtest Loop (if nothing wins)

**Round 0:** run the baselines above. If a winner passes steps 4-6, scale SLOWLY
(paper -> tiny capital -> grow), and pre-register the next hypothesis before
looking at new data.

If no winner, for up to 3 rounds:

1. Take the single best cell.
2. Mutate: perturb parameters +/-20%; try the inverse gate; swap signal family
   (trend <-> MR); combine the top-2 variants.
3. Re-run with full OOS + costs + deflation.
4. Accept only if it beats the benchmark (1.14) and survives the cost and
   deflation filters.

After 3 rounds with no winner, conclude "no edge found" and stop. Trying more than
about 3 rounds without a filter is how people fool themselves.

### Consensus protocol

Run the same experiment prompt in 3 different models. Require at least 2 to agree
on the configuration and at least 2 to agree on the interpretation. Treat any
singleton claim as low confidence.


## 9. Quant source directory and paper-to-production workflow

This section archives the source-directory notes, with repo paths corrected where
the pasted version was wrong. These are candidate sources, not proof of edge.

### 9.1 Engines and libraries

- `nautechsystems/nautilus_trader` - Rust core with Python bindings; event-driven
  backtester and execution engine. Handles L2 order-book data, tick-level
  execution, fee schedules, latency simulation and multi-currency margin rules.
  Best for HFT, market-making, intraday stat-arb and execution-algo testing.
- `stefan-jansen/zipline-reloaded` - Python; the maintained fork of Quantopian's
  engine. The pasted note said `quantopian/zipline-reloaded`; that path is wrong.
  Enforces point-in-time data handling. Best for cross-sectional equity factor
  models and multi-asset trend.
- `polakowo/vectorbt` - Python/Numba; very fast vectorised screening. The pasted
  note said `polakopl/vectorbt`; that path is wrong. Use it for rapid hypothesis
  screening, then move survivors to an event-driven engine.
- `microsoft/qlib` - AI-oriented quant platform: data processing, model training
  (LightGBM, neural nets, transformers), factor discovery and portfolio
  optimisation.
- `robertmartin8/PyPortfolioOpt` - efficient frontier, mean-variance,
  Black-Litterman and hierarchical risk parity. Useful for combining weak,
  low-correlation signals.
- `cuemacro/finmarketpy` - macro/FX market-event analysis, seasonality,
  microstructure and trend-following modules.

### 9.2 Where to search for papers

- **SSRN** - Financial Economics Network (FEN); filter by top downloads in
  quantitative finance, asset management and market microstructure.
- **arXiv `q-fin`** - especially `q-fin.ST` (statistical finance), `q-fin.PM`
  (portfolio management) and `q-fin.TR` (trading and microstructure).
- **Journals** - *Journal of Finance*, *Journal of Financial Economics*,
  *Journal of Portfolio Management*, *Journal of Systematic Trading*.

### 9.3 Four seminal papers with actionable mechanisms

1. **"Value and Momentum Everywhere"** (Asness, Moskowitz, Pedersen, *Journal of
   Finance*). Value and momentum are negatively correlated but both positive
   across equities, currencies, commodities and government bonds. Combining them
   can cancel drawdowns while keeping positive expected return.
2. **"Demystifying Time-Series Momentum"** (Baltas & Kosowski, *Journal of
   Financial Markets*). Documents volatility-scaled TSMOM: size by inverse
   realised vol (`1 / sigma_t`) to stabilise a non-stationary trend signal across
   futures baskets.
3. **"Betting Against Beta"** (Frazzini & Pedersen, *Journal of Financial
   Economics*). Leverage-constrained investors bid up high-beta assets, so
   low-beta assets can be underpriced. Long low-beta (levered to beta 1), short
   high-beta (unlevered).
4. **"Advances in Financial Machine Learning"** (Marcos Lopez de Prado, book).
   Explains why standard cross-validation fails in finance; introduces triple
   barrier labelling, purged group time-series splits and sample deflation.

### 9.4 Five-step workflow from repo/paper to production check

1. **Data audit** - drop the first N bars after a rolling window instead of
   zero-filling or forward-filling; use point-in-time corporate actions.
2. **Friction injection (2x test)** - apply fees, borrow costs and half-spread
   slippage to every trade. Heuristic: if doubling friction cuts Sharpe by more
   than 50%, discard.
3. **Deflated Sharpe Ratio (DSR)** - record every parameter iteration `N`; reject
   if DSR is below 0.95.
4. **Parameter surface audit** - a broad plateau is credible; a single spike at
   one lookback is curve-fitting.
5. **Minimum-capital forward test** - micro-size for at least 60 live trades.
   `Realization Ratio = live realised Sharpe / simulated OOS Sharpe`. A ratio
   above 0.70 is a useful heuristic, not proof; 60 trades is a floor, not
   statistical significance. Below 0.50 suggests execution drag or unmodelled
   impact is eroding the alpha.

### 9.5 Summary checklist

1. Engine: event-driven for tick/minute, vectorised for screening.
2. Signal discovery: structural inefficiencies first (overnight drift, ETF
   rebalancing, commodity roll yield, betting against beta).
3. Risk: HRP or similar across low-correlation strategy returns, not one
   directional bet.
4. Rigour: DSR on every candidate, plus PBO and a forward test before scaling.


## 10. Simulation probe: do the "proven" families hold on our data?

Using `research/theory_probe.py` on `multi_ohlcv.json` (1,000 daily bars per
symbol, 2022-12 to 2026-12), net of one-way costs (equities 26, forex 10,
commodities 10, futures 5, bonds 5, funds 20, crypto 40 bps). This is a screening
probe: no purged CV, no PBO, no DSR.

| Class | 12-1 TSMOM + vol target | Long-only vol overlay | Buy & hold |
|---|---:|---:|---:|
| Equities | 0.40 | 1.16 | **1.54** |
| Forex | -0.69 | -0.05 | **0.57** |
| Commodities | 0.11 | **0.88** | 0.67 |
| Futures | 0.44 | 0.55 | **0.90** |
| Bonds | -0.30 | -0.50 | **-0.24** |
| Mutual funds | -0.58 | 0.15 | **0.72** |
| Crypto | -0.73 | -0.22 | **0.08** |
| Crypto 2-week XS momentum | -0.21 | - | - |
| Equal-weight combination (TSMOM + vol + crypto XS) | **-0.18** | - | - |

Read: the vol overlay is the only component that beats buy-and-hold anywhere
(commodities 0.88 vs 0.67). It loses in six of seven classes. 12-1 TSMOM is
positive only in equities and futures and is worse than holding in every class
except none. Crypto cross-sectional momentum is negative after 40 bps. The
equal-weight combination is negative. On this sample, the "proven" families do
not survive on their own or in combination.

### Independent web-AI reviews (BrowserOS Neo, new tabs, 2026-12-13)

**ChatGPT** (paraphrase): 12-1 TSMOM is weak/reject for now; the long-only vol
overlay survives provisionally (equities 1.16, commodities 0.88) but buy-and-hold
beats it in equities, futures and funds; crypto cross-sectional momentum is a
reject; the equal-weight combination is a reject; buy-and-hold is the baseline
winner. Critical weaknesses it raised: 1,000 daily bars is a small, regime-poor
sample; universe/survivorship bias; vol-targeting details (lookback, lag,
leverage, rebalance frequency, estimator, realised exposure); Sharpe alone is
insufficient (add CAGR, drawdown, turnover, exposure, skew, tails, confidence
intervals); equal-weighting sleeves with different volatilities and overlapping
exposures is misleading; verify TSMOM skip-month and roll methodology. Its
smallest next tests: TSMOM on equities and futures separately with 6/9/12-month
lookback sensitivity; vol overlay against matched buy-and-hold exposure with
20/60/120-day lookbacks; crypto XS excluding BTC/ETH with as-of universe and
executable costs; covariance-aware or rolling OOS weights for the combination.

**Gemini** (paraphrase): nothing survives alone or combined. Only the commodities
vol overlay beats its benchmark (0.88 vs 0.67), and a +0.21 spread is noise. The
equal-weight combination (-0.18) fails outright. It put the Sharpe standard error
near 0.50 for ~4 years of daily bars, so no result is distinguishable from zero,
and 12-1 TSMOM has only ~4 independent annual signals. It also flagged that a 10%
vol target with a 3x cap pins low-vol classes (FX, bonds) against the cap and
amplifies turnover; a 12-month lookback is too slow for crypto/FX; the vol overlay
trails buy-and-hold in 6 of 7 classes because lagging vol estimates trim exposure
during bull runs and add rebalance/financing drag; crypto XS without a size or
liquidity filter harvests micro-cap spreads, borrow costs and short squeezes; and
equal-weighting ignores sleeve volatility and blends negative-expectancy legs.
Its falsifying tests: extend TSMOM to 15+ years and split gross vs net; compare
the vol overlay against buy-and-hold at matched realised volatility net of
financing; restrict crypto XS to top-20 liquid coins with 4-week rebalancing; and
inverse-vol weight only sleeves with positive gross Sharpe.

Both are AI opinions, not evidence. They agree with the measured table on the
main point: no family is validated here, and the commodities vol overlay is the
only lead worth a disciplined follow-up.
