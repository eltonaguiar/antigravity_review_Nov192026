# Round 3 crypto: R3-04 / R3-05 / R3-06 RESULT

Paper only. Pre-reg: ROUND3_PREREG.md + HYPOTHESES.md (this dir, written before the run). Source: run_output.txt, results.json. Tests: `python test_causality.py` -> Ran 9 tests, OK.
Window: 10 pairs, 2020-09-01..2026-12-12 (2294 d); walk-forward OOS 2022-09-01..2026-12-12 (1564 d, 5 folds, 21d embargo). 20bp/side (2x = 40bp). Cash = DTB3/100/252 lagged 1d.
Deciding benchmark: EW of 10, monthly rebalance, same costs. Program z threshold 3.6735 (N=209). Block bootstrap 2000, block 10d; z = Sharpe diff / bootstrap SE.

## Recomputed EW drawdown bar (Amendment 6)
EW monthly-rebal 20bp: full-window maxDD -75.6%, OOS maxDD -70.8%. EW entry-only buy-hold 20bp: full -85.3%, OOS -77.5%. Daily-free EW full -76.5%. BTC B&H -76.6%.
So the "~75%" from memory matches the monthly-EW full-window figure; the entry-only B&H is worse (-85%).

## Funding usable window (no imputation; window needs all N days present)
Daily-window start 2020-09-01 is after every perp listing except SOL (funding from 2020-09-13). fund7d/basis7d valid from 2020-09-07 (SOL 2020-09-19/20), fund14d from 2020-09-14 (SOL 2020-09-26).
R3-06 gate active (180 valid L-day values) from 2021-03-01 (L=3) / 2021-03-05 (L=7); SOL 2021-03-13 / 03-17. Before that weight is 0.10. All of this is before the OOS start (2022-09-01).
A symbol with an incomplete window is ineligible that week (not imputed); fewer than k eligible means hold what exists, rest T-bill. Only SOL's first ~3 weeks hit this.

## Verdicts (OOS, per-fold train-selected variant, vs monthly-EW)
| Hyp | Verdict | OOS net Sharpe / EW | Sharpe diff [95% CI] | z | OOS ret / EW | maxDD / EW | folds+ | 2x diff [CI], 2x ret vs EW2x | ann. turnover | trade days |
|---|---|---|---|---|---|---|---|---|---|---|
| R3-04 | NO-IMPROVEMENT | 0.579 / 0.573 | +0.006 [-0.333, +0.320] | 0.04 | +108.1% / +101.5% | -70.0% / -70.8% | 3/5 | -0.045 [-0.307, +0.219]; +80.6% vs +99.6% | 27.1 | 223 |
| R3-05 | NO-IMPROVEMENT | 0.251 / 0.573 | -0.322 [-0.659, 0.000] | -1.88 | -16.9% / +101.5% | -74.2% / -70.8% | 1/5 | -0.526 [-0.870, -0.195]; -53.3% vs +99.6% | 67.0 | 223 |
| R3-06 | NO-IMPROVEMENT | 0.422 / 0.573 | -0.151 [-0.354, +0.049] | -1.46 | +45.7% / +101.5% | -64.0% / -70.8% | 2/5 | -0.155 [-0.359, +0.045]; +43.3% vs +99.6% | 1.9 | 103 |
None reaches the +0.10 Sharpe margin, the CI-excludes-0 bar, or z >= 3.67. None is PASS or CANDIDATE-EXPLORATORY.

## Kill rules
- R3-04: FIRED (diff +0.006 < +0.10; 2x net ret +80.6% < EW2x +99.6%).
- R3-05: FIRED (same two conditions). Gross is positive (OOS gross ret +47.6%, gross Sharpe 0.458) but net is -16.9%: cost drag 64pp at 1x, 100pp at 2x. Turnover 67x per year.
- R3-06: Sharpe branch FIRED (-0.151 < +0.10). DD branch NOT fired (-64.0% vs EW -70.8%, shallower). Vs entry-only buy-hold the diff is +0.007, z 0.04 (also < +0.10). Cost drag is only 2.4pp; the gate just gives up return (+45.7% vs +101.5%).

## Notes and caveats
- R3-04 selection was stable (k5_fund14d in 3 of 5 folds), but the OOS gain over EW is nil. Full-window side table (information only, not a result) shows net Sharpe 0.81-1.09 vs EW 0.91; fund14d variants were best in sample, which did not carry into OOS.
- R3-04 opposite sign (highest funding), sensitivity only: Sharpe diff -0.166 [-0.388, +0.028], z -1.54, ret +28.1%, folds+ 1/5. Not a pass route, and weaker than the hypothesised sign.
- The R3-04 PASS-relevant comparison to entry-only B&H is +0.165 (CI -0.295..+0.611, z 0.71), still far under z 3.67. Beating B&H mostly reflects B&H lacking rebalancing.
- 2x kill used the EW at 2x cost (per HYPOTHESES.md). Against the EW at 1x the 2x strategy is worse still (R3-04 -20.9pp).
- Cash accrues /252 per calendar day (per Amendment 1) though crypto trades 365 d; this slightly overstates cash for T-bill-holding strategies, which did not change any verdict.
- Fixed in test before final run: funding settlements carry ms jitter (e.g. 00:00:00.004); a causality test showed truncation changed a value. Settlement times are now rounded to the minute. Tests pass after.
- Survivorship: the 10 pairs are today's large survivors. Rank ties on baseline funding (0.0001) are broken by symbol order.
- DSR prob at N=209 for the OOS series: R3-04 0.054, R3-05 0.011, R3-06 0.029 (all far below 0.95).

## Files
HYPOTHESES.md, run.py, test_causality.py, results.json, run_output.txt, RESULT.md (this dir). Nothing committed or pushed; round 1/2 files untouched.
