# Ledger unresolved rows: mechanism attribution (t_a584e7a1)
Every row the basis-conversion card left with `conv_status=unresolved` (8,566 rows, 54 engines) is attributed here to a measured mechanism. The declared basis, the converted prices, and the 25 bps gate are the parent card's - nothing is re-derived and no earlier artifact is edited.
## Result
| | rows | share |
|---|---:|---:|
| unresolved rows in scope | 8566 | 100.00% |
| explained by a measured mechanism | 8452 | 98.67% |
| residual after the explanation | 114 | 1.33% |

Mechanisms (rows): INTRABAR_ATR_STOP 4949, INTRADAY_SESSION 2387, SMALL_SAMPLE 555, OFF_BAR_24H_HOLD 429, DUPLICATE_ID 246.
## Card premises, checked against the parent's own table
- `CR-10`: in the unresolved set (n=1450) - INTRADAY_SESSION, 1450 of 1450 rows explained.
- `HEN-TAC-EQ-MOM12`: in the unresolved set (n=807) - INTRABAR_ATR_STOP, 797 of 807 rows explained.
- `HEN-TAC-ETF-MOM12`: in the unresolved set (n=837) - INTRABAR_ATR_STOP, 808 of 837 rows explained.
- `HEN-TAC-EQ-DONCH55`: in the unresolved set (n=326) - INTRABAR_ATR_STOP, 323 of 326 rows explained.
- `HERMES-N02`: in the unresolved set (n=386) - INTRABAR_ATR_STOP, 384 of 386 rows explained.
- `HERMES-06`: in the unresolved set (n=394) - INTRADAY_SESSION, 394 of 394 rows explained.
- `HERMES-CRYPTO-FUNDING-CARRY`: in the unresolved set (n=429) - OFF_BAR_24H_HOLD, 428 of 429 rows explained.
- `FOREX_CONNORS_RSI2`: the card lists this engine as a diffuse residual, but the parent's measured table identifies it at 100.0% within 25 bps (n=987) under same_close->same_close, so it is not part of the unresolved population

