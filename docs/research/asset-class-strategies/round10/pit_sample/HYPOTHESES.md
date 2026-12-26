# R10-02 Bounded point-in-time survivorship delta, 2020-2026 - PRE-REGISTRATION (fixed 2026-12-26, BEFORE fetching prices or running)

WHY: R6-04 said a survivorship-corrected S&P 500 is feasible with caveats for 2020-2026 but "do NOT run any strategy on it in this round"; R10-01 showed the survivor edge does not shrink after 2020 (H rejected). This is the bounded bite: measure the PIT-vs-survivor return delta on the feasible window, on a sample small enough to fetch in one turn.
DATA: fja05680/sp500 public membership snapshots (765 dated rows 1996-2026, and per-ticker start/end intervals), cached in C:\Users\zerou\diag\pit (SHA-256 recorded in results.json). Weekly adjusted closes from Yahoo spark endpoint via in-page fetch from finance.yahoo.com.
UNIVERSE: current members = 503 at 2026-08-18 (latest snapshot with a full list); removed since 2020-01-02 = 143 (from the intervals file). SAMPLE: 120 of the 503 current members, drawn by numpy default_rng(20261226) choice, sorted (fixed now). All 143 removed names are attempted.
HYPOTHESIS: over 2020-01-02..2026-12-11, annualised weekly return of the PIT-sample portfolio minus that of the survivor-sample portfolio (120 names held always) is <= -1.0 percentage point per year (i.e. the survivor benchmark is inflated by at least 1pp/yr).
PORTFOLIOS (weekly, close-to-close, no costs, equal weight):
  survivor_t = EW of the 120 sample names (always).
  pit_t = EW of ({sample names that are members at t} union {removed names that are members at t and have prices}).
  delta series = pit_t - survivor_t, weekly; annualised mean = mean x 52; paired block bootstrap (13-week blocks, 2000 resamples) for the CI of the annualised mean.
KILL RULE (fires when the hypothesis is REJECTED, i.e. results say there is no inflation): annualised delta >= 0.
GUARDS: if fewer than 20 removed names have >= 100 weekly prices, report INSUFFICIENT instead of a verdict. Duplicate-name check: any removed ticker that is still in the current list is dropped. Ticker dots mapped to dashes for Yahoo (BF.B -> BF-B); if a symbol is reused by another company after 2020 the price series is wrong - state it as a limitation (the intervals file cannot tell us this).
PROGRAM MULTIPLICITY: 281 + 1 = N=282; Bonferroni two-sided z = 3.7493. This is a measurement of a known bias direction, not a new strategy, so the z bar is reported but the pre-registered test is the sign and the -1.0pp threshold above.
LIMITS stated in advance: 120-of-503 sample (sampling error on the level, small on the paired delta), weekly closes, no delisting-return recovery (Yahoo drops on delisting), so the delta is a LOWER bound on the true inflation.
