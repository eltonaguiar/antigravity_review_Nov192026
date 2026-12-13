# HYPOTHESES (pre-registered 2026-12-13, before any backtest was run)
Protocol: ../PROTOCOL.md. Paper only. Data: Yahoo chart HTTP, split+dividend ADJUSTED close, daily, 2005-01-03..latest
(Stooq tried once: requires JS/apikey, dropped, no retry). Cost 5 bp per side on traded notional (also 10 bp = 2x).

## Universes (fixed up front)
- EQUITY (36): rule = large, liquid US names across 10 sectors that were listed with full daily history since Jan 2005,
  picked by 2026 mega-cap/liquidity knowledge. AAPL MSFT AMZN GOOGL NVDA META? (META excluded: IPO 2012) -> list:
  AAPL MSFT AMZN GOOGL NVDA JPM BAC WFC C GS XOM CVX COP JNJ PFE MRK ABT UNH LLY PG KO PEP WMT COST HD MCD NKE DIS CAT BA GE HON UPS INTC CSCO ORCL T VZ
  (40 candidates; any ticker with missing history is dropped and reported).
  SURVIVORSHIP CAVEAT (prominent): chosen with 2026 hindsight; names that failed/delisted are absent. Both strategy and
  EW benchmark share the bias, but the bias inflates momentum/EW levels and cannot be removed here. Point-in-time membership NOT rebuilt.
- ETF (14): SPY QQQ IWM EFA EEM XLF XLE XLK XLV XLU XLP XLY TLT GLD.
- Fallback/cash asset: SHY (also used as "bond" fallback). Cash = 0% return.

## Benchmark
EW of same universe, rebalanced monthly (month-end close signal, executed next day), same 5 bp costs. Also SPY buy-hold reported.

## Execution
Signals at month-end close t; weights take effect on return of day t+1 (close-to-close, one bar lag). All strategies
rebalance monthly (~250 decisions over window). Turnover cost = 5 bp * sum|dw| (weights after daily drift tracked).

## Variants (N = 14, fixed)
Families (U = universe, momentum = adj close[t-skip]/close[t-lb]-1):
1 MOM_126_top33, 2 MOM_252_top33: 12-1 style cross-sectional momentum (lb 126 or 252, skip 21), hold EW top third.
3 TREND_MA100_cash, 4 TREND_MA200_cash, 5 TREND_MA100_SHY, 6 TREND_MA200_SHY: per-asset, hold 1/n if asset close > its MA else
  slot to cash (3,4) or SHY (5,6).
7 VOL_10, 8 VOL_15: EW portfolio scaled by min(1, target/realized 60d vol of EW portfolio), remainder cash (no leverage).
9 DUAL_126, 10 DUAL_252: top half by momentum (lb, skip 21), each held only if its own momentum >0, else slot to cash.
11 MKT_MA150, 12 MKT_MA200: whole EW basket in only if EW-index > its MA, else cash.
13 DD_10, 14 DD_15: EW basket de-risked to cash when EW-index drawdown from running peak > 10%/15%; re-enter when index is back above its 100d MA... (rule: re-enter when index > 100d MA at a month end).

## Walk-forward
Expanding window; first 5 years train (2005-2009), then 5 equal test folds over the rest. Purge+embargo 21 trading days between
train end and test start (>= monthly holding). Per fold the variant is CHOSEN on the train window (highest net Sharpe among the
14), then its test window is the reported out-of-sample return. The concatenated selected-test series is "WF-selected".
Per-variant fixed fold results are reported for information; they are not selections.

## Pass bar (all must hold; evaluated on WF-selected series vs EW over same test days)
a) Sharpe(strat)-Sharpe(EW) block-bootstrap (block 21d, 2000 resamples, paired) 95% CI excludes 0 (lower>0);
b) net total return >= EW net; c) maxDD <= EW maxDD + 5pp; d) same at 2x costs (a-c);
e) positive excess return in >= 3 of 5 folds; f) >=100 decisions.
Multiple testing: N=14, Bonferroni alpha=0.05/14 reported; Deflated Sharpe (Bailey-LdP, N=14, variance of variant Sharpes) reported.
Do not add variants after seeing results; if so N increments and is stated.
