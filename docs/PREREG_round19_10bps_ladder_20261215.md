# PREREG round 19 - 10 bps/side secondary ladder rung, all 7 classes (cost sensitivity)

Written 2026-12-15 23:15:09 EST, BEFORE any computation. This file is not edited after results.

## Item taken from the honest backlog
The 10 bps/side rung of the cost ladder was only run for equities (round 16). No class has been
checked at 10 bps under the accumulated-trial-family DSR harness. This is the cheapest unrun
robustness item on the existing panel: it re-reads `multi_ohlcv.json` at a harsher cost and asks
whether any class's verdict changes. (The FUTURES live-ledger item still needs live data; the
Yahoo 5y crypto panel used in round 7 is no longer on disk.)

## Fixed definitions (copied unchanged from compute_round16_regenerate_round14.py / round 10)
- Data: `C:/Users/zerou/diag/strategy_lane/multi_ohlcv.json`, 7 classes x 8 symbols x 1000 daily bars.
- Split 70/30 IS/OOS, MIN_ACTIVE=25, `rank_multi.GRID` (6 families, 50 configs), one trial family
  per class, never pooled across classes.
- Statistic: Bailey/Lopez de Prado DSR with the Euler-Mascheroni sr0 formula, annualisation sqrt(365).
- Costs: 5.0 bps/side (validation rung) and 10.0 bps/side (the measured rung), applied identically
  in IS selection and OOS measurement.

## Pass rule (pre-registered)
Per class PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100 at 10 bps/side; otherwise NOT_PROVEN.
No parameter is tuned on OOS data; the champion is chosen by IS Sharpe only.

## Validation clause
Before the 10 bps numbers are accepted, the 5 bps sweep must reproduce the stored round-10 DSR for
every class within 1e-4 (equities 0.7026, forex 0.0, commodities 0.2094, futures 0.0, bonds 0.0,
mutual_funds 0.0812, crypto 0.0057). If any class fails validation, its 10 bps number is reported
as INVALID rather than as a verdict.

## Pre-registered expectation
NOT_PROVEN for all 7 classes (every class is already far below 0.95 at 5 bps, and cost only rises).

Paper only, zero capital, no trade recommendation.
