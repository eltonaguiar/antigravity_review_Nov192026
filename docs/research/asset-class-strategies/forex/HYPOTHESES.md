# HYPOTHESES (FOREX) - pre-registered before any run, 2026-12-13

## Data
Stooq returned a JS proof-of-work challenge (failure 1, source dropped, not retried). Source: FRED public CSV, daily noon NY
rates: DEXUSEU, DEXUSUK, DEXJPUS, DEXUSAL, DEXUSNZ, DEXCAUS, DEXSZUS. Pairs EURUSD,GBPUSD,AUDUSD,NZDUSD (as given), USDJPY,
USDCAD,USDCHF (as given/inverted from FRED), plus synthetic crosses EURJPY=EURUSD*USDJPY, GBPJPY=GBPUSD*USDJPY,
EURGBP=EURUSD/GBPUSD. 10 pairs. Single fixing per day: signal at fix t, trade at fix t+1 (next-bar execution, close-to-close).
Carry/PPP: SKIPPED (no rate/PPP series pulled; FRED policy rates would add a second data set with varying start dates).
All returns are SPOT-ONLY: swap/carry accrual is NOT included for strategy or benchmark. This is a material caveat: a
long/short book systematically earns/pays rate differentials that are omitted. Cost: 2 bp per side on |position change|
per pair (x2 and 5 bp stress).

## Benchmarks
Decisive: EW buy-and-hold of the same 10 pairs, long base currency as quoted, daily-rebalanced to 1/10 weight (spot only).
Also: zero-return cash; single pair EURUSD.

## Variants (N = 9)
Position per pair in {-1,0,+1}/10 gross-scaled so that gross exposure sums to 1 (sign weights /10).
- TSM_L, L in {21,63,252} days: sign of L-day return (3)
- XSM_L, L in {21,63,252}: long top 3 / short bottom 3 pairs by L-day return, each +-1/6... (3)
- VT_L, L in {21,63,252}: TSM sign, scaled per pair to 10% annual vol (60d vol, cap leverage 3 per pair), then /10 (3)
Rebalance daily, cost on turnover. Hold-horizon ~ lookback; purge/embargo = 21 days.

## Selection and validation
Expanding walk-forward, 5 folds on test windows of equal length covering the last ~15 years (first train >= 2000-2010,
purge 21 + embargo 21 days). Variant chosen per fold by net train Sharpe only; the chosen-variant OOS stream concatenated
is the candidate strategy. Bonferroni alpha = 0.05/9 = 0.0056; DSR reported with N=9.

## Pass bar (protocol)
Net Sharpe(strat) - Sharpe(EW) with block bootstrap (block 21, 2000 resamples) 95% CI excluding 0 (positive); net return
>= EW; maxDD <= EW maxDD + 5pp; survives 2x cost; positive excess return in >=3 of 5 folds; >=100 independent decisions.
Fail any = NO-IMPROVEMENT. No variants added after results.
Note: strategy is long/short and EW is long-only base; comparison is as protocol dictates, Sharpe on daily spot returns.
