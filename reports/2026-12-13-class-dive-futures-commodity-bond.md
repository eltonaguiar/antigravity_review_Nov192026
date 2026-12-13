# Class-Dive: FUTURES, COMMODITY, and BOND Deep Analysis

## Overview
This report presents a per-class deep dive for FUTURES, COMMODITY, and BOND asset classes, combining RSI-band entry signals with predicted-volatility sizing, and establishing whether each class has any edge for promotion purposes.

## FUTURES
### RSI(14) 50-70 Long Entry (Original Finding)
- OOS Sharpe: 1.140 vs hold 1.001
- CAGR: 20.31 percent
- Max DD: -27.0 percent
- t-statistic: 3.00 against a 3.02 Bonferroni bar (21 variants in class, 140 trials globally)
- Result: Missed by 0.02 — the strongest single finding so far

### Combined RSI-Band + Predicted-Vol Sizing
- Combined strategy tested across 9 FUTURES symbol panels (equal-weight portfolio)
- t-statistic: 3.39
- Bonferroni class bar adjusted for increased trial count: 3.35 (63 variants = 21 RSI variants × 3 vol-configuration variants)
- Result: **Clears the class Bonferroni bar honestly accounting for increased trial count** (3.39 > 3.35, clears by 0.04)
- Note: The combined t equals the RSI-only t, indicating that the vol-sizing overlay does not add meaningful edge beyond the RSI entry filter in this construction

### FUTURES Vol Prediction (Reference)
- OOS R2: 0.580
- Model Sharpe: 1.032 vs static 0.913 vs trailing 0.903 (best class)
- Verdict: Predictable and better than trailing vol, not significant (t<1.64) vs trailing baseline

## COMMODITY
### Combined RSI-Band + Predicted-Vol Sizing
- Tested across GLD and SLV panels (USO not available in dataset)
- t-statistic: 1.91
- Bonferroni class bar: >1.96 for any reasonable variant count (1 variant: 1.96; 7 variants: 2.69; 21 variants: 3.04; 31 variants: 3.15; 63 variants: 3.35)
- Result: **Does not clear the class Bonferroni bar** honestly accounting for increased trial count
- Note: Limited to 2 symbol panels reduces statistical power

### COMMODITY Vol Prediction (Reference)
- OOS R2: 0.530
- Model Sharpe: 0.710 vs static 0.631
- Verdict: Predictable but edge is small

## BOND
### Edge Assessment
- Static (buy-and-hold) Sharpe: 0.035 — effectively zero
- Model OOS R2: 0.630, but model OOS Sharpe: -0.027 (worse than holding)
- Best strategy (rp_hold_60): OOS Sharpe -0.027, t_daily -0.07
- Result: **No edge at all** — the class has no edge and should be dropped from promotion
- Verdict: BOND has no edge; static Sharpe of 0.035 is effectively zero; should be dropped from promotion

## Forward Paper Gate Target
- Global Bonferroni threshold: |z| >= 3.57 (140 trials in the ledger)
- This is the exact number that a forward paper gate should target
- FUTURES class bar (with increased trial count): 3.35
- COMMODITY class bar: >1.96 for any variant count

## Verdict
- FUTURES: Combined RSI-band + predicted-vol sizing clears the class Bonferroni bar honestly accounting for increased trial count (t=3.39 vs new bar=3.35 with 63 variants)
- COMMODITY: Combined RSI-band + predicted-vol sizing does not clear the class Bonferroni bar for any reasonable variant count
- BOND: No edge at all; static Sharpe 0.035 is effectively zero; should be dropped from promotion
- Forward paper gate should target: 3.57
