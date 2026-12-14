# HYPOTHESES (verbatim from ROUND3_PREREG.md; binding)

R3-01 EQ low-vol/low-beta: month-end, hold EW the lowest-risk quantile q of the 38 stocks (equity_etf\cache\*.csv, 38 names): by trailing vol60, vol120 or 250d beta vs the EW of the 38; fully invested. Grid {vol60,vol120,beta250} x q{20%,33%}.
  Kill: OOS net Sharpe minus monthly-EW Sharpe < +0.10, OR maxDD > EW+5pp, OR 2x-cost net return < EW.
  q-count = floor(q*n_valid), min 1. vol = std of daily simple returns.

## Implementation details (fixed BEFORE running)
- Family: R3-01 (equity), R3-02 (crypto), R3-12 (commodity) = ONE FAMILY, N=18 variants inside program N=209 (z_prog=3.6735). Family-level N=18 two-sided Bonferroni z=2.9944.
- Sim (lowvol_lib.py, identical copy in all three dirs): decision at close i on rebalance day, trade at close i+1, earn from i+2; cost = sum|dw| over risky legs x per-side cost; cash leg free.
- Cash = DTB3 (data_fred), '.'->NaN, ffill past only, lagged one business day. Daily cash ret = rate/100/252 (equity, commodity). CRYPTO trades 365 d/yr so uses rate/100/365 and Sharpe sqrt(365) (stated deviation from /252, which would overstate cash by 45%).
- Walk-forward: sample starts when >= min_assets assets have >= warm obs; first 35% of sample = initial train; remaining 65% in 5 equal expanding test folds; embargo = holding period (21d eq/crypto-30d, 63d commodity quarterly variants). One variant per fold by TRAIN net Sharpe. All variants reported OOS as side table.
- Deciding benchmark = EW of the same universe (assets with valid price), rebalanced monthly with the class's own cost. Daily-free zero-cost EW reported as a side number.
- Selection: scores NaN-excluded; lowest-score ties broken by rank 'first'. R3-01 is fully invested EW of floor(q*n_valid) names (min 1). R3-02/R3-12 hold selected names at weight 1/n_valid each (EW of the universe weight), remainder in T-bill (reading of "rest T-bill").
- Bootstrap: circular block 21, B=2000, seed 7. z = Sharpe diff / bootstrap SE. DSR with nt = 6 variants.
- Label: PASS = protocol bar (CI lower>0, return>=EW, maxDD>=EW-5pp, 2x-cost survive, >=3/5 folds; decisions<100 is stated, not a fail) AND z>=3.6735; protocol bar only = CANDIDATE-EXPLORATORY; else NO-IMPROVEMENT. Kill rules reported separately. 2x-cost return is compared to the 1x-cost EW return (stricter).
- Crypto EW buy-and-hold maxDD is recomputed from the data in run.py (printed, in results.json) before any drawdown conclusion; prereg 55% absolute cap kept as written.
- Futures (cache_*_F.csv) secondary for R3-12: NOT run (stated).
