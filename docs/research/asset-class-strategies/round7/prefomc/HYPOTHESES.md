# R7-02 PRE-FOMC DRIFT - HYPOTHESES (written BEFORE running)

## R7-02 verbatim from ROUND7_PREREG.md

> ## R7-02 PRE-FOMC DRIFT (4 trials)
> Data: SPY_ohlcv.csv (open/close available); the FOMC announcement calendar fetched from federalreserve.gov (via BrowserOS neo if plain HTTP fails), saved with SHA-256; cash = DTB3.
> Rule: hold SPY only in the pre-announcement window and T-bill otherwise. Announcement days = scheduled FOMC statement dates (14:00 ET). W1 = hold from the close of the trading day before the announcement to the announcement-day 14:00 (proxied by that day's close when no intraday bar; state the proxy) ; W0 = overnight only (close before -> open of the announcement day).
> Variants (4): {W1, W0} x {all announcements, unscheduled excluded}. Costs 5bp per side on each entry/exit; benchmark EW of {SPY, IEF} monthly with costs AND SPY buy-and-hold; decide on excess-over-cash Sharpe, z >= 3.7365.
> Kill rules: excess Sharpe < 0.5, OR CI lower bound <= 0, OR positive in < 3/5 folds, OR 2x-cost net return < SPY buy-and-hold.

Program multiplicity: N = 268, Bonferroni two-sided z = 3.7365. PASS needs the protocol bar AND z >= 3.7365; protocol-bar-only = CANDIDATE-EXPLORATORY.

## Implementation choices (fixed now, before results)

**Data & window.** SPY and IEF from `data_ohlcv\*_ohlcv.csv` (epoch-second `ts`, `open/close/adjclose`); cash from `data_fred\DTB3.csv` (percent per annum). Study window = intersection with the protocol floor: 2004-01-02 .. 2026-12-10 (SPY ends 2026-12-11, IEF 2026-12-11, DTB3 2026-12-10). Calendar `fomc_dates.csv` (2004-2026), SHA-256 recorded in `fomc_dates_meta.json` and `results.json`.

**Calendar.** `scheduled` = the regular FOMC meetings (8/yr; 2020 has 7 because the March regular meeting was superseded by the 2020-03-15 emergency action). `unscheduled` = conference calls, notation votes and emergency statement days. Announcement day = last day of a meeting. Derivation and the cross-month (`Jan/Feb 31-1`) and file-name quirks are documented in `fetch_fomc.py`.

**Trading-day map.** An announcement date that is not a SPY trading day (e.g. the Sunday 2020-03-15 action) is mapped to the next trading day (the market's first reaction day).

**Returns.** `cc[t] = adjclose[t]/adjclose[t-1]-1` (total return). `overnight[t] = open[t]/close[t-1]-1` and `intraday` from raw prices (adjustment factor cancels in open/close ratios). 
- W1 hold on day d: `r = cc[d]`. Proxy for "announcement-day 14:00": exit at that day's close (no intraday bar) - stated per the prereg.
- W0 hold on day d: overnight only, `r = (1+overnight[d])*(1+cash_day)-1` (intraday remainder in cash).
- Non-hold day: `r = cash_day`.

**Cash.** `cash_day[t] = DTB3[t-1]/100/252`, DTB3 forward-filled onto SPY trading days and **lagged one business day** (rate observed the previous trading day).

**Costs.** 5bp per side on each entry and each exit (2 sides per announcement event = 10bp), charged against the hold day's return; 2x = 10bp/side. No cost on the cash leg.

**Benchmarks.** (B1, deciding) EW of {SPY, IEF} rebalanced monthly (month-end) with 5bp per side on turnover, fully invested, total return via adjclose. (B2) SPY buy-and-hold total return. Deciding metric = excess-over-cash Sharpe (`mean(r-cash)/std(r-cash)*sqrt(252)`); z = (Sharpe_variant - Sharpe_B1) / block-bootstrap SE of the paired difference (20-day blocks, 2000 resamples).

**Folds.** 5 expanding folds over the full window (initial train 20%, then 5 equal test segments, 21-day embargo before each test). No parameters are fitted (fixed rule), so folds only test stability: a fold is "positive" if test-segment excess-over-cash Sharpe > 0. Need >= 3/5.

**Kill rules** applied per variant: excess Sharpe < 0.5; bootstrap CI lower bound <= 0; positive in < 3/5 folds; 2x-cost net return < SPY buy-and-hold net return.

**Causality.** Scheduled meeting dates are published in advance, so the scheduled-only variants are knowable before the close of d-1. Unscheduled statement days are only known on the day itself, so any variant that trades them is **look-ahead**; it is reported as a diagnostic upper bound, and `test_causality.py` proves the truncation changes the position exactly on those days.

## Trial count
4 = {W1, W0} x {all, scheduled-only}. No parameters; no selection on test data.
