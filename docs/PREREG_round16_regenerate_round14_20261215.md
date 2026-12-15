# PREREG Round 16 (2026-12-15) — regenerate the lost round-14 script/artifact and reconcile its table cells

Committed BEFORE any computation. Paper only, zero capital, no trade recommendation.

## Item taken from the honest backlog
Round 15 documented that the round-14 section's named script `compute_round14_accumulated_dsr.py`
and its JSON artifact were never generated on disk, leaving three round-14 table cells
unreproducible ("trial SR mean/std -0.095/0.786", "sr0 1.777", and "OOS SR 2.050" which matches
the original-cost observation rather than the @5bps value the header claims). This run re-runs
that same measurement with the established deterministic harness so the script and artifact
exist again, and reconciles every round-14 table cell against fresh output.

## Fixed definitions (copied unchanged from compute_round10_uniform5bps_dsr.py)
- Panel: `multi_ohlcv.json`, equities (8 symbols x 1000 daily bars), 70/30 IS/OOS split.
- Grid: `rank_multi.GRID` (6 families, full parameter grid), `MIN_ACTIVE = 25` IS active bars.
- Family: one trial per (symbol, best-IS family config) -> N=48 instances; champion = best
  OOS Sharpe among the 48; DSR = Bailey/Lopez de Prado with Euler-Mascheroni sr0 formula.
- Costs: 2.5 bps/side (equities class convention), 5.0 bps/side (uniform convention), and
  10.0 bps/side (cost-ladder rung, secondary).
- No parameter is estimated or changed; no OOS tuning; same code path as rounds 8/10.

## Hypothesis (pre-registered before running)
1. At 2.5 bps the recomputation reproduces the round-8 stored equities numbers (DSR 0.7593, obs 2.05).
2. At 5.0 bps it reproduces the round-10 stored numbers (DSR 0.7026, N=48, T=300, sr0 1.7739,
   trial mean -0.1115, trial std 0.7847, champion SPY trend_pullback 20/50/50, active 16, obs 1.972).
3. Therefore the round-14 cells "-0.095 / 0.786" and "1.777" are transcription defects, and
   "OOS SR 2.050" is the original-cost observation, not the @5bps one.
4. At 10.0 bps the DSR falls below the 0.95 bar (expected NOT_PROVEN).

## Pass rule
- Validation: |recomputed - stored| <= 1e-4 for DSR, sr0, trial mean, trial std, obs at each of
  2.5 and 5.0 bps; N, T, champion symbol/family/params/active bars exact.
- Reconciliation: each round-14 table cell classified MATCH (within 1e-4 of a fresh value) or
  DEFECT (correct fresh value recorded next to the defective one; the defective value is never
  silently overwritten in the historical section).
- Promotion rule (unchanged): PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100.
- Secondary 10 bps rung has no promotion authority beyond that same rule; expected NOT_PROVEN.

## What this round does NOT do
- No new data, no new hypothesis, no parameter search, no OOS tuning.
- The FUTURES live-ledger item remains blocked (no newer intrabar data).
