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
