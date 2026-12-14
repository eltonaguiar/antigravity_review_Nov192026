# Pre-registration — Round 10: uniform 5 bps/side robustness re-check of all 8 per-class DSRs

Written 2026-12-14 12:49:00 EST, committed before any computation.

Paper only, zero capital, no trade recommendations. Measurement only: no parameter is re-estimated
after the fact, nothing is tuned on OOS data, no champion is changed.

## Item taken from the honest backlog
Round 9 backlog item 2 (a robustness check flagged by the last report): the per-class DSRs in
rounds 8 and 9 were measured under light class-specific cost conventions (equities 2.5, forex 0.5,
commodities 1.5, futures 1.0, bonds 1.5, mutual funds 0.0, crypto 6.0, ETF 6.0 bps/side). Re-run
every per-class family under one uniform 5 bps/side cost and confirm the NO_CLASS_PROVEN verdict
is not an artifact of those lighter conventions. Expected direction: lower SRs for 6 classes,
slightly higher for crypto and ETF (6 -> 5 bps).

## Hypothesis
H0 (being tested): the NO_CLASS_PROVEN conclusion from rounds 8-9 is a cost-convention artifact,
i.e. at least one class reaches DSR >= 0.95 when all classes are charged the same 5 bps/side.
Pre-registered expectation: H0 is false — every class stays NOT_PROVEN at 5 bps/side.

## Data (unchanged from rounds 8-9, no new data)
- Seven classes: `multi_ohlcv.json` (equities 8 symbols, forex 5, commodities 6, futures 6,
  bonds 4, mutual_funds 8, crypto 8; 1000 daily bars each), same 70/30 split as round 8.
- ETF: `etf_daily_20261214.json` (24 US ETFs, 1506 close-only daily bars, 70/30 split at 1054),
  same as round 9.

## Method (identical construction to rounds 8-9, cost overridden)
- Families reconstructed deterministically: for each class, each symbol, each `rank_multi.GRID`
  family (7 classes: all 6 families; ETF: the 4 close-only families), IS = first 70% of bars,
  select params by max IS ann_sharpe with IS active_bars >= 25, then measure OOS ONCE with
  `discover.backtest` (next-bar execution) and `discover.stats` (annualisation sqrt(365)).
- Cost: `rank_multi.CLASSES[cls]['cost_bps_side']` overridden to 5.0 for every class, in BOTH the
  IS selection pass and the OOS measurement (cost affects IS selection, so the sweep is re-run;
  no stored trials are reused). ETF cost 6.0 -> 5.0; other classes as listed above.
- Statistic: observed SR = max OOS ann_sharpe in the class family; T = OOS bars of that champion;
  skew/kurt from that champion's OOS stream; sr0 from the family trial-SR std (ddof=1) and N;
  Bailey/Lopez de Prado DSR, identical code path to rounds 8-9.
- One trial family per class, never pooled across classes.

## Validation clause (must pass before any 5 bps number is accepted)
The same script with `cost_override=None` must reproduce the stored round-8 per-class results
(N, trial std, sr0, observed SR, skew, kurt, DSR for the 7 classes; tolerance 1e-3 on DSR and SR)
and the stored round-9 ETF results (N=96, obs 1.826, sr0 2.287, DSR 0.0102). If reproduction
fails, the run is NOT_TESTED and reports the mismatch.

## Pass rule
Per class (same as rounds 8-9): PROVEN at 5 bps/side only if DSR >= 0.95 AND N >= 12 AND T >= 100;
otherwise NOT_PROVEN; N < 12 => NOT_TESTED.
Overall robustness verdict: ROBUST_NO_CLASS_PROVEN if reproduction passes and no class is PROVEN;
SEE_PER_CLASS if any class is PROVEN (report it explicitly, verify per the standing promotion
rules before any promotion claim — this test can only demote, it is not a promotion gate).

## Reported diagnostics (no verdict authority)
- Per-class table: N, trial SR mean/std/max, observed SR, sr0, DSR at 5 bps vs stored DSR,
  champion symbol/family, whether the champion identity changed, T.
- Secondary: ETF DSR with the 19 prior ETF hypothesis trials appended (round-9 diagnostic).
