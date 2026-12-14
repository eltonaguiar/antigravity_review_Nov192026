# ROUND 5 CROSS-ASSET overlay result (paper only; risk objective, NOT alpha)
Universe SPY,EFA,EEM,TLT,IEF,LQD,GLD,DBC,VNQ,FXE; missing: none. Common start 2006-02-06; evaluated 2007-01-04..2026-12-11 (midpoint 2016-12-19).
PRE-2010 COVERAGE IS SHORT (~3 yrs: 2007-2009 only). Program N=242, Bonferroni z=3.7108. Costs 5bp/side (2x=10bp). B2 for first half is IN-SAMPLE weight (favours B2).

| study | OBJ-S | OBJ-R | OOS dSh vs B2 [CI] z | vs B1 dSh z | folds+ | 2x CI lo |
|---|---|---|---|---|---|---|
| EW-R_T | NO-IMPROVEMENT | NO-IMPROVEMENT | 0.006 [-0.396,0.405] z=0.03 | 0.183 z=0.92 | 2/5 | -0.416 |
| EW-R_V | NO-IMPROVEMENT | NO-IMPROVEMENT | -0.050 [-0.132,0.025] z=-1.25 | -0.000 z=-0.01 | 1/5 | -0.134 |
| IV-R_T | NO-IMPROVEMENT | NO-IMPROVEMENT | 0.104 [-0.278,0.485] z=0.53 | 0.237 z=1.24 | 3/5 | -0.299 |
| IV-R_V | NO-IMPROVEMENT | NO-IMPROVEMENT | -0.035 [-0.092,0.007] z=-1.40 | -0.020 z=-0.79 | 0/5 | -0.094 |

## Midpoint sub-periods: Sharpe diff vs B2 [CI]; maxDD overlay / B2 / B1; P(dd shallower); CAGR ov/B2
| study | per | dSh B2 [CI] | maxDD ov/B2/B1 | P(dd<) | CAGR ov/B2 | ov Sh/B2 Sh |
|---|---|---|---|---|---|---|
| EW-R_T | a n=2508 | 0.166 [-0.29,0.60] | -9.9/-19.8/-33.5 | 0.708 | 3.8/2.7 | 0.60/0.43 |
| EW-R_T | b n=2509 | -0.036 [-0.48,0.37] | -7.0/-11.3/-20.1 | 0.674 | 5.1/4.8 | 0.91/0.95 |
| EW-R_V | a n=2508 | 0.097 [-0.09,0.29] | -25.3/-27.9/-33.5 | 0.664 | 4.4/3.5 | 0.50/0.40 |
| EW-R_V | b n=2509 | -0.058 [-0.16,0.03] | -19.8/-16.5/-20.1 | 0.153 | 6.1/5.7 | 0.74/0.79 |
| IV-R_T | a n=2508 | 0.238 [-0.22,0.70] | -5.8/-14.9/-21.1 | 0.795 | 4.5/3.2 | 0.88/0.64 |
| IV-R_T | b n=2509 | 0.061 [-0.35,0.47] | -7.5/-14.2/-20.3 | 0.862 | 4.0/4.0 | 0.86/0.80 |
| IV-R_V | a n=2508 | 0.053 [-0.02,0.14] | -17.9/-20.3/-21.1 | 0.606 | 4.5/4.1 | 0.66/0.60 |
| IV-R_V | b n=2509 | -0.037 [-0.11,0.01] | -20.0/-19.5/-20.3 | 0.324 | 4.2/4.4 | 0.63/0.66 |

## 2007-10..2009-03 crisis maxDD (ov / B2 / B1, P(ov shallower than B2))
- EW-R_T: -9.9% / -19.8% / -33.5%, P=0.993, total ov 0.6% B2 -15.2% (n=356)
- EW-R_V: -25.3% / -27.9% / -33.5%, P=0.917, total ov -18.8% B2 -22.6% (n=356)
- IV-R_T: -5.6% / -14.9% / -21.1%, P=0.980, total ov 7.9% B2 -7.4% (n=356)
- IV-R_V: -17.9% / -20.3% / -21.1%, P=0.775, total ov -9.3% B2 -11.1% (n=356)

## Full-sample stats (overlay | B1): Sharpe CAGR maxDD Calmar turn/yr costdrag/yr inMkt worst20d skew
- EW-R_T: 0.74 4.5% -9.9% 0.45 1.97 0.10% 0.65 -6.6% -0.36 | 0.53 5.2% -33.5% 0.15 0.31 0.02% 1.00 -21.0% -0.17
- EW-R_V: 0.61 5.2% -25.3% 0.21 0.80 0.04% 0.98 -14.0% -0.26 | 0.53 5.2% -33.5% 0.15 0.31 0.02% 1.00 -21.0% -0.17
- IV-R_T: 0.87 4.2% -7.5% 0.57 2.32 0.12% 0.67 -7.4% -0.23 | 0.62 4.4% -21.1% 0.21 0.95 0.05% 1.00 -14.4% -0.15
- IV-R_V: 0.64 4.4% -20.0% 0.22 1.14 0.06% 0.99 -12.7% -0.17 | 0.62 4.4% -21.1% 0.21 0.95 0.05% 1.00 -14.4% -0.15

## Side benchmark 60/40 SPY/IEF monthly (not a trial): Sharpe / CAGR / maxDD
- full: 0.74 / 7.8% / -32.6%
- a_first_half: 0.63 / 6.7% / -32.6%
- b_second_half: 0.85 / 8.9% / -21.3%

OBJ-S PASS needs z>=bar AND CI>0 in both halves AND >=3/5 folds AND 2x survival; OBJ-R needs P(dd<)>=0.95 and CAGR>=0.95xB2 in both halves at 1x and 2x. See results.json for pre-2010/2010+ side tables and checks.
