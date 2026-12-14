# ROUND 3 PRE-REGISTRATION (fixed 2026-12-14 ~00:05Z, BEFORE any round-3 run)

Source: reviews/ROUNDA_DIGEST.md (blind-panel ideas, digest-verified) + reviews/ROUNDB_DIGEST.md. Protocol: PROTOCOL.md (unchanged) plus the amendments below.
Paper research only. Do not git commit/push. Do not modify round-1/2 files. Each agent works in <class>\round3\ (create).

## Amendments to PROTOCOL.md for round 3
1. DECIDING BENCHMARK = equal-weight of the SAME universe rebalanced MONTHLY WITH the class's own costs (daily-free EW reported as a side number). Cash = T-bill from data_fred\DTB3.csv
   (daily annual %, '.' missing; daily cash return = rate/100/252, forward-fill past data only, lag one business day). Do NOT fetch FRED over HTTP (times out here).
2. PROGRAM-WIDE MULTIPLICITY. Trials so far = 149 (77 round-1 + 17+19+10+11+7+8 round-2). Round 3 adds 10 hypotheses x 6-variant grids = 60 -> N=209; Bonferroni two-sided FWER 0.05
   gives z=3.6735 (per-trial alpha 0.0002392), recomputed. Labels: PASS = passes the PROTOCOL bar AND the OOS Sharpe-difference z >= 3.67 (or the family-level N stated below);
   passes the PROTOCOL 95% bar only = CANDIDATE-EXPLORATORY (never promoted, never registered forward). Everything else = NO-IMPROVEMENT. Report the z of the Sharpe difference
   (diff / bootstrap SE) in every RESULT.md.
3. The three low-vol hypotheses (R3-01 equity, R3-02 crypto, R3-12 commodity) are ONE FAMILY (18 variants); report the family result once, with its own N=18 inside the program N.
4. Close-only data: cached price files are close/adjclose only (no open/high/low/volume). Any idea needing OHLC/volume must use the stated proxy or be dropped, not improvised.
5. Selection on train folds only, 5 expanding folds, 21-day embargo (>= holding period), next-bar execution (signal at close t, earn from t+1), 1x and 2x cost, block bootstrap >= 2000.
   One variant chosen per fold by TRAIN net Sharpe. Report every variant on the full OOS window as a side table only. Causality tests (truncate-and-recompute) for every feature; unit-test
   cash accrual and the cost charge. Report maxDD vs EW, folds positive, turnover, cost drag, 2x-cost result, kill-rule status.
6. Recompute the crypto EW buy-and-hold max drawdown from the cached data (the ~75% figure was from memory) before fixing any drawdown bar for crypto studies.
7. Costs per side: crypto 10bp fee + 10bp slippage (20bp) ; equity/ETF/commodity 5bp ; FX 2bp (stress 5bp) ; bond ETF 3bp.

## Hypotheses (exact rules, grids <=6, kill rules fire when results are WORSE)
R3-01 EQ low-vol/low-beta: month-end, hold EW the lowest-risk quantile q of the 38 stocks (equity_etf\cache\*.csv, 38 names): by trailing vol60, vol120 or 250d beta vs the EW of the 38; fully invested. Grid {vol60,vol120,beta250} x q{20%,33%}.
  Kill: OOS net Sharpe minus monthly-EW Sharpe < +0.10, OR maxDD > EW+5pp, OR 2x-cost net return < EW.
R3-02 CR low-vol: month-start, hold EW the k lowest W-day-vol of the 10 pairs (crypto\*USDT_1d.csv), rest in T-bill. Grid k{3,5} x W{30,60,90}. 20bp/side.
  Kill: net Sharpe minus EW-buy-hold(20bp entry) < +0.10, OR maxDD > EW+5pp (also require strategy maxDD < 55%), OR 2x-cost return < EW.
R3-12 CM low-vol: month-end, hold EW the bottom tercile by W-day vol of the 8 commodity ETFs (commodity_futures\cache_{GLD,SLV,USO,UNG,DBA,DBB,CPER,PDBC}.csv), rest T-bill; futures secondary.
  Grid W{10,20,60} x rebalance{monthly,quarterly}. Kill: net Sharpe minus monthly-EW < +0.10 OR maxDD > EW+5pp.  (PDBC starts 2014-11: short OOS, state it.)
