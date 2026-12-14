# R3-12 RESULT: NO-IMPROVEMENT
Sample ['2007-04-02', '2026-12-11'], 4957 days; OOS folds 2014-02-20 .. 2026-12-11. Pre-reg: HYPOTHESES.md (binding, no changes after results). N=6 variants.
- Net OOS Sharpe: selected 1.021 vs monthly-EW 0.179; diff +0.842, CI95 [0.372, 1.285], SE 0.233, z 3.61 (program threshold 3.6735; family N=18 threshold 2.9944).
- Return: selected 0.436 vs EW 0.225; maxDD -0.091 vs EW -0.517; turnover/yr 1.02 vs EW 0.58.
- Gross: Sharpe 1.039, return 0.446 (cost drag on return 0.009).
- 2x cost: Sharpe diff +0.826 CI [0.354, 1.272], return 0.427 (vs 1x EW 0.225).
- Folds positive excess return: 2/5; decisions 154; DSR(6) 0.999; EW daily-free Sharpe 0.197.
- Protocol bar checks: {'sharpe_ci_excl0': True, 'ret_ge_ew': True, 'dd_ok': True, 'survives_2x': True, 'folds_ge3': False, 'decisions_ge100': True}
- Kill rules fired (True = killed): {'sharpe_diff_lt_0p10': False, 'maxdd_worse_by_5pp': False, 'cost2x_ret_lt_ew': False}

Folds:
  1 2014-02-20..2016-09-08 sel W60_monthly excess +0.310
  2 2016-09-09..2019-04-02 sel W60_monthly excess -0.010
  3 2019-04-03..2021-10-20 sel W60_monthly excess -0.178
  4 2021-10-21..2024-05-14 sel W60_monthly excess +0.083
  5 2024-05-15..2026-12-11 sel W60_monthly excess -0.178
Side table (OOS Sharpe, maxDD): {'W10_monthly': (0.67, -0.12), 'W10_quarterly': (0.78, -0.1), 'W20_monthly': (0.93, -0.11), 'W20_quarterly': (0.94, -0.09), 'W60_monthly': (1.02, -0.09), 'W60_quarterly': (0.99, -0.08)}
Caveats: PDBC starts 2014-11 and CPER 2011-11, so the universe grows through the sample; OOS starts 2014 only. Strategy sits mostly in T-bill (2 of 8 names at 1/8 weight), so the Sharpe gain is largely de-risking vs a weak EW (Sharpe 0.18). Futures secondary not run.
Deviations: crypto cash/Sharpe use 365 d/yr; 'rest T-bill' read as weight 1/n_valid per selected name (R3-02/12). No git commit/push.
