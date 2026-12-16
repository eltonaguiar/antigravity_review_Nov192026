# PREREG round 20 - record reconciliation of the round-18 mutual_funds DSR entry

Written 2026-12-16 05:38:00 EST, BEFORE any computation. This file is not edited after results.

## Item taken from the honest backlog
Round 19 backlog item 3: "Round-18 mutual_funds N=8 vs round-8/10/19 N=48 record discrepancy
should be reconciled like round 15 did for round 14." Round 18's commit (8d77e1b) touched ONLY
`docs/ROUND_PROGRESS_LOG_2026-12.md` - it named a prereg (`docs/PREREG_round18_mutualfunds_dsr_20261215.md`)
and a sweep computation that were never committed, and it reported mutual_funds N=8, DSR 0.0000,
champion VWIGX trend_pullback 20/50/50, OOS SR 0.9450, trial mean -0.5056, std 0.9407, sr0 1.3725.
Rounds 8, 10 and 19 all give N=48 for the same class and panel (champion VWELX trend_pullback
10/50/50). This round does NO new hypothesis and no re-tuning: it re-measures the mutual_funds family
with the established harness and checks which reading the round-18 cells can possibly come from.

## Fixed definitions (copied unchanged from compute_round19_10bps_ladder.py / round 10)
- Data: `C:/Users/zerou/diag/strategy_lane/multi_ohlcv.json`, mutual_funds = 8 symbols x 1000 daily bars
  (VTSAX VFIAX VWELX PRGFX DODGX VGTSX VBTLX VWIGX).
- 70/30 split, MIN_ACTIVE=25, `rank_multi.GRID` (6 families, 50 configs), family = one (symbol, family)
  instance per class. Cost 5.0 bps/side in IS selection and OOS measurement (uniform convention).
- Statistic: Bailey/Lopez de Prado DSR, Euler-Mascheroni sr0, annualisation sqrt(365), same code path
  as rounds 3/5/8/10/13/19.

## Checks (pre-registered)
1. VALIDATION: re-running the established harness at 5 bps must reproduce round-10 mutual_funds
   DSR 0.0812 within 1e-4, N=48, T=300, champion VWELX trend_pullback 10/50/50, obs 2.168,
   trial mean -0.2667, std 1.1211, sr0 2.5344. If not, abort as INVALID.
2. CANDIDATE N=8 READINGS: for each of
   (H1) one trial per symbol = best across all 6 families per symbol (8 trials), and
   (H2) trend_pullback family only = best config in trend_pullback per symbol (8 trials),
   compute champion identity, OOS SR, trial mean/std, sr0, DSR and compare against the round-18
   cells (champion VWIGX trend_pullback 20/50/50, OOS 0.9450, mean -0.5056, std 0.9407, sr0 1.3725,
   DSR 0.0, N=8, T=300) at stated rounding.
3. COMMIT AUDIT: confirm 8d77e1b changed only the progress log; confirm no round-18 prereg,
   script or artifact exists in the repo history or on disk.
4. Cell classification: every round-18 numeric cell is marked MATCH (reproduced under a named
   reading) or DEFECT (cannot be reproduced from the panel under either candidate reading).
   No cell is silently edited; the hard numbers are reported as measured.

## Pass rule / verdict mapping (pre-registered)
- Validation passes => the authoritative mutual_funds number is the round-10/19 one (DSR 0.0812
  at 5 bps, N=48, NOT_PROVEN).
- If either N=8 reading reproduces the round-18 cells, round 18 is recorded as "different family
  definition, non-standard" (still NOT_PROVEN on the standard family).
- If neither reproduces, the round-18 numeric cells are recorded as an unreproducible record defect.
- Pre-registered expectation: validation passes; neither H1 nor H2 reproduces the round-18 champion
  (VWIGX 20/50/50 @ 0.9450); round 18 is a record defect; verdict unchanged NOT_PROVEN.

Paper only, zero capital, no trade recommendation.
