# R10-01 Where does the survivorship edge sit in time? - PRE-REGISTRATION (fixed 2026-12-26, BEFORE running)

WHY: the only literal open item in the round-6 PIT note is the point-in-time S&P 500 strategy ("do NOT run any strategy on it in this round"). A full PIT rebuild needs a ~580-series fetch (beyond one bounded hypothesis). This hypothesis decides how much that item matters: our fixed 38-stock list beat SPY by +0.167 Sharpe over 2010-2026 (KF-2026-035), attributed to survivorship. If that edge is concentrated BEFORE 2020, then the recent window (where PIT data is feasible, KF-2026-048) needs the correction; if it persists after 2020, the correction matters less for recent results.
HYPOTHESIS: over 2020-01-02..2026-12-11, Sharpe(EW-38, daily-rebalanced, gross) - Sharpe(SPY, adjusted close) < +0.10 (the edge is concentrated before 2020).
Method: identical to KF-2026-035 (equal-weight daily-rebalanced mean of the 38 cached stocks, SPY adjusted close from data_ohlcv\SPY_ohlcv.csv, gross of costs, intersection calendar). The pre-2020 half (2010-01-04..2019-12-31) is reported for context only and is NOT a second trial. z = Sharpe difference / block-bootstrap SE (20-day blocks, 2000 resamples).
PROGRAM MULTIPLICITY: 280 + 1 = N=281; Bonferroni two-sided z = 3.7484.
KILL RULE (fires when the hypothesis is REJECTED, i.e. results say the edge is still large): 2020+ Sharpe difference >= +0.30.
CAVEAT carried forward: the 38-name list is 2026-hindsight; this measures the SIZE of the survivorship effect by window, it cannot remove it.
