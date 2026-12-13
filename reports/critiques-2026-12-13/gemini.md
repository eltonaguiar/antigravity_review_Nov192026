<!-- source: Google Gemini (gemini.google.com), same prompt, captured via BrowserOS neo. -->

# External critique: gemini

## 1. What You Are Structurally Missing

Your conclusion—"direction is null, vol is clustering, de-risking is the only lever"—is only true for **unlevered, single-asset, long-only OHLC timing** in a 7-year bull market. You are structurally missing four things:

- **Leverage > 1.0 in low-vol regimes:** Capping exposure at `1.0` (`min(1.0, 0.15 / pred_vol)`) breaks volatility-managed portfolios (Moreira & Muir, 2017). Vol-targeting only beats buy-and-hold on CAGR when you lever up (1.5x–2.0x) in quiet markets to offset the exposure you cut in volatile markets. With a `1.0` cap, your average exposure is permanently below 1.0.
- **Cross-sectional (relative) alpha:** You only tested time-series direction on individual assets. On daily OHLC, time-series direction is nearly dead at short horizons, whereas cross-sectional signals (e.g., 5-day equity reversal, cross-asset momentum/dispersion) extract relative return without fighting the equity risk premium. Note: 20 equities is too small for clean cross-sectional equity stat-arb; you need 300–500+ liquid names.
- **Portfolio-level diversification:** Testing each asset class in isolation against its own buy-and-hold throws away the only reliable free lunch in daily-bar quant—combining uncorrelated risk premia across all 7 classes at the portfolio level.
- **Non-OHLC carry/term-structure data:** For FUTURES, FOREX, BOND, and CRYPTO, spot/front-month OHLC misses the primary return drivers: futures roll yield (curve slope), FX interest-rate differentials, and crypto perp funding rates.

## 2. Methodological Errors That Produce This Exact Pattern

If your implementation has subtle bugs, these six produce `t_vs_hold < 0` everywhere and an empty dominance grid:

