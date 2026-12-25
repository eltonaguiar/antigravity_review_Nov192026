# ROUND 7 PRE-REGISTRATION (fixed 2026-12-25, BEFORE any round-7 run)

Same amendments as ROUND3/4/5/6_PREREG.md (deciding benchmark = EW of the same universe rebalanced monthly WITH the class cost; cash = T-bill from data_fred\DTB3.csv, lagged one business day; 5 expanding folds; 21-day embargo; next-bar execution;
causality tests; block bootstrap >= 2000; report z = Sharpe-diff / bootstrap SE).
PROGRAM MULTIPLICITY: 258 (rounds 1-6) + 10 new = N=268; Bonferroni two-sided z = 3.7365 (per-trial alpha 0.0001866). PASS needs the protocol bar AND z >= 3.7365. Protocol-bar-only = CANDIDATE-EXPLORATORY.
Not a promotion in the audit team's pipeline (PROMOTED_DEFINITION.md); no pod, no forward registration.

MOTIVATION: two literature-sourced ideas from NEO_RESEARCH.md that we have never tested: the MAX lottery effect and the pre-FOMC drift. Both are cheap, both use cached data (the FOMC calendar is the only fetch), and both have a stated economic mechanism.

## R7-01 MAX LOTTERY EFFECT (6 trials)
Data: equity_etf\cache\*.csv (38 US large caps, adjusted close; ETFs secondary and not counted here).
Rule: on each month-end t hold for the next month EW the stocks in the LOWEST quintile (or tercile) of MAX, where MAX_i(t) = max daily simple return of stock i over the past L trading days ending t; ranks use data up to t only; next-bar (next trading day close) execution; fully invested.
Variants (6): L in {21, 63} x q in {20%, 33%} for the LONG-low-MAX rule (4), plus the HIGH-MAX quintile (L=21) as a reverse-reference (1) and a long-low / short-high 50/50 of L=21 (1, borrow cost 50bp/yr on the short leg).
Benchmark (decides): EW of the same 38 names, monthly rebalanced with 5bp costs; also report EW daily-free.
Costs 5bp per side on turnover (also 2x and 10bp).
Pass bar (PROTOCOL.md item 6) with z >= 3.7365.
Kill rules (fire when WORSE): net Sharpe minus EW Sharpe < +0.10, OR bootstrap CI lower bound <= 0, OR positive excess in < 3/5 folds, OR 2x-cost net return < EW.

## R7-02 PRE-FOMC DRIFT (4 trials)
Data: SPY_ohlcv.csv (open/close available); the FOMC announcement calendar fetched from federalreserve.gov (via BrowserOS neo if plain HTTP fails), saved with SHA-256; cash = DTB3.
Rule: hold SPY only in the pre-announcement window and T-bill otherwise. Announcement days = scheduled FOMC statement dates (14:00 ET). W1 = hold from the close of the trading day before the announcement to the announcement-day 14:00 (proxied by that day's close when no intraday bar; state the proxy) ; W0 = overnight only (close before -> open of the announcement day).
Variants (4): {W1, W0} x {all announcements, unscheduled excluded}. Costs 5bp per side on each entry/exit; benchmark EW of {SPY, IEF} monthly with costs AND SPY buy-and-hold; decide on excess-over-cash Sharpe, z >= 3.7365.
Kill rules: excess Sharpe < 0.5, OR CI lower bound <= 0, OR positive in < 3/5 folds, OR 2x-cost net return < SPY buy-and-hold.

## Deliverables
round7\max_lottery\ and round7\prefomc\ under asset-class-strategies: HYPOTHESES.md (rows copied verbatim BEFORE running), run.py (--offline), test_causality.py, results.json, RESULT.md (<=60 lines; verdict PASS / CANDIDATE-EXPLORATORY / NO-IMPROVEMENT, Sharpe diff, CI, z, folds, 2x cost, turnover, kill-rule status). Quote real output. No git.
