# RESULT - Round 5 overlay, EQUITY / EQUITY_SECT / BOND (paper only; risk objective, not alpha)
Run: `python run.py --offline` (all 6 studies), `python test_causality.py` -> ALL CAUSALITY TESTS PASSED (truncate-recompute R_T/R_V/B1, one-day lag, SMA prior-close, cash accrual, cost charge, train-only blend weight).
Program N=242, Bonferroni z=3.7108. Costs: equity 5bp, bond 3bp, 2x stress. Eval start (indicator warm-up/DTB3): EQUITY 2004-02-11, EQUITY_SECT 2004-01-02, BOND 2004-10-06. Causal-B2 burn-in 252d.
Table: Sharpe diff overlay-B2 [95% CI] z ; maxDD overlay / B2 / B1 ; P(overlay maxDD shallower than B2); CAGR overlay / B2.

| Study | Per | dSharpe vs B2 [CI] z | maxDD o/B2/B1 | P(dd shallower) | CAGR o/B2 |
|---|---|---|---|---|---|
| EQUITY R_T | a | +0.43 [-0.17,1.07] 1.35 | -22.8/-45.2/-57.4 | 0.950 | 9.7/4.0 |
| | b | -0.09 [-0.38,0.21] -0.63 | -19.5/-22.2/-33.3 | 0.301 | 7.0/7.3 |
| | c | +0.10 [-0.19,0.39] 0.64 (vs B1 +0.09, z0.61) | -22.8/-45.2/-57.4 | 0.699 | 7.6/6.6 |
| EQUITY R_V | a | +0.22 [-0.11,0.59] 1.27 | -31.3/-45.0/-57.4 | 0.976 | 7.0/4.5 |
| | b | -0.04 [-0.19,0.12] -0.48 | -23.0/-22.9/-33.3 | 0.184 | 8.3/7.5 |
| | c | +0.08 [-0.10,0.27] 0.88 (vs B1 +0.09, z0.97) | -31.3/-45.0/-57.4 | 0.624 | 8.0/6.8 |
| SECT R_T | a | +0.49 [-0.14,1.14] 1.51 | -14.0/-36.4/-53.5 | 0.949 | 6.9/2.3 |
| | b | -0.04 [-0.33,0.24] -0.30 | -15.8/-23.4/-36.7 | 0.467 | 8.3/7.8 |
| | c | +0.16 [-0.13,0.46] 1.07 (vs B1 +0.17, z1.18) | -15.8/-36.4/-53.5 | 0.801 | 8.0/6.5 |
| SECT R_V | a | +0.19 [-0.09,0.49] 1.27 | -32.6/-44.0/-53.5 | 0.971 | 4.5/2.1 |
| | b | +0.05 [-0.14,0.26] 0.48 | -17.3/-27.4/-36.7 | 0.473 | 10.8/9.0 |
| | c | +0.16 [-0.02,0.36] 1.63 (vs B1 +0.14, z1.59) | -32.6/-44.0/-53.5 | 0.786 | 9.3/7.4 |
| BOND R_T | a | -0.01 [-0.41,0.40] -0.06 | -7.5/-8.2/-9.0 | 0.675 | 3.9/4.5 |
| | b | +0.10 [-0.17,0.39] 0.70 | -11.2/-19.7/-25.0 | 0.728 | 3.0/2.7 |
| | c | +0.08 [-0.16,0.32] 0.60 (vs B1 +0.13, z1.02) | -11.2/-19.7/-25.0 | 0.730 | 3.2/3.0 |
| BOND R_V | a | -0.00 [-0.01,0.01] -0.36 | -9.0/-9.0/-9.0 | 0.154 | 5.0/5.0 |
| | b | -0.03 [-0.09,0.00] -1.46 | -25.2/-24.4/-25.0 | 0.170 | 2.6/2.9 |
| | c | -0.03 [-0.07,-0.00] -1.45 | -25.2/-24.4/-25.0 | 0.154 | 3.1/3.3 |

