# Pre-registration - Round 28: independent recompute of the ETF trial-family moments (record reconciliation)

Date: 2026-12-17 (EST). Paper only, zero capital, no trade recommendation.

## Item from the honest backlog
The last report (round 27) completed the 5/10 bps cost ladder for all 8 classes. While
reading the record I found a contradiction in the ETF 5 bps row that no round has
reconciled:
- round 10 artifact: N=96, trial_sr_std=0.9025, sr0=2.2708, DSR=0.0129
- round 27 "5 bps validation" table: N=96, trial_std=0.8783, sr0=2.2655, DSR=0.0129
- round 26 artifact (accumulated, N=115): trial_std=0.8783, sr0=2.2655, DSR=0.0134

Two records claim the SAME N=96 but different family std / sr0. At most one can be
right. sr0 depends on N, so the N=115 record cannot legitimately share sr0 with an
N=96 record either. This is the cheapest unrun item: re-read existing data with the
established harness and adjudicate the record. No new parameter is selected.

## Hypothesis (pre-registered)
Recomputing the ETF discovery sweep at 5.0 bps/side with the same harness reproduces
the round-10 stored values (N=96, trial_sr_std=0.9025, sr0=2.2708, DSR=0.0129) to
rounding, and the round-27/26 table cells (0.8783 / 2.2655) are transcription values
that do not correspond to the N=96 sweep.

## Pass rule (standing, unchanged)
PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100; else NOT_PROVEN. This is a
multiplicity correction and can only DEMOTE; it is not a promotion gate.

## Fixed definitions (identical machinery to rounds 9/10/27)
- Data: etf_daily_20261214.json (24 ETFs, close-only families ema_cross/rsi_mr/bollinger/momentum)
- rank_multi.GRID discovery sweep, IS-select per (symbol,family) by IS Sharpe, 70/30 split, MIN_ACTIVE=25
- Uniform 5.0 bps/side in both IS selection and OOS measurement
- Statistic: Bailey/Lopez de Prado DSR, Euler-Mascheroni sr0, annualisation sqrt(365)

## Validation / adjudication (abort to NOT_TESTED on failure)
1. N must be 96.
2. Recomputed trial_sr_std and sr0 are compared against BOTH stored records
   (round 10: 0.9025 / 2.2708; round 27 table: 0.8783 / 2.2655). Whichever is within
   tolerance is declared the correct record and the other is flagged as a defect.
3. Recomputed DSR must equal 0.0129 to 1e-3 (both records agree on this).

## Pre-registered expectation
NOT_PROVEN (DSR ~0.0129 << 0.95), and the round-10 artifact is the faithful record
while the round-27/26 family-std/sr0 cells are transcribed (defect), reported as such
if the numbers say otherwise.
