# LOWVOL FAMILY RESULT (R3-01 equity, R3-02 crypto, R3-12 commodity; one family, 18 variants)
Pre-reg: ROUND3_PREREG.md (binding). Net, walk-forward (5 expanding folds, train-only selection), 21-bootstrap-block, B=2000, deciding benchmark = monthly-rebalanced same-universe EW.

**FAMILY VERDICT: NO-IMPROVEMENT.** No class earns PASS (needs protocol bar AND z >= 3.6735) or even CANDIDATE-EXPLORATORY (needs the protocol bar).

| class | label | OOS Sharpe sel / EW | diff | CI95 | z | folds+ | 2x-cost | kill |
|---|---|---|---|---|---|---|---|---|
| R3-01 equity (38 stocks) | NO-IMPROVEMENT | 0.957 / 1.035 | -0.078 | [-0.493, 0.278] | -0.40 | 2/5 | fails (ret 4.37 < EW 7.74) | killed (diff<0.10, 2x ret<EW) |
| R3-02 crypto (10 pairs) | NO-IMPROVEMENT | 0.497 / 0.605 | -0.107 | [-0.621, 0.405] | -0.42 | 2/5 | fails (ret 0.32 < EW 1.04) | killed (diff<0.10, 2x ret<EW) |
| R3-12 commodity (8 ETFs) | NO-IMPROVEMENT | 1.021 / 0.179 | +0.842 | [0.372, 1.285] | 3.61 | 2/5 | survives (diff +0.826) | not killed, but folds 2/5 fails the protocol bar |

- Program-wide z threshold: 3.6735 (N=209). Family-level threshold N=18: 2.9944. Commodity z 3.61 is below the program bar (3.67) and above the family bar (2.99), but it fails the protocol folds rule (2/5 positive), so it is not even a CANDIDATE.
- Family-level z (N=18): max class z = 3.61 (commodity) -> only that class clears 2.99. Informal Stouffer combine of the three z = (-0.40-0.42+3.61)/sqrt(3) = 1.61 (not significant; classes not independent).
- Sign agreement: NO. Equity and crypto are negative (diff -0.08, -0.11); commodity is positive (+0.84). Low-vol is not a consistent cross-asset effect here.
- Equity/crypto: low-risk sleeve cut maxDD (eq -0.23 vs -0.33; crypto -0.36 vs -0.71) but gave up return and Sharpe; gross ~ net so costs are not the cause.
- Commodity: gain is mostly de-risking (strategy mostly T-bill; EW Sharpe only 0.18); folds 1 and 4 positive only; OOS from 2014, PDBC/CPER enter late; short effective history.
- Crypto EW maxDD recomputed from data: -0.765 (daily-rebalanced), -0.853 (true buy-hold), BTC -0.766; strategy maxDD -0.357 < 55% cap.
- Tests: each dir test_causality.py 6/6 OK (feature truncation causality, cash accrual, cost charge, next-bar execution).
- Files: equity_etf\round3\, crypto\round3_lowvol\, commodity_futures\round3\ (HYPOTHESES.md, run.py, lowvol_lib.py, test_causality.py, results.json, RESULT.md).
- Deviations: crypto uses 365 d/yr for cash and Sharpe; "rest T-bill" read as 1/n_valid weight per selected name; futures secondary not run. No git commit/push.
