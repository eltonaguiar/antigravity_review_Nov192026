# R10-01 Where the survivorship edge sits in time - RESULT (2026-12-26)

Verdict: **HYPOTHESIS-REJECTED** (the pre-registered H was "2020+ edge < +0.10"). Kill rule (edge >= +0.30) NOT fired. Program N=281, Bonferroni z=3.7484.

| Window | Days | EW-38 Sharpe | SPY Sharpe | Diff | 95% CI | z |
|---|---|---|---|---|---|---|
| 2020-01-02..2026-12-11 (primary) | 1,758 | 0.863 | 0.732 | +0.131 | [-0.122, +0.383] | 1.01 |
| 2010-01-04..2019-12-31 (context only) | 2,503 | ~1.06 | ~0.87 | +0.193 | [+0.087, +0.300] | 1.93 |

Reading: the survivorship edge of the fixed 38-name list over SPY is not concentrated before 2020. It is about the same size in both halves (+0.13 after 2020 vs +0.19 before), only the earlier half's CI excludes 0, and the two CIs overlap heavily. So a point-in-time correction remains material for RECENT equity results too, not just old ones, and the round-6 PIT item stays open (a full rebuild needs a ~580-series fetch). This measures the size of the effect by window; it cannot remove it (the list is 2026-hindsight either way).

Caveats: gross of costs, 0% risk-free rate, SPY adjusted close, EW is daily-rebalanced. The primary window's z (1.01) is far below the program bar, so neither "same" nor "smaller" is proven; only the hypothesis's specific "< 0.10" form is rejected.
