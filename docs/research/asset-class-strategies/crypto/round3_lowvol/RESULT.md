# R3-02 RESULT: NO-IMPROVEMENT
Sample ['2020-11-29', '2026-12-13'], 2206 days; OOS folds 2023-01-10 .. 2026-12-13. Pre-reg: HYPOTHESES.md (binding, no changes after results). N=6 variants.
- Net OOS Sharpe: selected 0.497 vs monthly-EW 0.605; diff -0.107, CI95 [-0.621, 0.405], SE 0.256, z -0.42 (program threshold 3.6735; family N=18 threshold 2.9944).
- Return: selected 0.338 vs EW 1.044; maxDD -0.357 vs EW -0.707; turnover/yr 1.80 vs EW 1.10.
- Gross: Sharpe 0.517, return 0.357 (cost drag on return 0.019).
- 2x cost: Sharpe diff -0.123 CI [-0.638, 0.385], return 0.319 (vs 1x EW 1.044).
- Folds positive excess return: 2/5; decisions 47; DSR(6) 0.757; EW daily-free Sharpe 0.603.
- Protocol bar checks: {'sharpe_ci_excl0': False, 'ret_ge_ew': False, 'dd_ok': True, 'survives_2x': False, 'folds_ge3': False, 'decisions_ge100': False}
- Kill rules fired (True = killed): {'sharpe_diff_lt_0p10': True, 'maxdd_worse_by_5pp': False, 'cost2x_ret_lt_ew': True, 'maxdd_ge_55pct': False}

Folds:
  1 2023-01-10..2023-10-22 sel k3_W90 excess -0.128
  2 2023-10-23..2024-08-03 sel k3_W90 excess -0.603
  3 2024-08-04..2025-05-16 sel k3_W90 excess -0.818
  4 2025-05-17..2026-02-26 sel k5_W60 excess +0.279
  5 2026-02-27..2026-12-13 sel k5_W60 excess +0.199
Side table (OOS Sharpe, maxDD): {'k3_W30': (0.78, -0.2), 'k3_W60': (0.88, -0.18), 'k3_W90': (0.91, -0.18), 'k5_W30': (0.6, -0.37), 'k5_W60': (0.89, -0.36), 'k5_W90': (0.82, -0.35)}
Recomputed crypto EW drawdown (full sample 2020-09..2026-12): {'ew_daily_rebalanced_maxdd': -0.765, 'ew_true_buyhold_maxdd': -0.853, 'btc_maxdd': -0.766}; the ~75% memory figure is close for daily-rebalanced EW, true buy-hold is worse. OOS-window monthly-EW maxDD -0.707.
Deviations: crypto cash/Sharpe use 365 d/yr; 'rest T-bill' read as weight 1/n_valid per selected name (R3-02/12). No git commit/push.
