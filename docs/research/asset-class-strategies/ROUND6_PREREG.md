# ROUND 6 PRE-REGISTRATION (fixed 2026-12-14, BEFORE any round-6 run)

Source: reviews/BLOCKERS_NEO.md (neo-unblocked data). Same amendments as ROUND3/4/5_PREREG.md (deciding benchmark with costs, T-bill cash from data_fred\DTB3.csv lagged one business day, expanding folds,
21-day embargo, causality + cash + cost unit tests, block bootstrap >= 2000, report z = Sharpe-diff / bootstrap SE).
PROGRAM MULTIPLICITY: 242 (rounds 1-5) + 16 new = N=258; Bonferroni two-sided z = 3.7270 (per-trial alpha 0.0001938, recomputed).
LABELS (clarified 2026-12-14, see PROMOTED_DEFINITION.md): PASS = protocol bar AND z >= 3.727; protocol-bar-only = CANDIDATE-EXPLORATORY; neither is 'promotion' in the audit team's pipeline. Nothing here is submitted to that pipeline
(no pod, no hypothesis registered there, no forward observations); it stays a research label.

## R6-01 VIX FUTURES TERM STRUCTURE / ROLL YIELD (6 trials) - the first test on a REAL term structure
Data (fetch through BrowserOS neo from a www.cboe.com tab; non-expiry dates 403 so compute the expiry calendar; one CSV per expiry): https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_<YYYY-MM-DD>.csv, 2013-2026
(~170 expiries); spot VIX = data_fred\VIXCLS.csv; cash = DTB3. Cache under data_cboe\ with SHA-256 and the list of expiries that failed. Build a daily M1..M4 curve (days to expiry known from the expiry date), constant-maturity splice with explicit roll rule
(roll at M1 expiry; no look-ahead: day t signal uses settle at t-1; trade at settle t, i.e. one-day lag; contract settle prices are the executable proxy).
Strategies (long-only exposure to the SHORT-vol carry is the classic one; also the long side as a hedge test): V1 short M1 when (M2-M1)/M1 > 0 else T-bill; V2 short M1 when M1 > spot VIX (contango vs spot) else T-bill; V3 same as V2 with a position cap 50% notional;
V4 short M1 when contango AND VIX < its 252-day median; V5 always short M1 (reference, full tail); V6 long M1 when backwardation (M2-M1)/M1 < -0.03 else T-bill. Cost 1 tick-equivalent: 0.05 vol points per side on M1 (also 2x); margin ignored but report max drawdown and WORST DAY.
Benchmark: T-bill (a vol-carry strategy has no equal-weight analogue) AND SPY buy-and-hold; decide on EXCESS-OVER-CASH Sharpe with CI and z; additionally require maxDD <= 50% (a short-vol strategy that survives only by luck must show its tail: report Feb-2018 and Mar-2020 separately, and the share of total PnL from the best 10 days).
Kill rules (fire when WORSE): excess Sharpe < 0.5, OR CI lower bound <= 0, OR worst single day < -30%, OR maxDD > 50%, OR 2x-cost Sharpe < half of 1x, OR positive in < 3/5 folds. Report the opposite sign only as sensitivity.

## R6-02 COT MANAGED-MONEY (disaggregated) ON ETFS (4 trials) - repeats KF-2026-027 with the better data
Data: Socrata dataset 72hh-3qpy 'Disaggregated - Futures Only' (columns m_money_positions_long_all / short_all, open_interest_all; history from 2006-06-13); query via the SAME in-page route or plain HTTPS (plain HTTPS to publicreporting.cftc.gov worked 2026-12-14);
cache JSON with SHA-256. Timing: Tuesday position usable the next Monday (publication lag unit test). ETF mapping as KF-2026-027 (GLD SLV USO UNG CPER DBA FXE FXY SPY QQQ; data_ohlcv\*). 
Variants: M1 contrarian when managed-money net/OI is in the bottom quintile of its trailing 156 weeks (long) and top quintile (flat); M2 same with 52 weeks; M3 trend on 4-week change in net/OI; M4 M1 AND commercial-hedger tilt not extreme. Benchmark: monthly-rebalanced EW of the same ETFs with 5bp costs; kill rules as ROUND5 OBJ-S (z), folds >= 3/5, 2x cost.

## R6-03 MUTUAL-FUND RANK PERSISTENCE (6 trials) - the cheapest of the five proposed tests (reviews/MUTUAL_FUNDS_COMPARISON.md); data_funds\*.csv (81 US mutual funds, Yahoo adjusted-close NAV, 1993+, fetched via neo)
SURVIVORSHIP CAVEAT BY DESIGN: only funds that still exist are present, which inflates persistence. THEREFORE a NULL is informative and a POSITIVE is NOT evidence (label it SURVIVORSHIP-BIASED even if it clears the bar; never PASS).
Monthly rebalance: rank funds on trailing return or trailing Sharpe over L in {12, 36} months (skip the most recent month); hold the top quintile EW for 1 month; variants: {return, Sharpe} x L{12,36} + {return} x L{6} + {Sharpe} x L{6} = 6 trials. 
Also report the rank information coefficient (Spearman of past rank vs next-month return) with its t-stat and the top-minus-bottom spread. Benchmark that decides: EW of ALL funds in the universe, monthly-rebalanced, same fee treatment (adjusted-close is net of expense ratios already; no loads modelled - state it).
Kill: top-quintile net Sharpe minus EW Sharpe < 0.10 OR CI lower bound <= 0 OR < 3/5 folds. Report fund-level data quality (funds with < 5 years dropped; style/category mix; family concentration).

## R6-04 NOT A TRIAL: S&P 500 point-in-time FEASIBILITY AUDIT. Data: fja05680/sp500 raw CSVs (membership snapshots 1996-2026; changes file 2019+, 125 rows, verified by coordinator). For every ticker REMOVED from the index since 1996 count how many have Yahoo daily data (neo in-page fetch, <= 400 tickers, stop on 429);
report the coverage %, and say whether a survivorship-corrected equal-weight S&P 500 can be built. Do NOT run any strategy on it in this round.

## Deliverables per agent in its own folder (round6_vix\, round6_cot\, round6_funds\, round6_pit\ under asset-class-strategies): HYPOTHESES.md (copy the rows above verbatim BEFORE running), run.py (--offline), test_causality.py, results.json, RESULT.md (<=60 lines). Quote real output. No git. No edits to rounds 1-5.
