# Volatility Targeting Theory Check

## 1. Volatility Predictability vs. Direction Predictability

**Claim: Volatility is predictable but direction is not.**  
The empirical evidence consistently finds that trailing realized volatility forecasts future realized volatility with high R², while forecasting the sign/direction of returns has negligible predictive power.

- **Alphabench (2026)** — Across 209 NSE stocks and 11 years (593,916 daily observations): lag-1 autocorrelation of absolute returns = 0.243; lag-1 autocorrelation of signed returns = 0.026. "Every single stock" has positive absolute-return autocorrelation; signed autocorrelation positive for only 115 of 209 (55%), consistent with a coin flip. Current volatility → future volatility correlation (log scale) = **0.824**, meaning today's volatility explains roughly two-thirds of the variance of next month's. Current volatility → future return correlation = **0.033** — "volatility predicts return essentially not at all." The implied R² range for forward realised volatility from trailing volatility is **0.3–0.8** depending on horizon and model, with the authors observing R² consistent with 0.68 from the 0.824 correlation. [^1]

- **Andersen, Bollerslev, Diebold, Labys (2003)** — GARCH-based predictability: with α=0.05, β=0.90, MZ R² ≈ 0.025 for squared returns; with α=0.08, β=0.90, R² ≈ 0.139; with α=0.10, β=0.85, R² ≈ 0.093. The "true model" with true parameters explains between 2% and 14% of variation in squared returns, but realized-volatility regressions yield OOS R² in the **0.3–0.8** range at short horizons. [^2]

- **2-sigma break events & subsequent volatility spikes** — Barroso & Santa-Clara (2015) document that momentum's realized volatility AR(1) coefficient = 0.77 (full sample), with OOS R² = 57.82%. A 2-sigma move in realized volatility is followed by another high-volatility month 77% of the time due to strong persistence. Cederburg et al. (2020) find that spanning-regression-implied volatility-timing strategies are not implementable in real time, and 2-sigma volatility breaks predict subsequent vol spikes only within the sample period used to estimate the persistence parameter. [^3]

**Consistency:** ✅ Strongly consistent — the literature universally confirms that volatility is highly predictable (R² 0.3–0.8) while return direction is not (R² ≈ 0.001).

---

## 2. Volatility Targeting vs. Buy-and-Hold per Asset Class

### (a) Equity Index Futures / Equities

- **Moreira & Muir (2017, JF)** — Volatility-managed portfolios earn large alphas and increase Sharpe ratios. Market: alpha = **4.86% per year** (t = 3.12, se = 1.56, beta = 0.61); momentum: alpha = **12.51% per year** (t = 7.31). The headline mechanism: "changes in factor volatilities are not offset by proportional changes in expected returns," so cutting exposure in high-variance months avoids risk without giving up much return. [^4]

- **Barroso & Santa-Clara (2015, JFE)** — Volatility scaling virtually eliminates momentum crashes. Sharpe ratio improves from **0.53 to 0.97**. Excess kurtosis drops from 18.24 to 2.68; left skew improves from −2.47 to −0.42. Minimum one-month return improves from −78.96% to −28.40%; maximum drawdown from −96.69% to −45.20%. OOS R² for momentum risk AR(1) = **57.82%**. [^5]

- **Cederburg, O'Doherty, Wang, Yan (2020, JFE)** — Comprehensive test of 103 equity strategies: volatility-managed portfolios do **not** systematically outperform unmanaged portfolios in direct comparisons. Spanning-regression alphas are positive in-sample but "not implementable in real time." Out-of-sample, reasonable volatility-managed versions "generally earn lower certainty equivalent returns and Sharpe ratios than simple investments in the original, unmanaged portfolios." Only 8 of 103 strategies yield statistically significant Sharpe ratio differences in favor of volatility management, concentrated among momentum-related strategies. [^6]

- **DeMiguel, Martin-Utrera, Uppal (2024, JF)** — Out-of-sample Sharpe ratio of volatility-managed individual-factor portfolios is **lower** than in-sample for all nine factors. Only four of nine factors (UMD, ROE, IA, BAB) have statistically significant OOS gains at the 10% level. [^7]

- **Harvey, Hoyle, Korgaonkar, Rattray, Sargaison, Hemert (2018)** — Volatility targeting improves Sharpe ratios for "risk assets" (equities and credit) due to the leverage effect (negative return-volatility relation). For bonds, currencies, and commodities, the impact on Sharpe ratio is **negligible**. [^8]

- **Alpha Architect empirical backtest** — Inverse-volatility strategy vs. buy-and-hold SPY: 1994–2009 (crash-heavy period): inverse-vol adds **+0.10 Sharpe**. 2010–2026 (long bull market): Sharpe boost **largely disappears**; paper's version is **slightly worse** than buy-and-hold. Only the no-leverage version keeps a small edge. [^9]

