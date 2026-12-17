# PREREG round 27 — ETF accumulated-trial-family DSR at 10 bps/side

Written 2026-12-17 10:39 EST, BEFORE any computation. This file is not edited after results.

## Item taken from the honest backlog
Rounds 10 and 19 established the cost-sensitivity ladder (5 bps then 10 bps) for all 7
main classes. The ETF class was measured only at 5 bps (rounds 9/10, DSR 0.0102/0.0134).
The 10 bps ETF rung was never run. This is the cheapest unrun item that re-reads
existing data: `yf/*.json` (Yahoo 10y ETF panel) with the established harness at
uniform 10.0 bps/side.

## Fixed definitions (copied unchanged from compute_round10_uniform5bps_dsr.py)
- Data: `yf/*.json` Yahoo 10y daily closes, 24 ETFs.
- 70/30 IS/OOS split, MIN_ACTIVE=25, `rank_multi.GRID` (4 close-only families),
  IS-select per (symbol, family) by IS Sharpe.
- Statistic: Bailey/Lopez de Prado DSR, Euler-Mascheroni sr0, annualisation sqrt(365).
- Cost: uniform 10.0 bps/side in both IS selection and OOS measurement.

## Pass rule (pre-registered)
PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100; else NOT_PROVEN.
No parameter is tuned on OOS data; the champion is chosen by IS Sharpe only.

## Validation clause
The 5 bps ETF DSR (round 10: 0.0102, N=96, T=452, champion SLV momentum (100,))
must be reproduced within 1e-3 before the 10 bps numbers are accepted.

## Pre-registered expectation
NOT_PROVEN (ETF DSR is already 0.0102–0.0134 at 5 bps, far below 0.95;
higher cost reduces DSR for all 7 main classes in round 19).

Paper only, zero capital, no trade recommendation.