R3-04 CR low-funding/basis tilt: every Monday 00:00 UTC hold EW the k pairs with the lowest 7d or 14d mean 8h funding (crypto\round2_funding\<SYM>_funding.csv), or lowest 7d mean of (perp/spot-1); rest T-bill.
  Grid k{3,5} x {fund7d,fund14d,basis7d}. Kill: net Sharpe minus EW < +0.10 OR 2x-cost net return < EW. Report the opposite sign as sensitivity only (not a pass route).
R3-05 CR short-horizon reversal, long-only: weekly, hold EW the bottom-k of the 10 by L-day return. Grid L{5,7,10} x k{2,3}. Expect high turnover; a gross-positive idea that dies at costs is a valid NO-IMPROVEMENT.
  Kill: net Sharpe minus EW < +0.10 OR 2x-cost net return < EW.
R3-06 CR funding-crowding gate: daily, per symbol weight 0.05 instead of 0.10 when its L-day mean funding > its own expanding q-quantile (min 180 days of history), else 0.10; remainder T-bill.
  Grid q{70,80,90} x L{3,7}. Kill: net Sharpe minus EW-buy-hold < +0.10 OR strategy maxDD >= EW maxDD (recomputed).
R3-03 FX compression breakout (CLOSE-ONLY PROXY, stated deviation from an OHLC range): per pair sign +1 if close > max of prior N closes AND 20d std of daily returns / mean abs daily return < thr, -1 on the mirror, else flat; exit on opposite signal or 10d timeout; weight 1/10 per pair.
  Data forex\data\DEX{USEU,USUK,JPUS,USAL,USNZ,CAUS,SZUS}.csv, crosses synthesised as in forex\run.py. Grid thr{0.6,0.7,0.8} x N{10,20}. Include spot return only AND report the carry-accrual-inclusive version separately using forex\round2\data rates.
  Kill: pooled OOS net Sharpe minus EW(10 pairs) < +0.10 OR positive excess in < 3 of 5 folds OR 2x-cost Sharpe diff < 0; report correlation to 21/63d time-series momentum.
R3-09 FX cross-sectional skewness: month-end, long the 2 (or 3) currencies with most negative 126/252/504d return skewness, short the 2 (or 3) most positive, with rate accrual (forex\round2 conventions and rates; EUR/GBP stale after 2026-01: end the sample 2026-02-27 as in round 2).
  Grid lookback{126,252,504} x legs{2,3}. Kill: excess-over-cash Sharpe minus accruing-EW Sharpe < +0.10 OR bootstrap CI lower bound <= 0.
R3-10 FX cross-sectional 5d reversal: re-rank every 1 or 3 days, long bottom-3 / short top-3 pairs by L-day return, 1/6 each. Grid L{3,5,7,10} x rerank{1,3}d (6 variants: choose 6 of the 8 by listing them first). 2bp and 5bp stress.
  Kill: net Sharpe minus EW < +0.10 OR 2x-cost Sharpe < 0. Expected to die on cost: report turnover and the cost drag.
R3-07 BD TIP/IEF breakeven relative value, sleeve {TIP,IEF,SHY}: z of log(adjTIP/adjIEF) over W; MR: z<-1 hold TIP 100%, z>+1 hold IEF 100%, else EW of the three; MOM = signs reversed; cash = T-bill. Grid W{60,126,252} x sign{MR,MOM}.
  Data bond\{TIP,IEF,SHY}.csv adjusted close, bond\round2\DTB3.csv. Kill: sleeve net Sharpe minus monthly-EW(TIP,IEF,SHY, 3bp) < +0.10 OR excess return negative in >= 3 of 5 folds.

## Not run in round 3 (recorded so they are not silently dropped)
R3-08 equity PEAD from EDGAR (heavy new data; prior eq1_pead_backtest already failed externally); R3-11 commodity EIA inventory gate (light new data; defer to round 4 if any commodity candidate survives);
roll-yield/term-structure carry (no second-contract data); any gap/ATR/volume idea (no OHLCV in caches).

## Deliverables per agent (in <class>\round3\)
HYPOTHESES.md (copy the relevant rows above verbatim and add implementation details BEFORE running), run.py (`--offline`), test_causality.py, results.json, RESULT.md (<=60 lines: verdict
PASS / CANDIDATE-EXPLORATORY / NO-IMPROVEMENT, Sharpe diff, its CI AND z, folds, 2x-cost, turnover, kill-rule status per hypothesis). Run everything; quote real output. Honest verdicts; no tuning to force a pass.