## What the two shapes actually are
**The bimodal engines are intrabar stops, not a bar vintage.** In all 13 bimodal engines every far-off row (|gap| > 25 bps) is a stop or target exit and no non-stop row is far off (1699 far-off rows are stop/target, 0 are not). Grouped by entry year and by symbol, no cell has more far-off rows than stop rows (max far-off-minus-stop share = 0.00 pp over every symbol and year cell with n >= 5, 0 such cells), which is what a vintage subpopulation would have produced. The panels carry a single vintage (one manifest `fetched_at` per directory) and the ledger has no cache-date field, so a per-row vintage cohort is not representable - and it is not needed, because the fill price is reproduced as a level: `entry -/+ K x ATR14`, K in {1.5, 2.0, 2.5, 3.0}.
**The diffuse engines stamp intraday/session fills.** CR-10 enters at 12:00Z and 00:00Z and exits two hours later; HERMES-05/06/07 enter on a 4-hour grid (00/04/08/12/16/20Z); FUNDING-CARRY holds 24h from an intraday entry; FU-02/FU-03 exit at a futures session close. Across the 2816 rows of these 12 engines, 2735 entries sit strictly inside the day's [low, high], 2747 entries and 2790 exits match no O/H/L/C of any bar within +-4 days, and 2815 of 2816 stamped moves fit inside the high/low envelope of the bars the hold spans (the one exception is named in the residual). A UTC-vs-exchange day shift is rejected: a shifted fill would land on another bar's open or close, and 96-100% of the stamps land on nothing; the only coincidences are 00:00Z entries that equal the day's open or the prior close, which is the boundary price itself, not a shifted fill. Median day range 334 bps vs median |gap| 39 bps: the residual is a fraction of the un-modelled intraday range.
## Per engine
| engine | n | mechanism | explained | residual | stop rule / evidence |
|---|---:|---|---:|---:|---|
| CR-10 | 1450 | INTRADAY_SESSION | 1450 | 0 | entry inside day range 1420/1450, no bar-field match 1393/1450, move feasible in hold envelope 1450/1450 |
| HEN-TAC-ETF-MOM12 | 837 | INTRABAR_ATR_STOP | 808 | 29 | exit = entry -3.0 x mean14_prev; 233/268 stop rows reproduce within 25 bps (median implied 3.00x) |
| HEN-TAC-EQ-MOM12 | 807 | INTRABAR_ATR_STOP | 797 | 10 | exit = entry -3.0 x mean14_prev; 213/226 stop rows reproduce within 25 bps (median implied 3.00x) |
| HERMES-N03 | 543 | INTRABAR_ATR_STOP | 520 | 23 | exit = entry -3.0 x mean14_prev; 257/295 stop rows reproduce within 25 bps (median implied 3.00x) |
| HERMES-N04 | 511 | INTRABAR_ATR_STOP | 492 | 19 | exit = entry -2.0 x mean14_prev; 276/317 stop rows reproduce within 25 bps (median implied 2.00x) |
| HERMES-CRYPTO-FUNDING-CARRY | 429 | OFF_BAR_24H_HOLD | 428 | 1 | entry inside day range 390/429, no bar-field match 425/429, move feasible in hold envelope 428/429 |
| HERMES-06 | 394 | INTRADAY_SESSION | 394 | 0 | entry inside day range 392/394, no bar-field match 393/394, move feasible in hold envelope 394/394 |
| HERMES-N02 | 386 | INTRABAR_ATR_STOP | 384 | 2 | exit = entry -2.0 x mean14_prev; 167/169 stop rows reproduce within 25 bps (median implied 2.00x) |
| HEN-TAC-CRY-MOM12 | 361 | INTRABAR_ATR_STOP | 361 | 0 | exit = entry -3.0 x mean14_prev; 108/108 stop rows reproduce within 25 bps (median implied 3.00x) |
| HEN-TAC-EQ-DONCH55 | 326 | INTRABAR_ATR_STOP | 323 | 3 | exit = entry -3.0 x mean14_prev; 85/89 stop rows reproduce within 25 bps (median implied 3.00x) |
| HERMES-05 | 324 | INTRADAY_SESSION | 324 | 0 | entry inside day range 317/324, no bar-field match 322/324, move feasible in hold envelope 324/324 |
| HRV-COM-1 | 289 | INTRABAR_ATR_STOP | 289 | 0 | exit = entry -2.5 x mean14_prev; 205/205 stop rows reproduce within 25 bps (median implied 2.50x) |
| HEN-TAC-CRY-BBBREAK | 246 | INTRABAR_ATR_STOP | 246 | 0 | exit = entry -2.5 x mean14_prev; 66/66 stop rows reproduce within 25 bps (median implied 2.50x) |
| KYT-03 | 246 | DUPLICATE_ID | 246 | 0 | 246 identical tuples to HEN-TAC-CRY-BBBREAK, side empty |
| HRV-FUT-1 | 218 | INTRABAR_ATR_STOP | 218 | 0 | exit = entry -2.5 x mean14_prev; 120/120 stop rows reproduce within 25 bps (median implied 2.50x) |
| FU-06-V1 | 151 | INTRABAR_ATR_STOP | 136 | 15 | exit = entry -1.5 x wilder14_prev; 88/105 stop rows reproduce within 25 bps (median implied 1.50x) |
| EQ-04 | 149 | INTRABAR_ATR_STOP | 145 | 4 | exit = entry -2.0 x wilder14_prev; 58/62 stop rows reproduce within 25 bps (median implied 2.00x) |
| HERMES-07 | 135 | INTRADAY_SESSION | 135 | 0 | entry inside day range 133/135, no bar-field match 135/135, move feasible in hold envelope 135/135 |
| HERMES-N05 | 125 | INTRABAR_ATR_STOP | 122 | 3 | exit = entry -2.0 x mean14_prev; 41/44 stop rows reproduce within 25 bps (median implied 2.00x) |
| FU-03 | 54 | INTRADAY_SESSION | 54 | 0 | entry inside day range 54/54, no bar-field match 52/54, move feasible in hold envelope 54/54 |
| LAB-BOND-TLT200 | 48 | SMALL_SAMPLE | 48 | 0 | n < 50; already 100.00% within 25 bps |
| BD-05 | 44 | SMALL_SAMPLE | 44 | 0 | n < 50; already 100.00% within 25 bps |
| EQ-03 | 44 | SMALL_SAMPLE | 44 | 0 | n < 50; already 100.00% within 25 bps |
| MC-01 | 41 | SMALL_SAMPLE | 41 | 0 | n < 50; already 100.00% within 25 bps |
| HERMES-03 | 30 | SMALL_SAMPLE | 30 | 0 | n < 50; already 100.00% within 25 bps |
| LAB-EQUITY-SPY200 | 30 | SMALL_SAMPLE | 30 | 0 | n < 50; already 100.00% within 25 bps |
| EQUITY_BB_BREAKOUT | 27 | SMALL_SAMPLE | 27 | 0 | n < 50; already 100.00% within 25 bps |
| MEMECOIN_RSI_REVERSAL | 24 | SMALL_SAMPLE | 24 | 0 | n < 50; already 100.00% within 25 bps |
| BH-IEF | 23 | SMALL_SAMPLE | 23 | 0 | n < 50; already 100.00% within 25 bps |
| BH-TLT | 23 | SMALL_SAMPLE | 23 | 0 | n < 50; already 100.00% within 25 bps |
| BH-ES | 22 | SMALL_SAMPLE | 21 | 1 | n < 50; already 95.45% within 25 bps |
| FU-02 | 22 | INTRADAY_SESSION | 22 | 0 | entry inside day range 21/22, no bar-field match 20/22, move feasible in hold envelope 22/22 |
| CM-03 | 21 | SMALL_SAMPLE | 21 | 0 | n < 50; already 100.00% within 25 bps |
| CH-C2 | 19 | SMALL_SAMPLE | 19 | 0 | n < 50; already 100.00% within 25 bps |
| CH-C1 | 16 | SMALL_SAMPLE | 16 | 0 | n < 50; already 100.00% within 25 bps |
| HERMES-08 | 15 | SMALL_SAMPLE | 15 | 0 | n < 50; already 100.00% within 25 bps |
| CH-B4 | 14 | SMALL_SAMPLE | 14 | 0 | n < 50; already 100.00% within 25 bps |
| BH-GLD | 12 | SMALL_SAMPLE | 12 | 0 | n < 50; already 100.00% within 25 bps |
| BH-MSFT | 12 | SMALL_SAMPLE | 12 | 0 | n < 50; already 100.00% within 25 bps |
| BH-NVDA | 12 | SMALL_SAMPLE | 11 | 1 | n < 50; already 91.67% within 25 bps |
| BH-QQQ | 12 | SMALL_SAMPLE | 12 | 0 | n < 50; already 100.00% within 25 bps |
| BH-SPY | 12 | SMALL_SAMPLE | 12 | 0 | n < 50; already 100.00% within 25 bps |
| CR-02 | 12 | SMALL_SAMPLE | 9 | 3 | n < 50; already 75.00% within 25 bps |
| BH-BTC | 11 | SMALL_SAMPLE | 11 | 0 | n < 50; already 100.00% within 25 bps |
| EQUITY_EARNINGS_GAP_FADE | 9 | SMALL_SAMPLE | 9 | 0 | n < 50; already 100.00% within 25 bps |
| PC-01_rv5 | 9 | SMALL_SAMPLE | 9 | 0 | n < 50; already 100.00% within 25 bps |
| EQUITY_RSI35_HOLD30_SMA | 8 | SMALL_SAMPLE | 8 | 0 | n < 50; already 100.00% within 25 bps |
| PC_VOL_DIP_BUY | 4 | SMALL_SAMPLE | 4 | 0 | n < 50; already 100.00% within 25 bps |
| T-EQUITY-01 | 2 | INTRADAY_SESSION | 2 | 0 | entry inside day range 2/2, no bar-field match 2/2, move feasible in hold envelope 2/2 |
| T-ETF-01 | 2 | INTRADAY_SESSION | 2 | 0 | entry inside day range 2/2, no bar-field match 2/2, move feasible in hold envelope 2/2 |
| T-FOREX-04 | 2 | INTRADAY_SESSION | 2 | 0 | entry inside day range 2/2, no bar-field match 2/2, move feasible in hold envelope 2/2 |
| T-BOND-DURATION | 1 | INTRADAY_SESSION | 1 | 0 | entry inside day range 1/1, no bar-field match 0/1, move feasible in hold envelope 1/1 |
| T-COMMODITY-02 | 1 | INTRADAY_SESSION | 1 | 0 | entry inside day range 1/1, no bar-field match 1/1, move feasible in hold envelope 1/1 |
| TLT_OVERSOLD_BOUNCE | 1 | SMALL_SAMPLE | 1 | 0 | n < 50; already 100.00% within 25 bps |

