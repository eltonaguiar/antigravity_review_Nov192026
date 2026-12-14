# Round 3 crypto hypotheses R3-04, R3-05, R3-06 (written BEFORE any run)

Binding: ../../ROUND3_PREREG.md + ../../PROTOCOL.md. Verbatim rows:

R3-04 CR low-funding/basis tilt: every Monday 00:00 UTC hold EW the k pairs with the lowest 7d or 14d mean 8h funding (crypto\round2_funding\<SYM>_funding.csv), or lowest 7d mean of (perp/spot-1); rest T-bill.
  Grid k{3,5} x {fund7d,fund14d,basis7d}. Kill: net Sharpe minus EW < +0.10 OR 2x-cost net return < EW. Report the opposite sign as sensitivity only (not a pass route).
R3-05 CR short-horizon reversal, long-only: weekly, hold EW the bottom-k of the 10 by L-day return. Grid L{5,7,10} x k{2,3}. Expect high turnover; a gross-positive idea that dies at costs is a valid NO-IMPROVEMENT.
  Kill: net Sharpe minus EW < +0.10 OR 2x-cost net return < EW.
R3-06 CR funding-crowding gate: daily, per symbol weight 0.05 instead of 0.10 when its L-day mean funding > its own expanding q-quantile (min 180 days of history), else 0.10; remainder T-bill.
  Grid q{70,80,90} x L{3,7}. Kill: net Sharpe minus EW-buy-hold < +0.10 OR strategy maxDD >= EW maxDD (recomputed).

## Implementation details fixed now
- Universe/dates: 10 pairs, daily closes 2020-09-01..2026-12-12 (as crypto/run.py). Day d row = close at 00:00 UTC d+1. Decision at close of row d, earns return d->d+1 (next bar).
- "Monday 00:00 UTC" = close of the Sunday row. R3-04 and R3-05 rebalance on Sunday rows. Held names are re-set to 1/k at each rebalance (drift charged).
- Funding settled at time T is assigned to day floor((T-1h)/1d) (a 00:00 settlement belongs to the day ending then; known at that close). Daily funding = sum of settlements that day.
  fundNd = mean of N daily values, requires all N present (else symbol ineligible). R3-06 L-day mean the same way. Pre-listing history is NaN, never imputed.
- basis7d: per 8h bar perp_close/spot_close-1 (bars with same open time t), daily mean over bars opening that day, then 7-day mean (all 7 days required).
- Rank ties (funding often sits at the 0.0001 baseline) broken by SYMS order (stable). Fewer than k eligible: hold the eligible ones at 1/k each, rest T-bill; none eligible: all T-bill.
- R3-06 gate: Lmean at t vs expanding quantile of own Lmean history up to and including t, min 180 valid values; before that (or NaN) weight 0.10. Only a symbol whose target changes is traded (others drift, no daily drift-trading charge). Remainder T-bill. Day-0 entry charged.
- Cash: DTB3 /100/252 per calendar day, ffill, lagged one day (rate as of t-1 earns t->t+1), per Amendment 1. Sharpe on raw net daily returns, sqrt(365) (as crypto/run.py).
- Costs 20bp per side on sum|dw| (day-0 entry charged for every portfolio incl. benchmarks); 2x = 40bp.
- Deciding benchmark: EW of 10 pairs rebalanced monthly (first row of each month) with the same cost (40bp for the 2x test). Side: entry-only buy-hold (20bp), daily-free EW.
  R3-06 kill says "EW-buy-hold": reported against both; Amendment 1 makes monthly-EW the deciding benchmark, so the kill is applied to it and the B&H diff is shown.
  2x-cost kill: strategy net return at 40bp vs monthly-EW net return at 40bp over the OOS window (vs 20bp EW also shown).
- Walk-forward: first=730 days, 5 expanding folds (linspace(730,n,6)), embargo 21 days, variant per fold by TRAIN net Sharpe on rows [0, a-21). Stitched OOS vs benchmark.
  Bootstrap: moving block (10d), 2000 resamples, seed 7; z = Sharpe diff / bootstrap SE; PASS needs the PROTOCOL bar AND z >= 3.6735 (program N=209).
  PROTOCOL bar: CI lower>0, net ret >= EW, maxDD >= EW maxDD-5pp, bar also holds at 2x, >=3/5 folds positive, >=100 decisions (days with any trade).
- N = 6 per hypothesis. Opposite-sign R3-04 is a sensitivity (6 more, reported separately, no pass route).
- Crypto EW drawdown bar recomputed from data (Amendment 6) and printed.
