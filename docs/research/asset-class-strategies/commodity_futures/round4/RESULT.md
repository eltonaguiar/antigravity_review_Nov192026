# R4-04 RESULT: NO-IMPROVEMENT (confirmatory commodity low-vol)
Pre-reg: HYPOTHESES.md / ROUND4_PREREG.md (binding, no post-hoc change). N=6 variants, program N=226, z bar 3.6934. Tests: `python test_causality.py` 6/6 OK; run: `python run.py --offline`.

## Futures (11 continuous, roll-spliced, UNADJUSTED), sample 2000-11-22..2026-12-11, OOS 2009-12..2026-12
- Net OOS Sharpe: selected 1.354 vs monthly-EW(11, 5bp) 0.610; diff +0.744, CI95 [0.288, 1.201], SE 0.236, z 3.15 (< 3.6934). DSR(6) 1.000.
- Return: selected +0.711 vs EW +2.482; maxDD -0.052 vs EW -0.326; turnover/yr 0.86 vs 0.61. Gross Sharpe 1.372.
- 2x cost: diff +0.728 CI [0.272, 1.183]; return 0.698 < EW 2.482 -> kill fires.
- Folds positive excess return: 1/5 (fold excess -0.33, +0.25, -0.11, -0.63, -0.19) -> kill fires. Selected W60_monthly in all folds.
- Kill rule (R4-04): diff<0.10 NO; <3/5 folds YES; 2x ret<EW YES -> KILLED. Protocol bar fails ret>=EW, 2x, folds.
- Sharpe edge is de-risking: the strategy holds 3 of 11 at 1/11 weight, rest T-bill. It cuts drawdown, but gives up ~1.8x of EW return.
- Roll-splicing effect (stated, uncorrected): unadjusted front-month splice turns roll gaps into fake returns and omits roll/carry yield; vol is inflated on roll days. Negative-price oil days: 2 return days zeroed (price<=0 or prev<=0, round-1 rule). Universe includes ES, NQ, ZN (not commodities), as the prereg specifies. EW benchmark is the same 11 monthly-rebalanced at 5bp; cash = DTB3 lagged.

## ETF R3-12 re-run split at the OOS midpoint (same fold selection, no per-half re-selection)
| piece | dates | sel / EW Sharpe | diff | CI95 | z | 2x diff | 2x ret vs EW ret | fold-pieces + | kill |
|---|---|---|---|---|---|---|---|---|---|
| first half | 2014-02-20..2020-07-14 | 0.057 / -0.583 | +0.640 | [-0.027, 1.312] | 1.87 | +0.618 | 0.004 vs -0.441 | 2/3 | not killed on diff/2x; CI includes 0 |
| second half | 2020-07-15..2026-12-11 | 1.847 / 0.788 | +1.059 | [0.477, 1.674] | 3.41 | +1.043 | 0.422 < 1.191 | 1/3 | killed (2x ret<EW) |
(Full window, for reference: diff +0.842, z 3.61.) Fold-pieces = the 5 folds clipped to the half; fold 3 straddles the midpoint.

## Sign agreement
Sharpe-diff sign is positive for futures (+0.744), ETF half 1 (+0.640) and ETF half 2 (+1.059): ALL AGREE. Magnitude is not confirmed at the program bar: z = 3.15, 1.87, 3.41 vs 3.6934; only half 2 has a CI excluding 0. Every sample shows lower drawdown with lower return than EW, and the per-fold excess is mostly negative (futures 1/5, ETF pieces 3/6); the edge is risk-reduction, not alpha.

## Verdict
NO-IMPROVEMENT on the futures (protocol bar fails ret>=EW, 2x-cost survival, folds 1/5; z 3.15 < 3.6934). Sign is consistent across disjoint samples (directionally supportive of a de-risking effect), but it is below the PASS bar and not tradeable-edge evidence.
Files: HYPOTHESES.md, run.py, lowvol_lib.py (round-3 copy + series return), test_causality.py, results.json, RESULT.md. Blockers: none. No git commit/push.