## Residual (114 rows)
| engine | rows | what the residual is | example |
|---|---:|---|---|
| HEN-TAC-ETF-MOM12 | 27 | stop exit is an intrabar level tighter than K*ATR14 and matches no bar field (trailing ratchet or an ATR refreshed inside the trade) | IWM 2005-03-10->2005-03-29 gap 108.4 bps |
| HERMES-N03 | 17 | stop fill coincides with the exit bar's open within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | CL=F 2005-03-04->2005-05-02 gap 306.0 bps |
| FU-06-V1 | 13 | stop exit is an intrabar level tighter than K*ATR14 and matches no bar field (trailing ratchet or an ATR refreshed inside the trade) | NG=F 2022-03-17->2022-04-11 gap -120.6 bps |
| HERMES-N04 | 9 | stop fill coincides with the exit bar's open within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | HG=F 2005-11-28->2005-11-29 gap 118.1 bps |
| HEN-TAC-EQ-MOM12 | 7 | stop exit is an intrabar level tighter than K*ATR14 and matches no bar field (trailing ratchet or an ATR refreshed inside the trade) | MSFT 2010-05-07->2010-05-21 gap -94.0 bps |
| HERMES-N04 | 6 | stop fill coincides with the exit bar's open/high within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | SI=F 2008-05-22->2008-05-29 gap -217.3 bps |
| HEN-TAC-EQ-DONCH55 | 3 | stop exit is an intrabar level tighter than K*ATR14 and matches no bar field (trailing ratchet or an ATR refreshed inside the trade) | NVDA 2015-08-10->2015-08-24 gap -270.6 bps |
| EQ-04 | 3 | stop exit is an intrabar level tighter than K*ATR14 and matches no bar field (trailing ratchet or an ATR refreshed inside the trade) | AAPL 2005-02-16->2005-03-03 gap 89.6 bps |
| HERMES-N05 | 3 | stop fill coincides with the exit bar's open within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | DOGE-USD 2022-04-26->2022-04-27 gap 117.4 bps |
| CR-02 | 3 | stop exit is an intrabar level tighter than K*ATR14 and matches no bar field (trailing ratchet or an ATR refreshed inside the trade) | BTC-USD 2015-01-14->2015-01-14 gap -987.5 bps |
| HEN-TAC-EQ-MOM12 | 2 | stop fill coincides with the exit bar's close within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | MSFT 2011-11-09->2011-11-22 gap 39.5 bps |
| HERMES-N03 | 2 | stop fill coincides with the exit bar's open/low within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | SI=F 2005-07-29->2005-08-15 gap 45.6 bps |
| HERMES-N03 | 2 | stop fill coincides with the exit bar's open/high/low within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | GC=F 2006-03-02->2006-03-08 gap 44.0 bps |
| HERMES-N03 | 2 | stop fill coincides with the exit bar's open/high within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | SI=F 2006-12-15->2006-12-18 gap -303.4 bps |
| HERMES-N04 | 2 | stop fill coincides with the exit bar's open/high/low within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | GC=F 2006-07-10->2006-07-25 gap 77.4 bps |
| HERMES-N04 | 2 | stop fill coincides with the exit bar's open/low within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | HG=F 2009-01-07->2009-01-13 gap 762.0 bps |
| HERMES-N02 | 2 | stop fill coincides with the exit bar's open within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | BTC-USD 2022-09-13->2022-09-14 gap 25.3 bps |
| FU-06-V1 | 2 | stop fill coincides with the exit bar's high within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | GC=F 2025-01-10->2025-02-05 gap -44.7 bps |
| HEN-TAC-ETF-MOM12 | 1 | entry precedes 14 panel bars (adjusted-vintage start), so the K*ATR14 level cannot be measured on this row | QQQ 2005-01-05->2005-01-21 gap 111.4 bps |
| HEN-TAC-ETF-MOM12 | 1 | stop fill coincides with the exit bar's close within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | IWM 2011-09-07->2011-10-03 gap 410.2 bps |
| HEN-TAC-EQ-MOM12 | 1 | stop fill coincides with the exit bar's low within 5 bps - an exit-at-bar-price stop, not the K*ATR14 level | MSFT 2007-02-06->2007-03-01 gap 30.5 bps |
| HERMES-CRYPTO-FUNDING-CARRY | 1 | stamped move exceeds the high/low envelope of the bars it spans | ETHUSDT 2020-05-06->2020-05-07 gap 256.3 bps |
| EQ-04 | 1 | entry precedes 14 panel bars (adjusted-vintage start), so the K*ATR14 level cannot be measured on this row | AAPL 2005-01-10->2005-01-11 gap -138.5 bps |
| BH-ES | 1 | non-stop row whose exit price matches no bar field and no convention (buy-and-hold / year-end row stamped at a level the daily panel does not carry) | ES=F 2026-01-02->2026-12-04 gap 42.8 bps |
| BH-NVDA | 1 | non-stop row whose exit price matches no bar field and no convention (buy-and-hold / year-end row stamped at a level the daily panel does not carry) | NVDA 2026-01-02->2026-12-03 gap 60.6 bps |

