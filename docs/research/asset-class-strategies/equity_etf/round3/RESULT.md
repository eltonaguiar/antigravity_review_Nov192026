# R3-01 RESULT: NO-IMPROVEMENT
Sample ['2004-12-29', '2026-12-11'], 5524 days; OOS folds 2012-08-30 .. 2026-12-11. Pre-reg: HYPOTHESES.md (binding, no changes after results). N=6 variants.
- Net OOS Sharpe: selected 0.957 vs monthly-EW 1.035; diff -0.078, CI95 [-0.493, 0.278], SE 0.192, z -0.40 (program threshold 3.6735; family N=18 threshold 2.9944).
- Return: selected 4.437 vs EW 7.742; maxDD -0.226 vs EW -0.331; turnover/yr 1.76 vs EW 0.55.
- Gross: Sharpe 0.964, return 4.505 (cost drag on return 0.069).
- 2x cost: Sharpe diff -0.083 CI [-0.498, 0.274], return 4.369 (vs 1x EW 7.742).
- Folds positive excess return: 2/5; decisions 172; DSR(6) 0.999; EW daily-free Sharpe 1.033.
- Protocol bar checks: {'sharpe_ci_excl0': False, 'ret_ge_ew': False, 'dd_ok': True, 'survives_2x': False, 'folds_ge3': False, 'decisions_ge100': True}
- Kill rules fired (True = killed): {'sharpe_diff_lt_0p10': True, 'maxdd_worse_by_5pp': False, 'cost2x_ret_lt_ew': True}

Folds:
  1 2012-08-30..2015-07-10 sel beta250_q20 excess -0.194
  2 2015-07-13..2018-05-16 sel beta250_q33 excess -0.340
  3 2018-05-17..2021-03-24 sel beta250_q33 excess +0.053
  4 2021-03-25..2024-01-31 sel beta250_q33 excess +0.001
  5 2024-02-01..2026-12-11 sel beta250_q33 excess -0.204
Side table (OOS Sharpe, maxDD): {'vol60_q20': (0.79, -0.23), 'vol60_q33': (0.84, -0.25), 'vol120_q20': (0.83, -0.2), 'vol120_q33': (0.88, -0.26), 'beta250_q20': (0.89, -0.24), 'beta250_q33': (1.0, -0.23)}
Caveat: fixed current 38 large caps (survivorship); low-risk sleeve lagged a strong EW.
Deviations: crypto cash/Sharpe use 365 d/yr; 'rest T-bill' read as weight 1/n_valid per selected name (R3-02/12). No git commit/push.
