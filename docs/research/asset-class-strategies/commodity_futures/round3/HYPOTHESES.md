# HYPOTHESES (verbatim from ROUND3_PREREG.md; binding)

R3-12 CM low-vol: month-end, hold EW the bottom tercile by W-day vol of the 8 commodity ETFs (commodity_futures\cache_{GLD,SLV,USO,UNG,DBA,DBB,CPER,PDBC}.csv), rest T-bill; futures secondary.
  Grid W{10,20,60} x rebalance{monthly,quarterly}. Kill: net Sharpe minus monthly-EW < +0.10 OR maxDD > EW+5pp.  (PDBC starts 2014-11: short OOS, state it.)
  Tercile = floor(n_valid_scores/3), min 1 (2 names when 8 valid). Uses adjclose.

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
