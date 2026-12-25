# ROUND 8 PRE-REGISTRATION (fixed 2026-12-25, BEFORE running)

## R8-01 COMMODITY LOW-VOL, PRE-2014 SAMPLE (6 trials) - confirmatory extension of our closest result
WHY: the commodity low-vol rule is our closest result (R3-12 z=3.61; R4-04 futures z=3.15, ETF halves 1.87 and 3.41). Its ETF evidence has only ever been evaluated from 2014-02 because PDBC (2014-11) was in the universe. Six of the ETFs exist from 2007, so the 2007-04..2014-01 sample - which includes the 2008 crash - has never been tested. This is a pre-registered test of the SAME rule on a DISJOINT, EARLIER sample with a smaller universe.
DATA: data_ohlcv\{GLD,SLV,USO,UNG,DBA,DBB}_ohlcv.csv (adjclose; UNG sets the start 2007-04-18), cash data_fred\DTB3.csv (lagged one business day). End 2014-01-31.
RULE (identical to R3-12): month-end, hold EW the bottom tercile (max(1, floor(n/3)) of eligible names) by trailing W-day volatility of daily returns, remainder in T-bill; next-bar execution.
VARIANTS (6): W in {10, 20, 60} x rebalance {monthly, quarterly}.
BENCHMARK (decides): EW of the same 6 ETFs, monthly rebalanced with 5bp costs; also daily-free.
COSTS: 5bp per side on turnover (also 2x).
MULTIPLICITY: program N = 268 + 6 = 274; Bonferroni two-sided z = 3.7421 (per-trial alpha 0.0001825). The sample spans ~7 years with 3 expanding folds, so a PASS at the protocol's ">= 3 of 4+ folds" bar is NOT achievable by construction; the pre-registered best possible label is CANDIDATE-EXPLORATORY, and the purpose is SIGN AGREEMENT with the 2020+ result.
PASS BAR: CANDIDATE-EXPLORATORY requires Sharpe diff vs EW > 0 with 95% block-bootstrap CI excluding 0. A PASS would additionally need z >= 3.7421 and >= 3 folds positive (impossible here; stated so no one relabels it later).
KILL RULES (fire when WORSE): Sharpe diff < +0.10, OR CI lower bound <= 0, OR 2x-cost net return < EW.
REPORT: for each variant the net Sharpe, diff, CI, z, folds positive, 2x return vs EW, max drawdown vs EW, and the 2008 drawdown separately; state sign agreement with the 2020+ ETF result (+1.06 Sharpe diff) and with the futures result (+0.74).
DELIVERABLES: HYPOTHESES.md (this text first), run.py (--offline flag accepted; all data local), test_causality.py, results.json, RESULT.md (<= 60 lines).