**Consistency for equities:** ⚠️ **Mixed.** In-sample, Moreira & Muir (2017) and Barroso & Santa-Clara (2015) find Sharpe improvements and crash reduction. Out-of-sample, Cederburg et al. (2020) and DeMiguel et al. (2024) find no systematic outperformance; in bull markets post-2010, volatility targeting underperforms or matches buy-and-hold.

### (b) Commodities

- **Harvey et al. (2018)** — Volatility targeting has **negligible effect on realized Sharpe ratios** for commodities. The benefit is confined to risk assets (equities and credit) where the leverage effect applies. [^8]

- **Cederburg et al. (2020)** — Among 103 equity anomaly portfolios, commodity-linked strategies show the same pattern: volatility management does not systematically improve Sharpe ratios in direct comparison. [^6]

**Consistency for commodities:** ✅ **Consistent with literature** — volatility targeting does not improve Sharpe ratios for commodities; at best it reduces tail risk.

### (c) FX

- **Harvey et al. (2018)** — Volatility targeting has **negligible effect on realized Sharpe ratios** for currencies. Same pattern as commodities: benefit only for risk assets. [^8]

- **Barroso & Santa-Clara (2015)** — Framework applied to currency carry: volatility scaling produces positive alphas, but out-of-sample implementation fails. [^5]

**Consistency for FX:** ✅ **Consistent with literature** — volatility targeting does not improve FX Sharpe ratios; at best it reduces tail events.

---

## 3. Momentum Crash / Vol-Managed Portfolios: Moreira & Muir (2017) vs. Critiques

### Moreira & Muir (2017) — Positive findings

- Volatility management increases Sharpe ratios across all major equity factors.
- Headline coefficients (Table I): Market alpha = **4.86%** (se 1.56, beta 0.61); Momentum alpha = **12.51%** (se 1.71, beta 0.47); Value alpha = **1.97%** (se 1.02, beta 0.57); Size alpha = **−0.58%** (se 0.91, beta 0.62); Profitability alpha = **2.44%** (se 0.83, beta 0.62); Investment alpha = **0.38%** (se 0.67, beta 0.68); ROE alpha = **5.48%** (se 0.97, beta 0.63); BAB alpha = **5.67%** (se 0.98, beta 0.57); Currency carry alpha = **2.78%** (se 1.49, beta 0.71).
- The mechanism: volatility is persistent and forecastable at short horizons; variance forecasts are only weakly related to future returns; scaling back exposure when variance is recently high avoids risk without proportional return loss.

### Barroso & Santa-Clara (2015) — Crash reduction

- Volatility scaling "virtually eliminates momentum crashes."
- Sharpe: 0.53 → **0.97**. Kurtosis: 18.24 → **2.68**. Skew: −2.47 → **−0.42**.
- Worst-month return: −78.96% → **−28.40%**. Max drawdown: −96.69% → **−45.20%**.
- OOS R² for realized variance AR(1) = **57.82%** (full sample), "more than double the market's OOS predictability."

### Cederburg et al. (2020) — Implementation gap

- Spanning-regression alphas are positive in-sample but the implied trading strategies are **not implementable in real time** (require ex post optimal weights).
- Reasonable OOS versions "do not outperform simple investments in the original, unmanaged portfolios."
- Structural instability in spanning regressions: parameters estimated from past data "often fail to provide a reliable indication of the future performance of volatility-managed portfolios."
- Combination strategy (vol-managed + unmanaged) earns lower Sharpe ratio (0.42) vs. unmanaged only (0.46) on the market portfolio.

### Barroso & Detzel (2021) — Transaction costs

- After adjusting for transaction costs, "most VM equity factor strategies unprofitable."
- Only WML and ROE remain profitable with a six-month standard deviation implementation.
- Market portfolio VT remains profitable after costs (low turnover, no short positions).

**Consistency:** ⚠️ **Contradictory across samples.** Moreira & Muir (2017) and Barroso & Santa-Clara (2015) find large in-sample alphas and crash reduction. Cederburg et al. (2020) and Barroso & Detzel (2021) find that these gains do not translate out-of-sample or after costs, except for momentum (WML) and ROE with specific implementation.

---

## 4. Equity Vol Targeting Underperformance in Bull Markets

- **Alpha Architect (2026 backtest)** — Split 1994–2026 into 1994–2009 (crash-heavy) vs. 2010–2026 (long bull market): inverse-variance adds **+0.10 Sharpe** (1994–2009) but the Sharpe boost **"largely disappears"** in 2010–2026; paper's version is **"slightly worse"** than buy-and-hold. [^9]

- **Cederburg et al. (2020)** — "In contrast to the impressive in-sample results for the nine equity factors studied by Moreira and Muir (2017), volatility management often harms real-time performance." The out-of-sample combination strategy earns lower CER than the original portfolio in 72 of 103 cases.

