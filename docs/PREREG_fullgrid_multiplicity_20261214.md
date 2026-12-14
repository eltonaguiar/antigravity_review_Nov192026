# Pre-registration — Round 12: full-grid multiplicity DSR robustness bound (2026-12-14)

Committed BEFORE any N_full DSR is computed. Paper only, zero capital, no trade recommendation.

## Item taken from the honest backlog
Rounds 8 and 9 both flag the same unrun robustness check in their notes:
"each symbol's parameter set was IS-selected from 44 grid configs before the per-family OOS trial
existed, so the true multiplicity is larger than the N counted here. Counting only the OOS-instance
family makes these DSRs an upper bound on significance; the true values are lower, never higher"
(round 8, equities/7-class sweep) and "each config is IS-selected from 8-12 grid points before the
OOS trial exists, so true multiplicity is larger than N=96 and the true DSR is lower" (round 9, ETF).
Round 10 re-measured all 8 classes at uniform 5 bps/side but kept the same OOS-instance N.
This run quantifies that bound: it re-deflates each of the 8 per-class bests against the FULL grid
multiplicity (every grid config evaluated in the sweep), using the round-10 stored quantities.
Measurement only; no champion changes; no parameter estimated; no OOS tuning.

## Definitions (fixed before computing)
- Population of classes: the 8 classes of round 10 — equities, forex, commodities, futures, bonds,
  mutual_funds, crypto (multi_ohlcv.json) and ETF (etf_daily_20261214.json).
- Construction and stored inputs: identical to round 10 at uniform 5 bps/side
  (`round10_uniform5bps_dsr_20261214.json`): per class the champion's observed OOS annualised
  Sharpe, T = OOS bars, skew, kurt, and the OOS-instance trial-SR std (ddof=1).
- N_full per class = total number of grid configs evaluated by the sweep:
  sum over symbols in the class of sum over families of len(rank_multi.GRID[family])
  (family set = all 6 for the 7 multi_ohlcv classes; close-only 4 = ema_cross, rsi_mr, bollinger,
  momentum for ETF). This counts every config tested at IS selection, including configs rejected
  for active_bars < 25. Expected: 44 configs/symbol for the 7 classes, 28/symbol for ETF.
- Statistic: Bailey/Lopez de Prado Deflated Sharpe, annualisation sqrt(365), identical code path
  to rounds 3/5/8/9/10, with sr0 computed from the class's stored trial-SR std and N = N_full,
  and the champion's stored observed SR, T, skew, kurt unchanged.
  DSR_full = Phi( (obs - sr0_full) * sqrt(T-1) / sqrt(1 - skew*obs + (kurt-1)/4*obs^2) )
  where sr0_full = std * ((1-EULER)*Phi^-1(1 - 1/N_full) + EULER*Phi^-1(1 - 1/(N_full*e))).
- No other change: observed SR, T, moments, champion identity, and trial-SR std are taken from the
  round-10 artifact unchanged. No new trial SR is measured.

## Validation clause
The DSR code path with N set to the round-10 N must reproduce all 8 stored round-10 DSRs to 1e-3
(and stored sr0 to 1e-3) from the stored per-class inputs before any N_full value is accepted.
The N_full counts must equal 44 x n_symbols for the 7 classes and 28 x 24 for ETF; any mismatch
aborts the run and reports the mismatch instead of a verdict.

## Pass rule (bound check; can only confirm or demote)
sr0 is strictly increasing in N, so DSR_full <= DSR_round10 for every class by construction.
Per class: RECORD DSR_full; a class can only be PROVEN if DSR_full >= 0.95 AND N_full >= 12 AND
T >= 100, else NOT_PROVEN.
Overall verdict: ROBUST_NO_CLASS_PROVEN if validation passes and no class reaches DSR_full >= 0.95;
else SEE_PER_CLASS.
Pre-registered expectation: ROBUST_NO_CLASS_PROVEN (all 8 classes already NOT_PROVEN at the
smaller N; the full-grid bound is strictly more conservative and cannot promote).
