# Pre-registration — per-asset-class Deflated Sharpe, one trial family per class
written: 2026-12-14 06:44:00 EST, BEFORE any harvesting or computation
scope: paper only, zero capital, no trade recommendations
round: 8 of the per-class strategy lane

## Why this test
Round 5 deflated the crypto champion against the lane's full accumulated crypto trial family
(263 trials; pooled-only N=106 gave DSR 0.0093). Every non-crypto class still has only
un-deflated best numbers. Round 7's backlog named per-class DSR with one trial family per class
(never pooled) as the cheapest unrun item. This run measures it and can only DEMOTE.

## Families (fixed now, applied mechanically)
Primary source: the discovery sweep stored in `C:/Users/zerou/diag/strategy_lane/multi_results_20261212T193914.json`,
reconstructed deterministically from `multi_ohlcv.json` by importing `rank_multi.py` (GRID, CLASSES,
`run()` logic) with no changes to that script. Each class is its own family; families are NEVER pooled.
- A *trial* is one rank_multi instance: one (symbol, signal-family) pair whose parameter set was
  chosen by maximum IS ann_sharpe (active_bars >= 25) over the rank_multi GRID, then measured once
  on the 30% OOS tail (bars [int(0.7n), n), ~300 bars, per-class cost as in rank_multi.CLASSES).
- Trial SR = the OOS `ann_sharpe` (annualisation sqrt(365)) of that instance.
- Classes covered by the sweep: equities, forex, commodities, futures, bonds, mutual_funds, crypto.
- ETF is NOT in the sweep. Its only accumulated per-class Sharpe artifact is
  `hyp_etf_xs_momentum_20261214.json`: primary OOS sharpe plus 4 disclosed sensitivity OOS sharpes
  (look126, top3, reb10, noskip) = N=5. That is below the N>=12 floor used in round 5, so ETF is
  pre-registered NOT_TESTED (insufficient family); no DSR is computed for ETF.

## Statistic (identical code path to round 5 / round 3)
For each class C:
- observed SR = max OOS ann_sharpe among C's trials (the sweep's OOS champion for that class).
- T = length of that champion's OOS return stream (bars).
- skew, kurt = of that champion's OOS return stream, same moment definitions as round 5
  (mean m, sd = sample std ddof=1, skew = mean((x-m)^3)/sd^3, kurt = mean((x-m)^4)/sd^4).
- N = number of trials in C's family; trial-SR std = sample std (ddof=1) of C's trial SRs.
- sr0 = sqrt(var(trial SRs)) * [(1-g) Z^-1(1-1/N) + g Z^-1(1-1/(N e))], g = Euler-Mascheroni.
- DSR = Phi( (observed - sr0) * sqrt(T-1) / sqrt(1 - skew*observed + (kurt-1)/4 * observed^2) ).

## Pass rule (fixed)
- Per class: PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100. Otherwise NOT_PROVEN.
- A class with N < 12 is NOT_TESTED (insufficient family), never PROVEN.
- Reproduction abort (whole run): re-running rank_multi.run must reproduce the stored artifact's
  per-class n_instances exactly and its top5[0] OOS ann_sharpe within 0.001. Any mismatch =>
  report NOT_TESTED and treat DSRs, if printed, as diagnostics only.
- This test can only DEMOTE. It is not a promotion gate; the standing gate is untouched, so no
  promotion is possible from this run regardless of outcome.

## Explicit limits stated in advance
- IS parameter selection over the rank_multi GRID (44 configs/symbol before per-family selection)
  is an additional multiplicity this OOS-instance family does not count; the DSR here is therefore
  LENIENT (an upper bound on significance) relative to the full search.
- The sweep's top single-symbol instances can have very few active bars (e.g. 16/300); active_bars
  is reported for every champion, and no champion is promoted by this test.
- Portfolio_top5 SR and per-family bests are reported as diagnostics only, with no verdict authority.
- No parameter is re-estimated and no OOS data is used for tuning.
