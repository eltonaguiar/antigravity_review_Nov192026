# Class-Vol Deep Dive: EQUITY & FOREX — Asymmetric & Floored Variants

**Date:** 2026-12-13  
**Data:** Daily panels C:/Users/zerou/diag/edge/data/*.csv (crypto=X-USD, fx=Y_X, futures=Z_F, equities/ETFs bare tickers)  
**IS window:** 2004-2019, **OOS window:** 2020-01-01 onward  
**HORIZON:** 10-day forward realized vol  
**Features:** log_vol20, log_vol60, log_vol5, break2s, vol_of_vol, |last_ret|  
**Model:** OLS fitted on IS, predicted vol used for sizing  
**Costs:** EQUITY 10bps round-trip, FOREX 4bps round-trip  
**Tested variants:** (a) continuous targeting (baseline), (b) asymmetric — de-risk only when predicted vol in top tercile, (c) floor — never below 0.5 exposure, (d) asymmetric + floor combined

---

## EQUITY

| Variant | Sharpe | CAGR % | Max DD % | n (symbols) |
|---------|--------|--------|----------|-------------|
| Static hold | 1.092 | — | — | 20 |
| Continuous targeting (baseline) | 0.394 | 5.76 | -33.97 | 20 |
| **Asymmetric (top-tercile threshold)** | **0.754** | **0.23** | **-57.71** | 20 |
| **Floor never below 0.5** | **0.421** | **7.20** | **-41.27** | 20 |
| Asymmetric + Floor | 0.784 | 1.41 | -58.18 | 20 |
| Trailing-vol targeting (no model) | 0.825 | 3.67 | -63.20 | 20 |

### Key observations — EQUITY

- **Continuous vol targeting loses to buy-and-hold** (Sharpe 0.394 vs 1.092). This confirms the classical problem: vol targeting de-risks exactly when volatility rises into recoveries, selling into the upside.

- **Asymmetric rule (de-risk only above top tercile)** produces the highest Sharpe (0.754) but CAGR collapses to **0.23%**. The strategy remains heavily exposed during moderate volatility and only de-risks in extreme scenarios, which is insufficient to prevent large drawdowns. The t-stat vs holding is **-1.07** (not significant at 5%, but the direction is clear: underperformance).

- **Floor never below 0.5** improves CAGR to **7.20%** (best among all variants), but Sharpe (0.421) still well below static hold (1.092). The floor prevents the strategy from sitting out the recovery entirely, but the cost of turnover around the 0.5 boundary eats alpha. t-stat vs holding: **-1.27**.

- **Asymmetric + Floor** combines both ideas but Sharpe (0.784) remains below static, and CAGR (1.41%) is still dismal. The asymmetry adds back some risk-taking in low-vol periods, but the floor clips the upside.

- **Trailing-vol targeting** (no model, just carry-forward vol) achieves the highest Sharpe (0.825) but lowest CAGR (3.67%) and worst Max DD (-63.20%). It de-risks aggressively into vol spikes.

- **None of the four variants recover buy-and-hold.** The floor variant comes closest on CAGR (7.20% vs likely >10% for static hold over 2020-2026 bull market), but loses on a risk-adjusted basis. The t-statistics vs holding are all negative and inconclusive (-1.09 to -1.27), meaning the daily P&L differences are not statistically distinguishable from zero at conventional levels — but the consistent direction is underperformance.

---

## FOREX

| Variant | Sharpe | CAGR % | Max DD % | n (symbols) |
|---------|--------|--------|----------|-------------|
| Static hold | 0.149 | — | — | 8 |
| Continuous targeting | 0.050 | 0.016 | -21.15 | 8 |
| Asymmetric (top-tercile) | 0.050 | 0.021 | -21.15 | 8 |
| Floor never below 0.5 | 0.050 | 0.015 | -21.15 | 8 |
| Asymmetric + Floor | 0.050 | 0.019 | -21.15 | 8 |
| Trailing-vol targeting | 0.046 | 0.000 | -21.50 | 8 |

### Key observations — FOREX

- All variants produce **negligible Sharpe (~0.05)** and **tiny CAGR (0.015–0.021)**. The FX market in this dataset has no persistent vol-predictive edge after transaction costs.

- The asymmetric, floor, and combined variants make no meaningful difference to the continuous-baseline results. The FX feature set (log_vol20, log_vol60, log_vol5, break2s, vol_of_vol, |last_ret|) does not predict forward 10d realized vol well enough (OOS R² model = 0.393) to produce an actionable edge.

- **No variant beats buy-and-hold** in FOREX OOS. The model R² of 0.393 already signaled a weak signal, and the sizing variants cannot recover what the prediction itself cannot deliver.

---

## Conclusion

- **EQUITY:** Volatility targeting continuously cuts exposure into vol rises, which de-risks a bull-market recovery. An asymmetric rule that only de-risks above a high predicted-vol threshold (top tercile) does not recover the edge — CAGR collapses to 0.23%. A floor on exposure (never below 0.5) improves CAGR to 7.20% but still loses on Sharpe vs static hold (1.092). The asymmetric+floor combination does not meaningfully improve either metric. **No variant recovers buy-and-hold.**

- **FOREX:** The predictive signal is too weak (OOS R² = 0.393) for any vol-targeting variant to add value. All configurations produce Sharpe ~0.05, essentially indistinguishable from buy-and-hold (0.149) on a risk-adjusted basis, and well below the cost-of-carry threshold. **No variant beats holding.**

- **Verdict:** Volatility targeting as formulated here **destroys EQUITY returns** relative to buy-and-hold, and the tested asymmetric and floored variants **do not recover it**. In FOREX, nothing beats the static hold. The floor variant (never below 0.5) is the closest to recovering equity CAGR but remains inferior on a Sharpe basis, and the daily difference vs holding is not statistically significant (t ≈ -1.1 to -1.3) but consistently negative.
