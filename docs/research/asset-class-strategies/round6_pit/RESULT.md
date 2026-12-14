# R6-04 RESULT: S&P 500 point-in-time feasibility audit (NOT a trial, no strategy run)
Data: fja05680/sp500 "Historical Components & Changes (Updated).csv" (2720 snapshots 1996-01-02..2026-08-18), SHA-256 in results.json
(36326709D46D...0B0D54); raw files + hashes in raw/. Plain HTTPS to GitHub worked (no tab needed). Yahoo fetched in-page from a
finance.yahoo.com tab I opened and closed; 1 req/s; no 429; per-symbol responses in yahoo_cache.json.

Universe: 1209 tickers ever present; 503 current; 706 REMOVED. Tested 399 of 706 (proportional stratified sample, 1 failed/skipped to cap 400).
Definitions: ANY = >=1 daily row. USABLE = history starts <= first membership+60d AND ends >= removal-60d (rejects recycled
symbols: Yahoo serves a different/current company under a reused ticker, e.g. AAL). LOOSE = >=250 rows overlapping membership.

Coverage of removed tickers (sample rates)
 decade removed(n) tested ANY   USABLE LOOSE
 1996-2004  232   131  27.5%  4.6%  5.3%
 2005-2012  179   101  30.7% 10.9% 12.9%
 2013-2019  154    87  33.3% 20.7% 20.7%
 2020-2026  141    80  53.8% 51.3% 51.3%
 OVERALL    706   399  34.8% 19.0% 19.8%
Yahoo returned "No data found" (404) for 237/405 queried symbols. Dash variants tried for dotted tickers (1 extra attempt).
Pre-rename / post-merger tickers: the CSVs carry no rename map, so none recovered beyond the dash variant.

Membership-weighted coverage (share of index members with USABLE data at year-end; untested removed names get their stratum rate;
current members assumed 100% covered - an assumption, not measured)
 1996 40% | 2000 51% | 2004 56% | 2008 64% | 2012 72% | 2016 80% | 2019 88% | 2020 90% | 2022 94% | 2024 97% | 2026 100%
(full yearly table in results.json). In 1996, 334 of 488 members were later removed.

Estimated bias if only covered members were used: the missing members are the ones that left the index, i.e. acquired, bankrupt
or shrunk names. Dropping them keeps only survivors, which is the survivorship bias we want to remove. In 1996 ~60% of the
index, 2008 ~36%, 2016 ~20% would be silently absent. Magnitude of the return bias was NOT computed (no strategy/returns run);
it is directionally upward for the EW benchmark and worst early.

VERDICT: a survivorship-corrected EW S&P 500 is NOT feasible from free Yahoo data for the full 1996-2026 span.
 1996-2004: not feasible (USABLE removed 4.6%; index coverage 40-56%).
 2005-2012: not feasible (10.9%; index coverage 57-72%).
 2013-2019: marginal/not recommended (20.7%; index coverage 73-88%; still a ~12-27% hole of exactly the delisted names).
 2020-2026: feasible-with-caveat (51% of removed names; index coverage 90-100%); best for 2023+ (>=95%), but it still misses
 acquired/delisted names with no Yahoo history, and the coverage figure for current members is assumed.
What it would miss: acquired-for-cash/stock names (no terminal price), bankruptcies (Q-suffixed tickers), recycled symbols
(false positives eliminated by the USABLE test), and renamed tickers with no mapping. Membership dates themselves are available,
so the missing piece is delisted PRICES (needs CRSP/Norgate/Sharadar-type data), not membership.
Sample caveat: 399/706 removed tested; stratum rates carry sampling error (+/- ~5-9 pts at 80-130 per stratum).
Blockers: none for the audit. Files: HYPOTHESES.md, run.py (--offline reuses yahoo_cache.json), results.json, yahoo_cache.json, raw/.
test_causality.py not written (no strategy; N/A).
