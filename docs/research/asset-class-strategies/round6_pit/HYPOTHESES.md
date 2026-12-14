# HYPOTHESES (pre-measurement)

Source: ROUND6_PREREG.md R6-04 (verbatim):
"NOT A TRIAL: S&P 500 point-in-time FEASIBILITY AUDIT. Data: fja05680/sp500 raw CSVs (membership snapshots 1996-2026; changes file 2019+, 125 rows, verified by coordinator). For every ticker REMOVED from the index since 1996 count how many have Yahoo daily data (neo in-page fetch, <= 400 tickers, stop on 429); report the coverage %, and say whether a survivorship-corrected equal-weight S&P 500 can be built. Do NOT run any strategy on it in this round."

What will be measured (before measuring):
1. Removed set = tickers in any snapshot of the "(Updated)" membership file but absent from the last snapshot; removal date = first snapshot date after last presence.
2. Sample <=400 removed tickers, proportional stratified by removal decade (1996-2004, 2005-2012, 2013-2019, 2020-2026); fetch Yahoo chart v8 daily from inside a finance.yahoo.com tab, ~1 req/s, stop on HTTP 429.
3. Two coverage definitions: ANY (>=1 row) and USABLE (first row <= first membership date + 60d AND last row >= removal date - 60d; guards against ticker reuse, where Yahoo returns a different/current company under a recycled symbol). Also USABLE-LOOSE (>=250 rows overlapping membership window).
4. Dotted tickers also tried as dash variant (max 2 attempts per symbol). No rename map exists in the CSVs, so renamed/merged names are not recovered except through that variant.
5. Membership-weighted coverage per date: tested tickers use their actual flag, untested removed tickers use their stratum rate, current members assumed covered (assumption, flagged). Report by year.
6. Bias estimate: only qualitative/bounded (share of membership uncovered per year); no strategy run, no return bias computed.
Hypothesis: coverage of removed names is poor (<50%) and falls with age; EW benchmark feasible only for recent years.
