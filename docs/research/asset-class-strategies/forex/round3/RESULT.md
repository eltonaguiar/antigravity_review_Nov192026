# Round 3 FX RESULT (R3-03, R3-09, R3-10) - paper research only. Program z threshold 3.6735 (N=209). OOS 2010-02-03..2026-02-27, 5 folds, B=4000 21d-block bootstrap, z = Sharpe diff / bootstrap SD.
Tests: `pytest -p no:seleniumbase test_causality.py` -> 8 passed (causality truncate-recompute for breakout/skew/reversal; 10d timeout; reversal direction + re-rank hold; cost charge = 2bp/side exact; carry accrual 2.52% diff -> 1bp/day; benchmark weights). Run: `python run.py --offline`.

| Hyp | Verdict | Strat net Sh | Bench Sh | Diff | 95% CI | z | 2x-cost | Turnover/yr | Folds+ |
|---|---|---|---|---|---|---|---|---|---|
| R3-03 spot | NO-IMPROVEMENT (degenerate, no trades) | n/a | 0.2095 (EW spot, monthly) | n/a | n/a | n/a | n/a | 0 | 2/5 (flat) |
| R3-03 carry | NO-IMPROVEMENT (same) | n/a | 0.3526 (EW + carry) | n/a | n/a | n/a | n/a | 0 | 2/5 |
| R3-09 skew | NO-IMPROVEMENT | 0.1234 (excess over cash) | -0.1118 (accruing EW) | +0.235 | [-0.438, 0.851] | 0.71 | Sh 0.087 > bench, ret 3.9% > -14.6% | 6.3x | 4/5 |
| R3-10 reversal | NO-IMPROVEMENT | -0.2928 | 0.2095 (EW spot) | -0.502 | [-1.157, 0.083] | -1.57 | Sh -0.666 | 106.7x | 0/5 |

## R3-03 (close-only proxy, as registered): the rule is degenerate
Compression ratio = std20 / mean|r|20 of daily log returns is bounded below by ~0.79 (RMS >= mean-abs; n=20) and its median in this data is 1.27. Observed minimum over all pairs = 0.7908; share of pair-days with ratio < 0.8 = 0.0015% ; < 1.0 = 0.34%. Grid thr 0.6/0.7 can never fire (0 position-days); thr 0.8 holds a position on 0.147% of pair-days. Train selection picked (0.8,10) every fold; OOS net return exactly 0.0 in every fold, Sharpe undefined. Kill rule fired (folds_lt3: positive excess in 2/5, only because EW lost in 2 folds; the strategy was in cash). Per the binding pre-registration I did NOT change thr/ratio definition. The registered idea cannot be tested with this proxy; a corrected threshold (e.g. thr ~1.0-1.2) would be a new trial, not run. Correlation to 21/63d TSM undefined (zero-variance series). Carry-inclusive version identical (no positions, so no carry).
## R3-09 FX cross-sectional skewness (rate accrual, round-2 conventions, 7 ccy vs USD excess returns)
Selected per fold: (126,3),(126,2),(126,2),(126,2),(252,2). Gross Sh 0.160 -> net 0.123; maxDD -6.8% vs EW -34.0%; net return +6.0% vs EW -14.6%; cost drag 0.13%/yr; turnover 6.3x/yr (0.0251/day). 5bp Sh 0.069. Kill: diff 0.235 >= 0.10 OK, but CI lower bound -0.438 <= 0 -> FIRED. Protocol bar fails on CI. z 0.71 << 3.67. Side table (OOS, all variants, side only): (252,2) 0.294 best; (252,3) -0.028; (126,3) 0.012; (504,3) 0.005 - results are not consistent across legs=2 vs 3, so there is no skew-premium signature. The strategy's positive diff is mostly the EW basket's negative carry-inclusive Sharpe (long all 7 vs USD lost money 2010-2026), not strategy alpha.
## R3-10 FX 5d reversal (spot-only, no carry)
Gross Sh 0.082, net -0.293; 5bp -0.851; 2x -0.666. Mean daily turnover 0.4235 (106.7x/yr), cost drag 2.13%/yr of return at 2bp against 4.9% cumulative gross return; net return -24.9%, maxDD -33.8% (EW -10.5%). 0/5 folds positive. Kill: diff < 0.10 and 2x Sharpe < 0 both fired. Best side-table variant (5,3d) gross 0.345 -> net 0.027 (turnover 0.36/day): there is gross signal at 5d, consumed by cost - the expected outcome.

## Caveats
- Benchmark = EW monthly rebalanced to constant weights (round-2 convention, no drift modelling), so the benchmark pays ~0 cost; daily-free EW Sharpe is identical by construction. A drift-aware EW would cost a few bp/yr, immaterial to verdicts.
- R3-09 and R3-03-carry use carry from IR3TIB01 3m interbank rates lagged 2 months (round 2); the EW "with carry" bench is spot-only for R3-03 spot and R10, carry-accruing for R3-09 and R3-03-carry. data_fred\DTB3 not needed: FX series are excess over USD cash (as round 2).
- 10-pair set includes 3 synthetic crosses (non-independent). Sample ends 2026-02-27. No DSR computed (zero-trade / negative strategies; z against Bonferroni 3.67 reported instead).
Files: HYPOTHESES.md, run.py, test_causality.py, results.json, RESULT.md.
