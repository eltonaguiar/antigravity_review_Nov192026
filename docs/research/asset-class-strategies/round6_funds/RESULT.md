# R6-03 RESULT: mutual-fund rank persistence, top quintile (monthly)
VERDICT: NO-IMPROVEMENT - an informative null on a SURVIVORSHIP-BIASED universe (a positive would never be PASS). z = 0.05 vs 3.727.

Data: 81 files data_funds\*.csv (Yahoo adjclose NAV, net of expense ratios; NO loads modelled), month-end NAV. Dropped for <5y history: 0 (min 7.2y, median 37.0y, max 37.0y).
44 of 81 start 1990-01-02 (earliest in file), 0 funds with month gaps, last obs 2026-12-11 (Dec 2026 partial month excluded; sample ends 2026-11-30).
Category/style/family metadata is NOT in the files: style mix and family concentration are not computable (ticker suffix only; all end in X). 45 funds eligible at sample start (1993-02), 81 at the end.
Survivorship: only funds alive in Dec 2026 are present; dead/merged funds are absent, inflating persistence.
Method: rank at month-end m on r(m-L..m-1) (latest month skipped), top quintile EW (ceil(n/5)) held in m+1; 6 variants {ret,sharpe}x{12,36} + ret_6 + sharpe_6;
5 expanding folds from 35%, 1-month embargo, best-train variant per fold; cost 5bp/side on turnover (assumption, applied to strategy and EW), 2x = 10bp; cash = DTB3 if <10 eligible.
Benchmark: EW of all funds, monthly rebalanced. Bootstrap 2000, 6-month blocks. Sample 1993-02-28..2026-11-30 (406 months), OOS 264 months from 2004-12.

| OOS pooled | Sharpe | total ret | maxDD |
| selected net | 0.756 | 535% | -39.0% |
| selected 2x | 0.739 | 508% | -39.2% |
| EW all funds net | 0.752 | 651% | -45.8% |
Sharpe diff net +0.005, CI95 [-0.165, 0.179], SE 0.086, z = 0.05. 2x: -0.011, CI [-0.179, 0.163]. Gross +0.004. Turnover 4.1x/yr.
Folds (excess return vs EW): 1 sharpe_12 +0.081 | 2 sharpe_12 -0.383 | 3 sharpe_36 -0.113 | 4 sharpe_36 +0.056 | 5 sharpe_36 -0.046 -> 2/5 positive (need 3).
Rank IC (full sample, monthly Spearman, naive t, overlapping-window scores so t is generous) and top-minus-bottom quintile spread per month:
| variant | Sharpe diff vs EW | mean IC | t | spread/mo | spread t |
| ret_12 | +0.071 | 0.0640 | 3.05 | 0.28% | 1.55 |
| sharpe_12 | -0.001 | 0.0109 | 0.59 | 0.11% | 0.73 |
| ret_36 | -0.026 | 0.0678 | 3.23 | 0.31% | 1.75 |
| sharpe_36 | +0.075 | -0.0122 | -0.69 | -0.07% | -0.47 |
| ret_6 | -0.033 | 0.0443 | 2.17 | 0.33% | 1.87 |
| sharpe_6 | -0.118 | -0.0054 | -0.30 | 0.04% | 0.26 |
OOS months of the per-fold selected variants: IC 0.0004, t 0.02, spread -0.007%/mo, t -0.05.
Kill: diff<0.10 FIRED; CI lower<=0 FIRED; folds<3 FIRED.
Reading: return-ranks show a small positive IC (t about 3 in-sample) that does not convert into a top-quintile Sharpe gain over EW; with survivors only, even that IC is upward biased.
Caveats: no loads, 5bp switching is an assumption; EW universe changes as funds appear; 6 trials, program N=258; no category neutralisation.
Tests: test_causality.py 6/6 pass (past-only rank, latest-month skip, truncation, next-month earn, cash accrual, cost, IC). Command: python run.py --offline
