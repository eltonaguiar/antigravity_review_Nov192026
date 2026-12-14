# FOREX review — notes

Baseline hold (EW buy-and-hold, OOS 2020-01-01..): CAGR 0.37%, maxDD -5.3%, Sharpe 0.149.
Original best grid point (OLS, cap 1.0 / target 0.15 / floor 0): 0.45% / -5.3% / 0.181 — replicated
exactly by script.py, so the book/cost/rf plumbing matches the repo tools. It does not dominate:
at target 0.15 with FX predicted vol ~0.07, exposure is capped at 1.0 ~always (avg 0.999).

## Worked
- Finer OLS grid (200 configs: cap 1.0–2.0 × target 0.05–0.30 × floor 0–1.0): 20 configs dominate
  hold OOS — all in the low-target region the original grid never tested. IS-Sharpe-selected config
  (cap 1.0, target 0.05, floor 0; IS Sharpe 0.363) gives OOS 0.71% / -2.4% / 0.467, avg exposure 0.71.
  Every family's IS-selected config also picks target 0.05 / cap 1.0, so this is not an OOS artefact
  of one family.
- Winner by OOS Sharpe among candidates: trail60_ISselected (cap 1.0, target 0.05, floor 0):
  CAGR 0.81%, maxDD -2.3%, Sharpe 0.555 — dominates hold on both criteria, beats orig best on Sharpe.
  Paired bootstrap (2000 samples): P(dominates)=0.82, P(DD smaller)=1.00, but CAGR-diff 95% CI
  [-0.51, +1.37]pp includes 0.
- 2x cost stress on winner: 0.73% / -2.3% / 0.503 — still dominates. At 4bps costs are not binding.

## Did not work / caveats
- The dominance is cash dilution, not timing skill: matched-vol static blend (w*=0.54) scores
  1.59% / -2.4% / Sharpe 1.08, beating every timed candidate. ~30% average cash earns FRED rf,
  which beats the ~0.4% FX drift OOS (esp. 2023+ when rf ~5%). If rf < FX drift, this reverses.
- Regime filter (halve exposure when pv > IS 90th pct): hurt (0.414 vs 0.467 for same OLS config).
- Leverage (cap > 1) never produced a dominating candidate here: borrowing at rf+1% to lever a
  flat, low-vol asset is a drag (consistent with original grid: cap 1.5/2.0 all negative Sharpe).
- Inverse-vol weighting (0.551) and dropping worst-IS symbol GBPUSD_X (0.546) helped the OLS
  config slightly but did not beat trail60; both were IS-defined, not OOS-cherry-picked.

## Per-symbol OOS collapse (hold, costless)
Portfolio +0.37% is one symbol: USDJPY_X +5.49% (Sharpe 0.63) offsets NZDUSD_X -3.03%,
USDCHF_X -1.94%, AUDUSD_X -0.77%; 6 of 8 symbols have negative OOS CAGR. Individual maxDDs are
-15% to -27% yet diversify to -5.3% at portfolio level. IS (<=2019) is similarly poor: GBPUSD_X
-2.39% CAGR / -43% DD was the worst-IS symbol dropped above. There is no per-symbol trend to harvest;
the class is a near-flat carry-less basket whose OOS mean is carried by USDJPY.
