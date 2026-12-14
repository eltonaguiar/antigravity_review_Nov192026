# R6-02 HYPOTHESES (written 2026-12-14 BEFORE any run). Binding: ..\ROUND6_PREREG.md. Verbatim row:

## R6-02 COT MANAGED-MONEY (disaggregated) ON ETFS (4 trials) - repeats KF-2026-027 with the better data
Data: Socrata dataset 72hh-3qpy 'Disaggregated - Futures Only' (columns m_money_positions_long_all / short_all, open_interest_all; history from 2006-06-13); query via the SAME in-page route or plain HTTPS (plain HTTPS to publicreporting.cftc.gov worked 2026-12-14);
cache JSON with SHA-256. Timing: Tuesday position usable the next Monday (publication lag unit test). ETF mapping as KF-2026-027 (GLD SLV USO UNG CPER DBA FXE FXY SPY QQQ; data_ohlcv\*).
Variants: M1 contrarian when managed-money net/OI is in the bottom quintile of its trailing 156 weeks (long) and top quintile (flat); M2 same with 52 weeks; M3 trend on 4-week change in net/OI; M4 M1 AND commercial-hedger tilt not extreme. Benchmark: monthly-rebalanced EW of the same ETFs with 5bp costs; kill rules as ROUND5 OBJ-S (z), folds >= 3/5, 2x cost.

## Implementation details fixed now (clarifications, not changes)
- DEVIATION (stated, forced by the data): the disaggregated report covers physical commodities only; it has NO managed-money rows for EURO FX, JPY, E-mini S&P, Nasdaq mini
  (checked: the dataset's 902 market names contain no financial futures of that kind used in KF-2026-027). FXE, FXY, SPY, QQQ are therefore DROPPED; universe = GLD SLV USO UNG CPER DBA (6 ETFs).
  Contract codes: GOLD 088691, SILVER 084691, WTI 067651, NAT GAS 023651, COPPER 085692, CORN 002602 (->DBA). Rows are joined by code (names changed over time), de-duplicated by report date.
  Benchmark EW = the same 6 ETFs. CPER prices are not in data_ohlcv; the local file cot\cache_CPER.csv (adjclose) is used (read-only). Other 5 from data_ohlcv\*_ohlcv.csv adjclose.
- Features: mm = (m_money_long - m_money_short)/OI ; comm = (comm_long - comm_short)/OI. pct_W(x) = share of the trailing W weekly values (incl. latest, min W obs) below latest.
- Position p per ETF in {0,0.5,1}, weight p/6, remainder T-bill (DTB3 lagged one business day).
  M1: p=1 if pct_156(mm)<=0.2, 0 if >=0.8, else 0.5. M2: same with W=52. M3: p=1 if mm(t)-mm(t-4w)>0 else 0. M4: p = M1 position when 0.2<pct_156(comm)<0.8, else 0.5 (hedger tilt extreme -> neutral).
- Timing: value as-of Tuesday is effective Tuesday+6 days (Monday); simulator then adds the lib's one more day (decision at close, trade next close, earn from i+2): conservative.
- Sim/walk-forward: equity_etf\round3\lowvol_lib.run_class (unmodified): 5 expanding folds from 35% of the window, 21-day embargo, best TRAIN net Sharpe variant per fold, 5bp/side (2x = 10bp), block bootstrap 2000 (21d), z = diff/SE vs Bonferroni z=3.727 (N=258).
  Rebalance flags = days when any target weight changes (weekly) plus month-ends for the benchmark.
- Labels: PASS = protocol bar AND z>=3.727; protocol bar only = CANDIDATE-EXPLORATORY; else NO-IMPROVEMENT. Kill (worse): Sharpe diff<0.10, OR folds positive <3/5, OR 2x-cost return < EW, OR maxDD > EW+5pp.
- DATA NOTE (found at fetch time): the dataset has no comm_positions_long_all/short_all columns. The commercial hedger = Producer/Merchant/Processor/User: prod_merc_positions_long/short (swap dealers excluded). comm = (prod_merc_long - prod_merc_short)/OI. Rows are futures-only (futonly_or_combined recorded).
