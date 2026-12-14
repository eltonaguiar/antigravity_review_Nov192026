# R6-01 VIX futures term structure - RESULT (N=6 trials, program N=258, Bonferroni z=3.727; research only, no git)
Data: 168/168 monthly VX files fetched via neo from a cboe.com tab (174 requests, 0 failed; SHA-256 in data_cboe/MANIFEST.json). Curve M1..M4 on 2013-05-20..2026-09-15 (M4 needs 4 live contracts); trading 2013-05-22..2026-09-15, 3352 days.
Spot = VIXCLS, cash = DTB3 (lag 1 day), cost 0.05 vol pts/side (roll = 2 sides; 2x = 0.10). Tests: `python -X utf8 test_causality.py` -> 8 tests OK. Run: `python -X utf8 run.py --offline` (output in run_output.txt).

| Var | Excess Sharpe | 95% CI | z (vs 3.727) | maxDD | Worst day | 2x Sharpe | Folds+ | Verdict |
|---|---|---|---|---|---|---|---|---|
| V1 slope>0 | 0.124* | [-0.41, 0.73] | 0.42 | -100% (ruin) | -100% 2018-02-05 | 0.006 | 3/5 | NO-IMPROVEMENT |
| V2 M1>spot | 0.317 | [-0.21, 0.87] | 1.16 | -84.8% | -47.9% 2020-06-11 | 0.111 | 3/5 | NO-IMPROVEMENT |
| V3 V2 cap 50% | 0.317 | [-0.21, 0.87] | 1.16 | -55.6% | -23.9% 2020-06-11 | 0.111 | 3/5 | NO-IMPROVEMENT |
| V4 V2 & VIX<med252 | 0.326 | [-0.22, 0.88] | 1.15 | -69.0% | -32.4% 2017-08-10 | 0.089 | 4/5 | NO-IMPROVEMENT |
| V5 always short | 0.415* | [-0.12, 0.98] | 1.47 | -100% (ruin) | -100% 2018-02-05 | 0.339 | 5/5 | NO-IMPROVEMENT (reference) |
| V6 long if slope<-3% | -0.473 | [-1.10, 0.13] | -1.48 | -94.0% | -28.3% 2018-02-06 | -0.549 | 2/5 | NO-IMPROVEMENT |
*V1/V5 hit ruin (equity 0) on 2018-02-05; the Sharpe is computed on the un-floored excess series over all days as if recapitalised, so it flatters them. Verdict unaffected (killed by worst day and maxDD anyway).

Kill rules fired (1x): V1: Sharpe<0.5, CI, worst day, maxDD, 2x. V2: Sharpe<0.5, CI, worst day, maxDD, 2x. V3: Sharpe<0.5, CI, maxDD, 2x. V4: Sharpe<0.5, CI, worst day, maxDD, 2x.
V5: Sharpe<0.5, CI, worst day, maxDD. V6: Sharpe<0.5, CI, maxDD, 2x, folds. No variant reaches excess Sharpe 0.5 or a CI above 0; no variant is a CANDIDATE or PASS.

Gross (no cost) excess Sharpe: V1 0.24, V2 0.52, V3 0.52, V4 0.56, V5 0.49, V6 -0.40. Costs cut V2-V4 by ~0.2 and 2x cost by a further ~0.2: the edge is thin even before costs.
SPY buy-and-hold excess Sharpe, same window: 0.75. Sharpe diff vs SPY: V2 -0.43 [-0.98,0.12], V4 -0.42, V5 -0.33 [-0.74,0.06], V6 -1.22 [-2.24,-0.25]. No variant beats SPY.
Sensitivity, opposite sign (not a pass route): V1 -0.36, V2 -0.73, V3 -0.73, V4 -0.80, V5 -0.57 (long vol loses), V6 flipped (short when backwardated) +0.32.

Episodes (cumulative total return over window; SPY: Feb-2018 -4.1%, Mar-2020 -23.1%):
- Feb 2018 (2018-01-26..02-28): V1 -100%, V2 -13.8%, V3 -6.6%, V4 +0.1% (out of market), V5 -100%, V6 -36.1%. Short-M1 full notional is wiped out on 2018-02-05 when it is held; V2-V4 did not hold on 02-05 (their worst Feb-2018 day was 01-29 for V2/V3; reason not separately diagnosed, signals are lagged and non-look-ahead per tests).
- Mar 2020 (2020-02-14..03-31): V1 -33.6%, V2 -25.6%, V3 -13.2%, V4 -4.6%, V5 -80.3% (worst day -35.9% 2020-03-16), V6 +107.7% (hedge works there, loses 36% in Feb 2018 and has maxDD -94%).
Worst days overall: see table; V2/V3 worst day is 2020-06-11 (M1 near expiry tracks a spot jump), not 2018 or March 2020.
Best-10-days share of total PnL (arith.): V1 0.87, V2 0.44, V3 0.41, V4 0.50, V5 0.37, V6 -1.10 (total PnL negative). Of the (positive) excess PnL: V2/V3 0.48, V4 0.56, V1 1.11. The positive carry is concentrated in few days.
Folds (ann. mean excess by test chunk 2..6): V2 [0.69,0.23,-0.12,0.87,-0.42]; V4 [0.38,0.11,0.01,0.71,-0.03]; V5 [0.63,0.25,0.04,1.07,0.13].

Caveats / implementation notes:
- No parameter is fitted, so folds are fixed test chunks of the sample (21-day embargo moot); fold test is only a stability check.
- V2 and V3 have identical Sharpe/CI by construction (V3 = 0.5 x V2); V3 only changes drawdown and worst day, and still fails maxDD (-55.6%).
- Settle prices are the executable proxy; no bid/ask beyond the 0.05 pt tick, no margin, no financing beyond T-bill on all equity. Contract with a missing settle: 0 cases.
- Sample is 13 years, ~1 stress regime each of 2015/2018/2020; the z values are far below 3.727 and the CIs include 0, so there is no evidence of excess return over cash.
- 2026 sample ends 2026-09-15 because M4 is required; the 2026-12 contract file ends 2026-12-11.
- One tool note: neo reported the page it closed (241) as not agent-opened; it was returned by my own tabs-new call. Pages 2-21 and older were not touched.
Files: HYPOTHESES.md, run.py, test_causality.py, results.json, run_output.txt, fetch.py, probe.py, data_cboe/ (168 CSV + MANIFEST.json).

