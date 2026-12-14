# ROUND 4 PRE-REGISTRATION (fixed 2026-12-14, BEFORE any round-4 run)

Binding. Same as ROUND3_PREREG.md amendments 1,3,5,7 (deciding benchmark = monthly-rebalanced EW with costs; cash = T-bill from data_fred\DTB3.csv lagged one business day; 5 expanding folds;
21-day embargo; causality + cash + cost unit tests; block bootstrap >= 2000; report z = Sharpe-diff / bootstrap SE) PLUS:
- PROGRAM MULTIPLICITY: 209 (rounds 1-3) + 17 new = N=226; Bonferroni two-sided z = 3.6934 (per-trial alpha 0.0002212), recomputed. PASS needs protocol bar AND z >= 3.69. Protocol-bar-only = CANDIDATE-EXPLORATORY.
- DATA LEVER: OHLCV now available: data_ohlcv\{SPY,QQQ,IWM,EFA,EEM}_ohlcv.csv (columns ts(epoch s),open,high,low,close,volume,adjclose; fetched through BrowserOS neo from Yahoo, 0 nulls).
  Overnight return = open[t+1]/close[t]-1 using UNADJUSTED close/open, scaled by adjclose ratios for dividends/splits (state the adjustment: factor = adjclose/close at t); intraday = close[t]/open[t]-1.
  Execution realism: an "overnight" trade is buy at close t, sell at open t+1 (market-on-close / market-on-open); cost per side 5bp base, 2x stress, plus an OPTIMISTIC 1bp-per-side sensitivity (liquid ETF) reported separately but NOT a pass route.
- SPY/QQQ/IWM/EFA/EEM are ETFs, survivorship-free as instruments; benchmark for each = buy-and-hold of the SAME ETF (entry-only cost) AND the monthly-rebalanced EW of the five ETFs (decides for basket results).
- Survivorship note (KF-2026-035): the 38-stock list is inflated vs SPY by ~0.17 Sharpe; round 4 deliberately uses index ETFs, not that list.

## Hypotheses (grids fixed; kill rules fire when WORSE)
R4-01 OVERNIGHT vs INTRADAY SPLIT: for each of SPY, QQQ, IWM hold ONLY overnight (close->next open) or ONLY intraday (open->close), rest in T-bill. 6 variants.
  Kill: net Sharpe minus same-ETF buy-and-hold Sharpe < +0.10, OR positive excess in < 3 of 5 folds, OR 2x-cost net return < buy-and-hold. Expectation stated in advance: gross overnight premium exists; ~25%/yr cost drag at 5bp per side will likely kill it - report the break-even cost per side in bp.
R4-02 TURN-OF-THE-MONTH: hold the 5-ETF EW basket from last trading day-L to first trading day+K of each month, else T-bill. Variants (L,K) in {(1,3),(2,3),(1,4)} = 3.
  Kill: net Sharpe minus monthly-EW(5 ETFs) < +0.10 OR maxDD > EW+5pp OR < 3/5 folds positive.
R4-03 HALLOWEEN: hold the 5-ETF EW basket Nov-Apr, T-bill May-Oct (trade at month-end close); variants {Nov-Apr, Oct-May(Oct 1..May 31)} = 2. Kill as R4-02.
R4-04 CONFIRMATORY commodity low-vol (replaces the unrun R3-12 futures secondary): the SAME rule as ROUND3 R3-12 (month-end, hold EW bottom-tercile by W-day vol, rest T-bill; W{10,20,60} x {monthly,quarterly} = 6) on the 11 continuous futures series commodity_futures\cache_*_F.csv
  (roll-spliced, UNADJUSTED - state the effect; negative-price oil days set to 0 return as in round 1), AND report the R3-12 ETF result split into two non-overlapping time halves (first half / second half of the OOS window) with the same kill rule.
  Kill: net Sharpe minus monthly-EW(11 futures, 5bp) < +0.10 OR < 3/5 folds positive OR 2x-cost net return < EW.
Total new trials: 6 + 3 + 2 + 6 = 17.

## Deliverables (per agent, in the dir named): HYPOTHESES.md (copy rows above verbatim + implementation details before running), run.py (`--offline`), test_causality.py (truncate-and-recompute; overnight/intraday
decomposition identity: (1+overnight)*(1+intraday) == close-to-close return exactly; cash accrual; cost charge), results.json, RESULT.md (<=60 lines; PASS / CANDIDATE-EXPLORATORY / NO-IMPROVEMENT; Sharpe diff, CI, z; break-even cost for R4-01).
Do not git commit/push. Do not modify round 1-3 files.
