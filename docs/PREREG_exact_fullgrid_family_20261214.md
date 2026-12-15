# Pre-registration — Round 13: exact full-grid OOS trial family DSR (2026-12-14)

Committed BEFORE any full-grid OOS Sharpe is measured. Paper only, zero capital, no trade recommendation.

## Item taken from the honest backlog
Round 12 (full-grid multiplicity bound) explicitly leaves one check unrun in its notes:
"Re-measuring every grid config's OOS would be the exact full-grid family, but that would turn a
1-minute bound check into a full sweep and would mix IS-selected and non-selected configs; the
pre-registered bound is the conservative reading because N only rises and std is held at the
measured value." This run performs that exact measurement instead of a bound: for every class it
evaluates the OOS Sharpe of EVERY grid config (not only the IS-selected per-family winners),
computes the trial-SR dispersion over that full set, and re-deflates the round-10 champion against
it at N = number of grid configs. No new data, no parameter change, no OOS tuning: the same grid,
same symbols, same 70/30 split, same uniform 5 bps/side convention as round 10.

Unlike round 12 this is NOT one-directional: the full-grid dispersion can be smaller or larger than
the winner-only dispersion, so a class could in principle move up or down. Pre-registered expectation
is still NOT_PROVEN for every class (the winner-only std at 5 bps was already far below what the
0.95 bar needs at these N).

## Definitions (fixed before computing)
- Classes and symbols: the 8 classes of round 10. Seven multi_ohlcv classes use
  rank_multi.load_data() symbol lists and rank_multi.CLASSES; ETF uses etf_daily_20261214.json
  aligned to SPY dates exactly as compute_round10_uniform5bps_dsr.py (close-only families).
- Cost convention: uniform 5.0 bps/side in both IS selection and OOS measurement (round-10
  convention).
- Full grid per class: every (symbol, family, params) with params in rank_multi.GRID[family];
  all 6 families for the 7 multi_ohlcv classes (44 configs/symbol), close-only 4 families
  (ema_cross, rsi_mr, bollinger, momentum) for ETF (28 configs/symbol). IS_FRAC = 0.70, so
  cut = int(len(c) * 0.70); OOS = c[cut:], pos[cut:].
- For each full-grid config: position series via rank_multi.make_pos, OOS return stream via
  discover.backtest(c[cut:], pos[cut:], cost_bps=5.0), OOS stats via discover.stats.
- Measurable set M_class: full-grid configs whose OOS ann_sharpe is finite AND whose OOS
  active_bars >= 25. Configs with OOS active_bars < 25 are non-measurable: they are still COUNTED
  in N_exact (charged as trials, same as round 12's N_full) but excluded from the std.
- N_exact = total configs in the full grid = 44 * n_symbols (7 classes) / 28 * n_symbols (ETF),
  identical to round 12's N_full.
- std_exact = sample standard deviation (ddof=1) of OOS ann_sharpe over M_class.
- Champion inputs unchanged from the round-10 artifact: observed OOS annualised Sharpe, T = OOS
  bars, skew, kurt (the round-10 champion is the IS-selected per-family winner with the highest
  OOS Sharpe; identity is not re-chosen here).
- Statistic: Bailey/Lopez de Prado DSR, annualisation sqrt(365), identical code path to rounds
  3/5/8/9/10/12:
  DSR_exact = Phi( (obs - sr0_exact) * sqrt(T-1) / sqrt(1 - skew*obs + (kurt-1)/4*obs^2) )
  sr0_exact = std_exact * ((1-EULER)*Phi^-1(1 - 1/N_exact) + EULER*Phi^-1(1 - 1/(N_exact*e))).

## Validation clause (any failure aborts and reports NOT_TESTED)
1. The round-10 code path with the stored N and stored trial-SR std must reproduce all 8 stored
   round-10 DSRs and sr0 to 1e-3.
2. Re-running the round-10 IS-selected sweep at uniform 5 bps/side in this script must reproduce,
   for all 8 classes: stored n_trials, stored trial_sr_std to 1e-3, champion symbol/family/params,
   observed OOS Sharpe to 1e-3. (This confirms the full-grid sweep is the same harness.)
3. Full-grid config counts must equal 44 * n_symbols (7 classes) and 28 * n_symbols (ETF).
4. Abort if any class has |M_class| < 12 or T < 100 or more than 50% of its configs non-measurable
   (report the counts rather than a verdict if so).

## Pass rule
Per class: PROVEN only if DSR_exact >= 0.95 AND N_exact >= 12 AND T >= 100, else NOT_PROVEN.
Overall verdict: FULLGRID_EXACT_NO_CLASS_PROVEN if validation passes and no class is PROVEN;
FULLGRID_EXACT_SEE_PER_CLASS if validation passes and at least one class is PROVEN (in which case
any PROVEN class is a candidate only and still requires the standing promotion gate: OOS beats base,
both disjoint halves better, 5000-draw bootstrap 95% CI of the mean difference excluding zero,
n_OOS >= 100); NOT_TESTED if validation fails.
Pre-registered expectation: FULLGRID_EXACT_NO_CLASS_PROVEN.