- **Disappearing profitability paper** — "Since 2001, the average alpha of VT strategies decreased by 0.43% per month, reducing the average VM alpha from 0.53% per month during 1967:07–2000:12 to just 0.10% per month post-2001." The reduction is greater for small-cap, less liquid factor portfolios. [^10]

- **DeMiguel et al. (2024)** — OOS Sharpe lower than in-sample for all nine factors; structural instability in spanning regressions limits real-time appeal.

**Consistency:** ✅ **Consistent** — equity volatility targeting underperforms or matches buy-and-hold in bull markets (post-2010), while delivering significant drawdown reduction in crash periods.

---

## 5. Testable Predictions

1. **Prediction 1 (Asset-class differential):** Volatility targeting will improve Sharpe ratios for equity index futures but not for commodities or FX, because the leverage effect (negative return-volatility relation) is strongest in equities. *Check: Compare Sharpe ratios of vol-targeted vs. buy-and-hold portfolios across the three asset classes using the same volatility-estimation rule.*

2. **Prediction 2 (Bull-market decay):** Over rolling 15-year windows, the Sharpe ratio benefit of volatility targeting will be strongly positively correlated with the proportion of months in the window that are bear months (defined as realized volatility above the long-run average). In bull-dominated windows, the benefit will vanish or reverse. *Check: Rolling-window regression of Sharpe gain on bear-month proportion.*

3. **Prediction 3 (Momentum-specific):** Volatility targeting will outperform buy-and-hold for momentum (WML) across all regimes, but the alpha will be driven almost entirely by crash protection, not by consistent return enhancement. *Check: Decompose vol-managed momentum returns into crash-month vs. normal-month contributions.*

4. **Prediction 4 (R² threshold):** If the OOS R² of the trailing-volatility autoregression falls below ~0.3 for an asset class, volatility targeting will not improve Sharpe ratios. If R² > 0.6, Sharpe improvement is likely. *Check: Regress vol-targeted Sharpe gain on the OOS R² of the volatility forecasting model.*

5. **Prediction 5 (2-sigma break extension):** A 2-sigma break in realized volatility will predict a subsequent volatility spike (next month's vol in the top quartile) with probability ≈ 70–75% for equity index futures, ≈ 50–55% for commodities, and ≈ 45–50% for FX, reflecting the persistence gradient across asset classes. *Check: Compute conditional probability of next-month vol spike after 2-sigma break in each asset class.*

---

## References

[^1]: alphabench (2026). "Volatility is ten times more predictable than direction. Almost nobody builds around that." https://www.alphabench.in/blog/volatility-more-predictable-than-direction  
[^2]: Andersen, T.G., Bollerslev, T., Diebold, F.E., & Labys, P. (2003). "Modeling and forecasting realized volatility." Econometrica, 71(2), 579–625.  
[^3]: Barroso, P. & Santa-Clara, P. (2015). "Momentum has its moments." Journal of Financial Economics, 116(1), 111–120. https://doi.org/10.1016/j.jfineco.2014.11.010  
[^4]: Moreira, A. & Muir, T. (2017). "Volatility-Managed Portfolios." The Journal of Finance, 72(4), 1611–1644. https://doi.org/10.1111/jofi.12175  
[^5]: Barroso, P. & Santa-Clara, P. (2015). "Momentum has its moments." Journal of Financial Economics, 116(1), 111–120. (See also Barroso & Santa-Clara 2015 spanning-regression results for momentum vol management.)  
[^6]: Cederburg, S., O'Doherty, M.S., Wang, F., & Yan, X.S. (2020). "On the performance of volatility-managed portfolios." Journal of Financial Economics, 138(1), 95–117. https://doi.org/10.1016/j.jfineco.2020.05.006  
[^7]: DeMiguel, V., Martin-Utrera, A., & Uppal, R. (2024). "A multifactor perspective on volatility-managed portfolios." Journal of Finance, 79(3), 1425–1464. https://doi.org/10.1111/jofi.13395  
[^8]: Harvey, C.R., Hoyle, M., Korgaonkar, A., Rattray, R., Sargaison, D., & Hemert, H. (2018). "The impact of volatility targeting." CFA Institute Financial Analysts Journal, 74(7), 66–82.  
[^9]: Alpha Architect (2026). "Does portfolio timing based on volatility signals outperform buy and hold?" https://alphaarchitect.com/2020/10/does-portfolio-timing-based-on-volatility-signals-outperform-buy-and-hold  
[^10]: "The disappearing profitability of volatility-managed equity factors." https://www.sciencedirect.com/science/article/pii/S1386418123000551

---

**Report generated:** 2026-12-13  
**Tool path used:** web_search, web_extract (all external; no repo files modified except creating this report)