## Verdicts (labels fixed in HYPOTHESES.md)
| Study | OBJ-S | OBJ-R | notes |
|---|---|---|---|
| EQUITY R_T | NO-IMPROVEMENT (z 0.64; folds+ 2/5; 2x CI lo -0.20; killed: b diff<0) | NO-RISK-OVERLAY | (a) P=0.950 passes, (b) 0.301 fails; shallower only in the crisis |
| EQUITY R_V | NO-IMPROVEMENT (z 0.88; folds+ 0/5; killed) | NO-RISK-OVERLAY (killed: (b) DD deeper) | |
| SECT R_T | NO-IMPROVEMENT (z 1.07; folds+ 0/5; killed) | NO-RISK-OVERLAY | (a) P=0.949 just misses 0.95; (b) 0.467 |
| SECT R_V | NO-IMPROVEMENT (z 1.63; folds+ 0/5; not killed) | NO-RISK-OVERLAY | (b) P=0.473 |
| BOND R_T | NO-IMPROVEMENT (z 0.60; folds+ 3/5; killed: (a) diff<0) | NO-RISK-OVERLAY | no P>=0.95 anywhere |
| BOND R_V | NO-IMPROVEMENT (z -1.45; killed) | NO-RISK-OVERLAY (killed) | 15% target almost never binds (time in mkt 1.00, turnover 0.2/yr): overlay == B1 |

## Bear windows (2007-10..2009-06 maxDD overlay / B2 / B1)
EQUITY R_T -21.0/-45.2/-57.4; R_V -31.3/-45.0/-57.4; SECT R_T -13.2/-36.4/-53.5; R_V -32.6/-44.0/-53.5; BOND R_T -7.5/-8.2/-9.0; R_V -9.0/-9.0/-9.0. 2000-2002: n/a (all studies start 2004 because DTB3 begins 2004).

## Other numbers (full period, net): see results.json (turnover, time in market, worst 20d, skew, calmar, cost drag).
Turnover/yr: EQUITY R_T 1.9, R_V 3.2; SECT R_T 1.9, R_V 2.4; BOND R_T 1.8, R_V 0.2. Cost drag (CAGR): 0.06-0.17pp. Time in market: R_T 0.72-0.76, R_V 0.86-1.00 (equity R_V 0.86, sect 0.91).

## Reading
- Nothing reaches OBJ-S or OBJ-R. Largest z is 1.63 vs bar 3.71; every 2x-cost CI lower bound is < 0.
- The only consistent pattern is the pre-2010 one: both rules cut the 2007-09 drawdown on EQUITY and EQUITY_SECT far below B1 and B2 (R_T more than R_V), with P(dd shallower) 0.95-0.98 in (a) in 3 of 4 equity studies. In 2010+ the overlays do not beat holding less (P 0.18-0.47). The advantage rests on one crisis (2008) in about 6 years of data.
- Trend (R_T) beats vol-target (R_V) on drawdown in equities; R_V's 15% target is too loose to matter in bonds.
## Caveats / deviations
- (a),(b),(c) B2 is the causal expanding-train blend (w from all data before each month, min 252 obs, capped at 1), not one w per fold; folds (protocol, w from train portion only, 5 expanding folds on 35%-100%, 21d embargo) are used only for the folds-positive count (per-fold overlay Sharpe > B2 Sharpe). Chosen so (a) is covered; stated in HYPOTHESES.md before run.
- Sharpe = mean/sd of net returns (protocol convention, not excess over cash). OBJ-S 2x test: full-period CI lower bound >0 at 2x. P(shallower) uses a paired 20d-block bootstrap (2000, one seed).
- Window starts after SMA210 warm-up; 2000-2002 impossible. EQUITY_RT (a)P=0.950 rests on a borderline estimate (seed-sensitive).
