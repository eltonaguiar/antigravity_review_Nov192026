# RESULT - ROUND 5 overlays: COMMODITY / FX / CRYPTO (paper research; risk objective, NOT alpha)
Run: `python run.py --offline` (6 studies x net/2x/gross, B=2000, block 21). `python test_causality.py` -> ALL PASS (5 tests). Program N=242, Bonferroni z=3.7108.
Data: all 14 files present (no blockers). UNG INCLUDED (4946 rows from 2007-04-18, adequate; it sets the commodity common start). ETH from 2017-11-09 (EW of available coins; its R_T slot is T-bill until 210 obs).
Eval starts after the 210-day SMA warm-up: COMMODITY 2008-02-15, FX 2007-12-12, CRYPTO 2015-04-15 (crypto annualised 365, 20bp/side; last partial bar dropped).
Periods: (a)/(b) and (c) each use the protocol folds (first 35% of the period = train, 5 expanding test folds, 21d embargo, B2 w from train only), so metrics are on each period's own OOS 65%.
Pre-2010 is short (2008-02..2009-12 = 309 OOS days commodity, 337 FX): weak evidence. CRYPTO (a)/(b) = earlier/later half of the sample (split 2021-02-12), not pre/post-2010.
Sharpe is raw (cash included in returns), as lib. B2 ignores the cost of holding constant w (favours B2). B2 w: commodity R_T ~0.57, R_V ~0.75; FX R_T ~0.6, R_V ~0.99 (vol target rarely binds -> overlay == B1); crypto R_T ~0.75, R_V ~0.25.

## Sharpe diff overlay-B2 [95% CI], z ; maxDD overlay / B2 ; P(overlay DD shallower)
| study | (a) | (b) | (c) |
|---|---|---|---|
| COMM R_T | +1.30 [-0.40,+2.72] z1.66; -6.1%/-22.1%; P .992 | +0.02 [-0.35,+0.44] z0.11; -22.8%/-18.9%; P .288 | +0.25 [-0.17,+0.69] z1.14; -22.8%/-31.9%; P .557 |
| COMM R_V | +0.53 [-0.05,+1.03] z1.89; -11.0%/-15.9%; P .869 | -0.01 [-0.14,+0.11] z-0.22; -26.9%/-31.0%; P .541 | -0.09 [-0.21,+0.04] z-1.37; -45.4%/-40.3%; P .041 |
| FX R_T | +0.98 [-1.02,+2.93] z0.97; -4.5%/-14.7%; P .938 | -0.20 [-0.59,+0.21] z-1.00; -8.5%/-12.4%; P .269 | +0.01 [-0.42,+0.44] z0.04; -8.5%/-17.4%; P .644 |
| FX R_V | +0.16 [+0.06,+0.28] z2.83; -14.3%/-15.7%; P .902 | -0.00 [-0.006,+0.004] z-0.08; -21.8%/-21.8%; P .584 | -0.005 [-0.010,+0.000] z-1.78; -29.9%/-29.4%; P .000 |
| CRYPTO R_T | +0.43 [-0.29,+1.21] z1.11; -59.9%/-84.3%; P .952 | -0.32 [-0.99,+0.33] z-0.91; -60.2%/-54.8%; P .280 | -0.10 [-0.57,+0.37] z-0.40; -60.2%/-64.6%; P .543 |
| CRYPTO R_V | -0.19 [-0.68,+0.32] z-0.75; -34.2%/-38.5%; P .559 | -0.23 [-0.60,+0.11] z-1.26; -26.8%/-21.5%; P .002 | -0.16 [-0.49,+0.16] z-1.00; -28.0%/-27.1%; P .076 |
CAGR overlay vs B2 (a)/(b): COMM R_T +10.1%/-9.8% & +6.2%/+5.0%; COMM R_V +3.7%/-4.8% & +5.7%/+6.1%; FX R_T +4.4%/-3.1% & -0.2%/+0.6%; FX R_V +3.9%/+2.0% & -0.8%/-0.8%;
CRYPTO R_T +177%/+138% & -2.0%/+10.8%; CRYPTO R_V +30.9%/+47.1% & +6.0%/+8.1%.

## Verdicts (OBJ-S / OBJ-R)
- COMMODITY R_T: NO-IMPROVEMENT / NO-IMPROVEMENT. (a) strongly shallower (P .992) but (b) deeper (-22.8 vs -18.9) -> OBJ-R kill fires; 3/5 folds +; z 1.14 << 3.71; fails 2x.
- COMMODITY R_V: NO-IMPROVEMENT / NO-IMPROVEMENT. folds + 2/5; full-period diff negative, DD deeper in full sample (P .041).
- FX R_T: NO-IMPROVEMENT / NO-IMPROVEMENT. (a) P .938 (<.95), (b) diff -0.20; 2/5 folds.
- FX R_V: NO-IMPROVEMENT / NO-IMPROVEMENT. The 15% target almost never binds on FX ETFs (w~0.99): overlay ~ B1. (a) CI excludes 0 (+0.16) but (b) is exactly zero and (c) slightly negative.
- CRYPTO R_T: NO-IMPROVEMENT / NO-IMPROVEMENT. Earlier half shallower (P .952, CAGR higher) but later half deeper and CAGR below B2 (-2% vs +10.8%): kills fire in half (b).
- CRYPTO R_V: NO-IMPROVEMENT / NO-IMPROVEMENT. Negative Sharpe diff in both halves; later half DD deeper (P .002); folds + 1/5.
No study is PASS / CANDIDATE-EXPLORATORY / RISK-OVERLAY-CANDIDATE. Disjoint-period agreement fails in every study.

## Other numbers (full OOS, net)
Diff vs B1 (z): COMM R_T +0.34 (1.56), COMM R_V -0.03 (-0.45), FX R_T +0.21 (0.97), FX R_V 0.00 (0.01), CR R_T -0.08 (-0.35), CR R_V -0.04 (-0.23).
Folds positive vs B2 (c): 3,2,2,1,2,1 (order COMM T,V, FX T,V, CR T,V). 2x-cost (c) diff vs B2: +0.24, -0.10, 0.00, -0.007, -0.10, -0.22; no CI lower bound > 0.
Turnover/yr: COMM 1.8/4.7, FX 2.3/0.7, CR 2.5/5.3 (R_T/R_V). Time in market: COMM R_T 0.90, FX R_T 0.75, CR R_T 0.68, R_V 1.0 (always partly invested).
CAGR cost drag (gross-net): 0.1%/0.2% COMM, 0.05%/0.01% FX, 0.6%/1.2% CRYPTO. Calmar ov/B2 (c): COMM R_T 0.24/0.07, R_V 0.03/0.06, CR R_T 0.38/0.45, R_V 0.42/0.53.
Bear window 2007-09: commodity evaluation begins 2008-02-15 (warm-up), so only partly covered; period (a) is that window (commodity R_T DD -6.1% vs B2 -22.1%, but a one-bear sample; 2000-02 has no data).
## Caveats
Timing convention is mine (weight for day u uses info through u-1; stated in HYPOTHESES.md). R_V 20d vol on a daily-rebalanced EW portfolio. Fold-in-period design means (a)/(b) use only 65% of the period. Short pre-2010 samples give wide CIs. Survivorship: fixed ETF list, ETFs exist only post-listing.
Files: HYPOTHESES.md, run.py, test_causality.py, results.json, RESULT.md (this dir). No git actions.
