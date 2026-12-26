# R9-01 BTC vol-percentile x SMA100 regime gate - RESULT (2026-12-26)

Verdict: **NO-IMPROVEMENT**. All four kill rules fired. Program N=280, Bonferroni z=3.7475.

Walk-forward (5 expanding folds, train-only selection), net of 20bp per side, BTC daily 2020-09-01..2026-12-13 (OOS from 2021-07-ish after warm-up):
- Picks per fold: V6 inverted gate, then V1 trend in the other four.
- Net Sharpe 0.518 vs BTC buy-and-hold 0.630. Difference -0.112, 95% CI [-1.066, +0.841], z = -0.23.
- Annualised return 11.86% vs 20.52%. Max drawdown -37.3% vs -65.4%. Positive excess in 2 of 5 folds (-1.99, -0.81, -0.03, +0.22, +1.48).
- At 2x cost (40bp): Sharpe 0.408, return 8.17% vs 20.52%.
- Kill rules: diff < 0.10 fired, CI includes 0 fired, 2x return below benchmark fired, folds < 3 fired.

Full-window per variant (net Sharpe vs BTC B&H 0.376 on the same days, annual return, maxDD, time in market, turnover/yr):
| Variant | Sharpe | Diff | Ann ret | MaxDD | In mkt | Turn |
|---|---|---|---|---|---|---|
| V1 trend only | 0.739 | +0.363 | 21.7% | -38.3% | 0.51 | 13.5 |
| V2 trend & vp<40 | 0.380 | +0.004 | 6.5% | -37.8% | 0.28 | 18.3 |
| V3 trend & vp<60 | 0.616 | +0.241 | 14.8% | -33.8% | 0.36 | 16.8 |
| V4 trend & vp<80 | 0.419 | +0.043 | 8.6% | -39.9% | 0.43 | 18.7 |
| V5 vp<60 only | 0.462 | +0.086 | 11.1% | -73.2% | 0.65 | 19.0 |
| V6 trend & vp>60 (inverse) | 0.469 | +0.093 | 7.2% | -18.3% | 0.15 | 9.1 |

Reading: the specific new idea - gating the trend filter on volatility percentile - ADDS NOTHING. Every vol-gated variant is worse than the plain trend filter on the full window (V1 +0.363 vs V2 +0.004, V3 +0.241, V4 +0.043), consistent with KF-2026-040 (vol targeting is mostly holding less). The plain SMA100 trend looks best on the full window but the walk-forward OOS does not confirm it (diff -0.112), and the whole family fails at 2x cost. Drawdown control (-37%/-18% vs -65%) is the only repeated benefit. Nothing is registered forward.

Caveats: one asset (BTC), 2020-2026 = one cycle plus, 20bp per side with Binance spot fees, cash at DTB3/365, 5-fold OOS with bootstrap SE 0.486 (wide because daily crypto Sharpe is noisy).