1. **The `cap = 1.0` drift penalty:** If a strategy averages 65% exposure during a bull market (2020–2026), `E[r_strat - r_hold] ≈ -0.35 * E[r_hold]`. Your `t_vs_hold` is mostly measuring whether `-0.35 * bull_market < 0`.
1. **Unmatched volatility in `t_vs_hold`:** Running a paired t-test on raw `r_strat - r_hold` tests *mean return*, not *risk-adjusted edge*. A strategy with Sharpe 1.2 at 5% vol (6% return) will have a strongly negative `t_vs_hold` against a benchmark with Sharpe 0.8 at 20% vol (16% return).
1. **Zero cash yield (`r_f = 0`):** From 2022–2026, US T-bills yielded 4%–5.5%. If uninvested cash sits at 0% in your backtest, any de-risked strategy artificially bleeds 1.5%–3.0% CAGR per year—enough to wipe out dominance on its own.
1. **Daily rebalancing churn:** Charging full round-trip costs on *every* daily wiggle of `0.15 / pred_vol` turns vol-targeting into a fee-bleeding machine. Without a no-trade deadband (e.g., only rebalance when target weight drifts >10%) or weekly rebalancing, costs eat the vol-timing alpha.
1. **Sign-prediction `R2` of `-0.86` to `-1.00` is a metric/calibration bug:** A null model predicting the mean gets `R2 = 0.0`. Getting `-1.0` means `Var(y_hat) ≈ Var(y)` with zero correlation—which happens when you compute `R2` on hard `±1` binary predictions instead of continuous probabilities, or when your model is completely unregularized.
1. **Survivorship bias in the benchmark:** If your ~20 US equities and 5 crypto assets were selected in 2025/2026 (e.g., today's megacaps and surviving L1s), your buy-and-hold benchmark has severe look-ahead survivorship bias. No realistic timing model can beat a hindsight-picked basket of 2020–2026 winners on CAGR.

## 3. Critique of the Gate Design

- **Bonferroni at `3.57` over 140 trials is wrong in both directions:**

  - *Too strict on correlation:* Your 140 variants (20/50/60d breakouts, 12-point vol grids) are highly correlated, not 140 independent tests. Use the **effective number of trials (Neff)** from the eigenvalue decomposition of the strategy return correlation matrix, or **Hansen's SPA / White's Reality Check** (block bootstrap).
  - *Zero statistical power:* Over T=6.9 years, hitting t=3.57 requires an **Information Ratio (IR) of 3.57/6.9=1.36** against buy-and-hold net of costs. Almost no daily-bar strategy in existence has an OOS IR of 1.36. Your gate will reject virtually every real edge along with the noise.
- **"Dominance" (CAGR up, Max DD down) is the wrong criterion:**

  - At `leverage <= 1.0`, markets almost never give higher CAGR *and* lower Max DD in a bull market unless you have massive directional alpha.
  - Max Drawdown is a single-order statistic (one worst path in 6.9 years) with huge variance.
  - **Fix:** Gate on **vol-matched excess return** (or **Ledoit-Wolf HAC Sharpe-difference z-test**) with `r_f` credited on cash, plus **tail-risk reduction** (95% CVaR or worst-5-drawdowns average) at equal realized volatility.

## 4. Three 2-Week Experiments + Predicted Outcomes

1. **Uncapped Vol-Targeting + Cash Yield + Rebalance Deadband**

  - *Setup:* Use your existing trailing-vol OLS baseline, raise the leverage cap to `1.5x` (EQUITY/ETF) and `2.0x` (FUTURES/BOND), credit daily T-bill `r_f` on idle cash, charge `r_f + financing spread` on leverage > 1.0, and add a 10% weight-change deadband.
  - *Prediction:* **Plausible dominance win on FUTURES and ETF/EQUITY** (+1% to +2% CAGR, 20%–30% smaller Max DD, +0.15 to +0.25 Sharpe). **Fails on CRYPTO** (vol-of-vol and financing costs break leveraged vol-targeting) and **FOREX** (no drift).
1. **Cross-Class Portfolio (Risk Parity + Slow TSMOM) vs. Multi-Asset Benchmark**

  - *Setup:* Stop fighting solo buy-and-hold per class. Combine all 7 classes using inverse-vol weighting, overlay slow time-series momentum (60d/120d/250d blended trend: long/short on FUTURES/FX/COMMODITY/BOND, long/flat on EQUITY/CRYPTO), target 12% portfolio vol, rebalance weekly.
  - *Prediction:* **Highest probability of clean dominance** over a 60/40 or equal-weight multi-asset benchmark (OOS Sharpe 1.1–1.4, Max DD < 15%). Still loses to solo crypto/tech buy-and-hold on raw CAGR.
1. **Non-OHLC Carry (Futures Roll Yield / Crypto Perp Funding)**

  - *Setup:* Pull front-vs-second-month futures curves (9 futures + 3 commodities) and perp funding rates (5 crypto). Run a weekly cross-sectional long-top-2 / short-bottom-2 carry sleeve, inverse-vol weighted.
  - *Prediction:* **Modest positive Sharpe (0.6–1.0) with near-zero beta to buy-and-hold.** Won't beat BTC CAGR solo, but will produce genuine orthogonal alpha (`t > 2.0` on market-neutral returns).

## 5. Weakest Claim and Single Falsifying Measurement

- **Weakest claim:** Claim #3—that *"beats holding on Sharpe was a trap"* proven by negative `t_vs_hold`. Because your strategies are capped at `1.0` exposure (lower realized vol than buy-and-hold) and likely earn `0%` on cash, a raw `t_vs_hold` is mathematically biased negative in a bull market even when risk-adjusted alpha is real.
- **Single measurement to falsify it:** Compute `t_vs_hold` on **volatility-matched excess returns** (with T-bill `r_f` credited on idle cash):

rstrat, matched=rf+(rstrat−rf)⋅σholdσstrat

(Equivalently, run a **Ledoit-Wolf HAC Sharpe-ratio difference test**). If vol-matched `t_vs_hold` flips positive and statistically significant, Claim #3 is falsified—your de-risking wasn't a trap, your `1.0` leverage cap was hiding the edge.
