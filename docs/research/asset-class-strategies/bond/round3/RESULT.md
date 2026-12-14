# R3-07 TIP/IEF breakeven relative value, sleeve {TIP,IEF,SHY} -- RESULT

Verdict: NO-IMPROVEMENT (kill rule fired; strategy is significantly WORSE than the benchmark)

- OOS window 2007-12-05 .. 2026-12-11 (18.99 y), set by TIP inception 2003-12-05 + 4y burn-in. 5 expanding folds, 21d embargo, next-bar execution.
- Variants N=6 (W{60,126,252} x MR/MOM), one chosen per fold by train net Sharpe. Program N=209, bar z>=3.6735.
- Cost 3bp/side. Decisive benchmark: monthly-rebalanced EW TIP/IEF/SHY, 3bp.

| OOS (selected) | Sharpe | ann ret | maxDD |
|---|---|---|---|
| strategy net | 0.369 | 2.01% | 22.8% |
| strategy gross | 0.503 | 2.82% | 21.0% |
| strategy net 2x cost | 0.234 | 1.21% | 24.6% |
| EW monthly 3bp (decides) | 0.562 | 2.47% | 12.9% |
| EW daily-free (side) | 0.564 | 2.47% | 12.9% |

- Sharpe diff vs decisive EW: -0.194, bootstrap 95% CI [-0.382, -0.015], SE 0.093, z = -2.07 (needs +3.67). 2x cost diff -0.328, CI [-0.522, -0.149]. vs daily-free: -0.195.
- Folds with positive excess return: 2 of 5 (fold excess ret: +0.84, -1.09, +0.87, -0.63, -2.19 pp). Selected: MR_252, MOM_126 x3, MOM_252.
- Kill rule: diff < +0.10 -> fired; excess negative in 3 of 5 folds -> fired. PROTOCOL bar: CI excludes 0 (upward) no, return >= EW no, maxDD <= EW+5pp no (22.8 vs 12.9), 2x no, folds>=3 no; decisions>=100 yes.
- Side table (all variants, full OOS, net Sharpe, diff vs EW): MR_60 0.127 (-0.435), MOM_60 0.374 (-0.189), MR_126 0.204 (-0.358), MOM_126 0.426 (-0.136), MR_252 0.324 (-0.238), MOM_252 0.457 (-0.105). None beats EW; every variant is worse.
- Turnover: 374 switch days in OOS = 19.7 per year (selected variant); cost drag ~0.13 Sharpe, 0.8pp/yr return.
- Regime flags (OOS): z<-1 on 24-25% of days, z>+1 on 30-33% (W=60/126/252) -- the flags are common (~55% of days sit in a concentrated 100% position), so they matter a lot, and concentration into TIP or IEF raises maxDD vs the diversified EW.

Caveats: a 3-asset sleeve with essentially one signal has little power; the ~19 switches/yr are serially dependent, so "decisions>=100" overstates independent bets. Only ~19 y of overlap, 5 folds. Adjusted close used (total return); cash accrual idle because fully invested (unit-tested only). Differences between variants are within noise. Result is a clean negative.

Tests: `python -m pytest -q test_causality.py` -> 4 passed (z causal, weights causal, sign/sum, cash accrual + cost charge). Note: pytest needs PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 here (seleniumbase plugin --browser conflict).
Files: HYPOTHESES.md, run.py, test_causality.py, results.json, RESULT.md.
