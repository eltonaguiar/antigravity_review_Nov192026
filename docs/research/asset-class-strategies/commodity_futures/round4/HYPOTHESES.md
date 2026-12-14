# HYPOTHESES R4-04 (binding; from ROUND4_PREREG.md, written BEFORE running)

R4-04 CONFIRMATORY commodity low-vol (replaces the unrun R3-12 futures secondary): the SAME rule as ROUND3 R3-12 (month-end, hold EW bottom-tercile by W-day vol, rest T-bill; W{10,20,60} x {monthly,quarterly} = 6) on the 11 continuous futures series commodity_futures\cache_*_F.csv (roll-spliced, UNADJUSTED - state the effect; negative-price oil days set to 0 return as in round 1), AND report the R3-12 ETF result split into two non-overlapping time halves (first half / second half of the OOS window) with the same kill rule.
Kill: net Sharpe minus monthly-EW(11 futures, 5bp) < +0.10 OR < 3/5 folds positive OR 2x-cost net return < EW.
Program N=226, Bonferroni z=3.6934. PASS = protocol bar AND z>=3.6934; protocol bar only = CANDIDATE-EXPLORATORY.

## Implementation details (fixed before running)
- lowvol_lib.py = copy of round3 (sim, folds, bootstrap, DSR) with one addition: run_class also returns the OOS selected/EW daily series (for the halves). Round-3 files untouched.
- Futures: series = `close` (adjclose == close, unadjusted). Returns = pct_change; return set to 0 where price<=0 or previous price<=0 (round-1 rule: bad=(px<=0)|(px.shift(1)<=0)). Cleaned returns are rebuilt into a price index (cumprod) fed to the identical lib.
- Universe note: the 11 series are CL GC SI NG HG ZC ZW ZS (8 commodities) + ES NQ (equity index) + ZN (10y note). Used as the prereg specifies (all 11).
- Roll-splicing effect (stated, not corrected): unadjusted front-month splice leaves roll gaps as fake returns (contango/backwardation jump) and excludes true roll/carry yield; vol feature is inflated on roll days, so low-vol selection is biased to series with small roll gaps. Futures returns are price-only, no collateral return except the T-bill on the cash leg, and the EW/strategy risky legs are fully funded (no margin modelling).
- Same rule: tercile = floor(n_valid/3) min 1 (3 names with 11 valid), weight 1/n_valid each, rest T-bill (DTB3 lagged, /252), cost 5bp per side on risky turnover, decide at close i, trade i+1, earn i+2.
- Walk-forward: warm=60, min_assets=6, embargo=63, 35% initial train, 5 expanding folds, train-only selection of one of 6 variants per fold. Benchmark = EW of 11 futures monthly rebalanced 5bp (the same lib benchmark), cash T-bill.
- ETF halves: re-run the R3-12 8-ETF spec unchanged (same code/params as round3 run.py: warm 60, min_assets 4, embargo 63). The pooled OOS series is split at its midpoint (first half of OOS days / second half). Each half: Sharpe diff vs monthly-EW, block bootstrap CI (B=2000, block 21, seed 7), z, 2x-cost return vs EW, and positive-excess folds counted over the 5 fold intervals clipped to the half (fold spanning the midpoint contributes one piece to each half, so a half has 3 pieces; the "3/5 folds" kill is read as >=2 of 3 pieces for halves is NOT used -- instead the strict count of positive pieces is reported and the kill uses >= 3/5 on the full window only). Halves are judged on diff<0.10, 2x ret<EW, and sign.
  Fold selection is the full-window train-only selection (no re-selection per half).
- Sign agreement: reported for diff sign across ETF half1, ETF half2, futures.
- Tests: test_causality.py (truncate-and-recompute vol feature on futures, negative-price zeroing, cash accrual, cost charge, half-split disjointness).
