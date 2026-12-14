# Pre-registration — Round 11: consolidated dataset-dependence write-up (2026-12-14)

Committed BEFORE any descriptor is computed. Paper only, zero capital, no trade recommendation.

## Item taken from the honest backlog
Round 10 backlog item 1, the last remaining non-live item: one consolidated write-up stating that the
20/50 vs 20/50/100 config choice is dataset-dependent (round 6 within-panel PROVEN vs round 7
cross-dataset NOT_PROVEN). This is a write-up plus a small descriptive data check. No new hypothesis
is tested, no strategy is re-specified, no parameter is estimated, nothing is promoted.

## Claim being consolidated (must appear in one place, unchanged in substance)
- Round 6: on the 1000-bar 8-name 2026 crypto panel, at the equal-weight portfolio definition, the
  standing gate passed for 20/50 vs 20/50/100 (relative claim only) -> PROVEN.
- Round 7: the same gate at the same definition on the independent Yahoo 5y crypto panel failed
  conditions 2 and 3 -> NOT_PROVEN. The round-6 promotion does not replicate cross-dataset.
- Round 5: full-family DSR 0.0093 at N=106 (0.0000 at N=263) is the binding verdict on whether the
  family contains an edge; neither round 6 nor round 7 changes it.

## Pre-registered descriptive descriptors (no verdict authority, no pass/fail gate)
- D1: first/last date and bar count of the 1000-bar crypto panel used in round 6 (multi_ohlcv.json,
  `crypto`), and of its 299-bar OOS window (last 299 bars).
- D2: first/last date and bar count of the round-7 Yahoo 5y panel (yf2/*.json, BTC-USD timestamps)
  and of its 548-bar OOS window (last 548 bars).
- D3: fraction of the round-6 OOS trading dates that fall inside the round-7 OOS date window. This
  states whether the two panels differ in period, in data source, or both.
- D4: per-symbol Pearson correlation of daily close-to-close returns between the two sources over
  the overlapping dates (descriptive only; a data-source-vs-period check, not a strategy test).
- D5: restatement table of the stored round-6 and round-7 gate numbers, read from
  `round6_gate_portfolio_20261214.json` and `round7_gate_yahoo5y_20261214.json`.

## Verification clause
Every restated number in D5 must match the stored JSON artifacts to 1e-3 (and the log text). If any
does not, the discrepancy is reported and the write-up stops short of consolidating that number.

## Pass rule for the write-up itself
Complete only if the single section: (1) states both round-6 and round-7 verdicts and their scope
limits, (2) states explicitly that neither supersedes the other and that the config choice is
dataset-dependent, (3) states round 5's DSR as the binding edge verdict, (4) changes no verdict, no
champion, and makes no trade recommendation. No new claim outside D1-D5 is permitted.
