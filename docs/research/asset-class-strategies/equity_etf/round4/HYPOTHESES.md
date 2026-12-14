# ROUND 4 (equity_etf) - R4-01, R4-02, R4-03 : HYPOTHESES (written before any run)

Binding source: ROUND4_PREREG.md (+ROUND3 amendments 1,3,5,7, PROTOCOL.md). Rows copied verbatim:

R4-01 OVERNIGHT vs INTRADAY SPLIT: for each of SPY, QQQ, IWM hold ONLY overnight (close->next open) or ONLY intraday (open->close), rest in T-bill. 6 variants.
  Kill: net Sharpe minus same-ETF buy-and-hold Sharpe < +0.10, OR positive excess in < 3 of 5 folds, OR 2x-cost net return < buy-and-hold. Expectation stated in advance: gross overnight premium exists; ~25%/yr cost drag at 5bp per side will likely kill it - report the break-even cost per side in bp.
R4-02 TURN-OF-THE-MONTH: hold the 5-ETF EW basket from last trading day-L to first trading day+K of each month, else T-bill. Variants (L,K) in {(1,3),(2,3),(1,4)} = 3.
  Kill: net Sharpe minus monthly-EW(5 ETFs) < +0.10 OR maxDD > EW+5pp OR < 3/5 folds positive.
R4-03 HALLOWEEN: hold the 5-ETF EW basket Nov-Apr, T-bill May-Oct (trade at month-end close); variants {Nov-Apr, Oct-May(Oct 1..May 31)} = 2. Kill as R4-02.
Trials: 6+3+2 = 11 (program N=226, Bonferroni two-sided z=3.6934). PASS = protocol bar AND z>=3.6934; protocol bar only = CANDIDATE-EXPLORATORY; else NO-IMPROVEMENT.

## Implementation details (fixed now)
- Data: data_ohlcv\*_ohlcv.csv, date = UTC date of ts. Adjustment factor f_t = adjclose_t/close_t; adjusted open = open_t*f_t.
  overnight_t = adjopen_t/adjclose_{t-1}-1 ; intraday_t = adjclose_t/adjopen_t-1 ; cc_t = adjclose_t/adjclose_{t-1}-1. Identity (1+on)(1+id)=1+cc is exact by construction (unit-tested).
  Dividend effect: f changes at ex-date, so the ex-dividend adjustment lands in the overnight leg (price drops at the open); adjclose-based returns are total returns.
- Common window = intersection of dates of all 5 ETFs (latest first date = SPY, 2010-01-04; first return day 2010-01-05). Used for all three hypotheses.
- Cash = L.cash_returns (DTB3, rate/100/252, ffill, lagged 1 business day). Costs per side 5bp base, 2x=10bp, plus 1bp optimistic sensitivity (reported separately, not a pass route).
- R4-01 sim: overnight strategy = buy close t-1, sell open t: 2 sides per day (2c per day). Same for intraday. Day return = (1+leg)*(1+share*cash_t)-1-2c, where share = fraction of the day in T-bill: 0.27 (6.5/24) for overnight strategy, 0.73 for intraday strategy (assumption). Benchmark = same-ETF buy-and-hold adjclose, entry cost c once at OOS start.
  Verdict per ETF uses the walk-forward-selected variant (overnight vs intraday chosen on TRAIN net Sharpe per fold). All 6 fixed variants are a side table on the full OOS window. R4-01 hypothesis label = best of the three ETF labels (stated in advance).
  Break-even per-side cost: bisection on c in [0,100bp] where fixed-variant OOS net total return equals same-ETF buy-and-hold net total return (also c where Sharpe diff = 0.10).
- R4-02/03: h_t=1 if close(t-1)->close(t) return is held. TOM: entry at close of the day with rank-from-end = 1+L (last day = 1), held returns = days with rank_from_end<=L or rank_from_start<=K (first day=1). Halloween: held returns = days whose month is in set (position enters at prior month-end close).
  Risky leg = 5-ETF EW, month-end rebalanced (cost c on turnover, charged only while held). Switch cost c*|dh|. Benchmark = same EW monthly rebalanced, entry cost at OOS start. Calendar knowledge (month end) is deterministic, not data-snooped.
- Walk-forward: 5 expanding folds, train_frac 0.35, 21-day embargo, variant chosen on train net Sharpe; bootstrap block 21, B=2000, seed 7 (reused round3 lowvol_lib, read-only import). Folds-positive = fold total return minus benchmark > 0.
- Protocol bar: CI lower of Sharpe diff >0, return >= bench, maxDD >= bench-5pp, 2x survives (CI lower >0 and 2x return >= 1x bench), >=3/5 folds.