Every residual row is named in `ledger_unresolved_attribution.json` (`residual_rows`) with symbol, dates, prices, gap and its measured reason.

## Verification of this artifact
- accounting: 8566 rows in = 8452 explained + 114 residual (identity holds)
- the parent's within-25 bps share is recomputed from the same per-trade file for all 54 engines and agrees within 0.02 pp (all agree) - this tool reads the parent's unresolved population, it does not re-select it
- the K*ATR14 stop level reproduces the stamped exit price within 1 bp on >=99% of stop rows for: HEN-TAC-CRY-BBBREAK, HEN-TAC-CRY-MOM12, HRV-COM-1, HRV-FUT-1, KYT-03
- day-shift rejection per intraday engine (entries matching any bar field within +-4 bars): CR-10 57/1450, HERMES-CRYPTO-FUNDING-CARRY 4/429, HERMES-06 1/394, HERMES-05 2/324, HERMES-07 0/135, FU-03 2/54, FU-02 2/22, T-FOREX-04 0/2, T-ETF-01 0/2, T-EQUITY-01 0/2, T-COMMODITY-02 0/1, T-BOND-DURATION 1/1
## Defects filed
- **DEF-1 - engines stamp intraday/session fills; the panel is daily** (2816 rows): the stamped entry/exit prices sit strictly inside the day's [low, high] and equal no O/H/L/C of any bar within +-4 days, and every stamped move is feasible inside the high/low envelope of the bars the hold spans. A daily-bar convention sweep cannot express an intraday fill, which is why these engines could not be identified. _Fix:_ reconcile these engines against an intraday panel (hourly bars), or carry their rows outside the daily-bar reconciliation with this mechanism recorded
- **DEF-2 - stop/target exits are intrabar fills stamped against daily OHLC** (2074 rows): all far-off rows in these engines are stop/target exits and no non-stop row is far off; the fill price lies between the exit bar's low and high but on no OHLC level. The level is reproduced as entry -/+ K*ATR14 for the share shown per engine; the remainder are trailing / close-evaluated stops. _Fix:_ record the stop rule with the row (K, ATR window, trailing flag) so the fill is auditable, or reconcile stop rows against intrabar bars
- **DEF-3 - duplicate engine identity and missing side** (246 rows): KYT-03 repeats HEN-TAC-CRY-BBBREAK's 246 trades (same symbol/dates/prices) with side empty; the ledger counts the same trades twice under two ids and loses the direction on one copy. _Fix:_ drop one id or record the provenance link; populate side on KYT-03
- **DEF-4 - residual rows after the mechanism attribution** (114 rows): rows listed in this artifact's residual_rows, each with its measured reason _Fix:_ triage individually; all 114 are named with symbol/date/price/gap

## Reproduce

```
python tools/ledger_unresolved_attribution.py
```
