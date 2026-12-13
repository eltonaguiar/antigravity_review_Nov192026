# Per-Class Vol Forecast Deep Dive: CRYPTO and ETF

## Executive Summary

Using an IS-fitted (in-sample 2004-2019) OLS model to predict forward 10-day log realized volatility, evaluated out-of-sample (2020-2026):

### CRYPTO
- **OOS R2 (model vs baseline):** 0.3804
- **OOS R2 (baseline/trailing vol):** -19.2778 (negative, meaning trailing vol is a poor forecast)
- **Direction sign-R2:** -0.9976 (direction is essentially a null predictor)
- **Model Sharpe (sizing, 0.15 target vol, 20 bps round-trip cost):** 0.839
- **Buy-and-hold Sharpe (static, same cost):** 0.952
- **Model vs hold:** 0.839 < 0.952 → model does **not** beat buy-and-hold
- **Verdict:** "predictable but loses to buy-and-hold"

### ETF
- **OOS R2 (model vs baseline):** 0.3795
- **OOS R2 (baseline/trailing vol):** -29.3864 (negative, trailing vol very poor forecast)
- **Direction sign-R2:** -0.8585 (direction null)
- **Model Sharpe (sizing, 0.15 target vol, 6 bps round-trip cost):** 0.730
- **Buy-and-hold Sharpe (static, same cost):** 0.720
- **Model vs hold:** 0.730 > 0.720, but t-stat < 1.64 → not statistically significant
- **Verdict:** "predictable, better than both, not significant (t<1.64)"

### Entry-Conditioned Overlay Test
- Hypothesis: skip model entries when predicted vol is in the top quintile (IS-derived threshold)
- **CRYPTO:** Overlay Sharpe = 0.533 (vs static 0.888) → overlay makes things worse; 8080 days (~12.8%) would have been skipped
- **ETF:** Overlay Sharpe = 0.550 (vs static 0.720) → overlay makes things worse; 23037 days (~27.2%) would have been skipped
- **Conclusion:** The entry-conditioned overlay does **not** improve Sharpe vs plain buy-and-hold at either 1x or 2x cost. Skipping high-vol entries degrades performance because the model's sizing already reduces exposure when vol is high, and staying out misses the (limited) upside.

### Question 3: What Would It Take for CRYPTO to Stop Losing to Static Holding?
- CRYPTO model Sharpe (0.839) must exceed static Sharpe (0.952) after round-trip cost
- The current gap is 0.113 Sharpe units — the model would need roughly a **43% improvement** in model Sharpe (to ≥0.952) to tie holding
- This could come from: higher OOS R2 (>0.5), inclusion of additional predictive features beyond the current 6, a shorter/alternative IS window, or lower class cost (currently 20 bps round-trip)
- Even with perfect OOS R2 of 1.0, the sizing formula (exposure = target/vol clipped to [0,1]) may still not generate enough edge over static holding given crypto's high baseline volatility

## Key Finding
The volatility forecast is statistically predictable (OOS R2 ~0.38 for both classes) but **not actionable** for CRYPTO (loses to static holding) and marginally so for ETF (beats hold by 0.01 Sharpe but not significantly). The direction signal is a null (R2 ≈ -0.96), and chasing it adds no value. The trailing-vol baseline is already deeply negative in OOS R2, confirming that simple carry/vol-carry is a poor predictor of future realized vol — the OLS model adds structure but not enough edge to overcome sizing costs.
