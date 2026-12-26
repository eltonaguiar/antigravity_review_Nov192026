# R11-01 FULL point-in-time equal-weight S&P 500 rebuild - PRE-REGISTRATION (fixed 2026-12-26, BEFORE batch 1)

WHY: R10-02 on a 120-name sample measured a -7.47pp/yr survivorship inflation (CI [-10.69,-4.83], 2020-2026). This rebuilds the same measurement on the FULL membership with a staged, auditable fetch.
DATA: fja05680/sp500 membership snapshots (765 rows) + per-ticker intervals (inputs copied from round10/pit_sample/inputs). Weekly adjusted closes from Yahoo chart, fetched in-page through browse_execute, one small evaluate per symbol, written with files.write.
UNION: all 503 current members + every ticker whose index membership ended on or after 2020-01-02 per the intervals file (151). Total 654.
FETCH ORDER (fixed now): the union sorted alphabetically, in batches of 60, skipping symbols already cached (200 were cached for R10-02). Batch 1 is exactly the 60 listed in batch1.json. Later batches continue the same order. A symbol that returns no data is recorded as NO-DATA and never retried more than once.
COVERAGE RULE (fixes when a verdict is allowed): a verdict is computed only when >= 95% of member-weeks are covered by priced names (member-week = (week, member) pairs for union members with a series). Below that, results.json reports INCOMPLETE with the coverage number and NO delta.
HYPOTHESIS (same as R10-02, on the full set): over 2020-01-06..2026-12-07, annualised weekday EW return of the PIT portfolio minus that of the 503-current EW portfolio is <= -1.0pp/yr. Kill rule (hypothesis rejected): delta >= 0.
METHOD: weekly returns of adjusted closes; PIT_t = EW of union names that are members at t and have a price; survivor_t = EW of the 503 current names; delta series paired, 13-week block bootstrap 2000 resamples; descriptive split membership-timing vs delisting as in R10-02.
LIMITS (pre-stated): reused tickers not detectable; Yahoo drops delisting returns (delta is a LOWER bound); weekly closes; no costs (both legs cost-free).
PROGRAM MULTIPLICITY: 282 + 1 = N=283; Bonferroni two-sided z = 3.7498. This is a benchmark-bias measurement, not a strategy, so the pre-registered test is the sign and the -1.0pp threshold.
MANIFEST: inputs/batches/batch_<k>.json records the symbols attempted, saved, no-data, rows per symbol and SHA-256 of each saved series; inputs/pit_weekly_all.csv appends the saved series.
