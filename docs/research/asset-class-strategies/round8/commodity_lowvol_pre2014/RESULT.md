# R8-01 commodity low-vol, pre-2014 sample - RESULT (2026-12-25)

Verdict: **NO-IMPROVEMENT** (CI kill rule fired). Program N=274, Bonferroni z=3.7421; PASS is unreachable on a 3-fold sample by pre-registration.

Walk-forward (3 expanding folds; W60_M picked in all 3), net of 5bp, 2007-04-18..2014-01-31:
- Net Sharpe 0.143 vs equal-weight benchmark -0.176. Difference +0.318, 95% CI [-0.382, +1.018], z = 0.89.
- Annualised return 1.01% vs -4.20%. Max drawdown -33.8% vs -37.0%. Positive excess in 2 of 3 folds.
- At 2x cost: Sharpe 0.139, return 0.97% vs -4.20%.
- Kill rules: Sharpe diff < +0.10 NOT fired; CI lower bound <= 0 FIRED; 2x return below EW NOT fired (EW is negative).

Per variant (net Sharpe vs EW on the same days, annual return, max drawdown | 2008 drawdown strategy vs EW):
| Variant | Sharpe | vs EW | Ann ret | MaxDD | 2008 DD |
|---|---|---|---|---|---|
| W10_M | 0.155 | +0.231 | 1.1% | -49.1% | -31.5% vs -37.5% |
| W10_Q | 0.280 | +0.357 | 3.5% | -44.0% | -30.2% vs -37.5% |
| W20_M | 0.268 | +0.344 | 3.4% | -44.1% | -29.7% vs -37.5% |
| W20_Q | 0.131 | +0.207 | 0.6% | -49.0% | -34.6% vs -37.5% |
| W60_M | 0.374 | +0.450 | 5.2% | -37.9% | -30.7% vs -37.5% |
| W60_Q | 0.177 | +0.253 | 1.6% | -43.7% | -30.2% vs -37.5% |

Reading: the SIGN agrees with the later samples (2020+ ETF diff +1.06, futures +0.74): every variant beats EW on Sharpe, and it cut the 2008 drawdown by ~7pp. But the effect is small next to noise (z 0.89, CI spans 0) and the returns are tiny because this universe lost money over 2007-2014. It is consistent evidence for the low-vol effect, not proof, and nothing is registered forward.

Caveats: 6-ETF universe (PDBC absent pre-2014), 3 folds, 5bp per side, survivors-only ETF list.
