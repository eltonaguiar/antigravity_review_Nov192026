# R6-02 RESULT: COT managed-money (disaggregated) on commodity ETFs
VERDICT: NO-IMPROVEMENT (z = -0.05 vs 3.727; protocol bar failed; kill rules fired). Paper research only.

Data: CFTC Socrata 72hh-3qpy (plain HTTPS, paged $limit/$offset, 6 contract codes, 6,420 rows, 2006-06-13..2026-12-08), cached
round6_cot\raw_cot_disagg.json.gz (177 KB, only needed columns), SHA-256 b6fa72650b67ac412cc67bcc0faabc37aa0d9bb8ba9a9f15aba5ad8677c30005.
DEVIATIONS (see HYPOTHESES.md): (1) disaggregated report has NO financial futures: FXE, FXY, SPY, QQQ dropped -> 6 ETFs GLD SLV USO UNG CPER DBA;
(2) dataset has no comm_positions_* columns: commercial hedger = prod_merc (producer/merchant) long-short; (3) CPER prices from cot\cache_CPER.csv.
Lag: Tuesday as-of usable Monday (+6d), lib adds one more day (conservative). Unit-tested.

Walk-forward (lowvol_lib.run_class, 5 expanding folds, 21d embargo, 5bp/side, 2000 bootstrap, 21d blocks), sample 2012-02-10..2026-12-11, OOS 2017-04-20..2026-12-11.
| OOS pooled | Sharpe | total ret | maxDD |
| strategy gross | 0.558 | 0.698 | -25.2% |
| strategy net 5bp | 0.413 | 0.461 | -25.3% |
| strategy net 10bp (2x) | 0.380 | 0.375 | -25.3% |
| EW 6 ETFs monthly 5bp | 0.422 | 0.761 | -32.9% |
SPY OOS Sharpe 0.798 (side number).
Sharpe diff net = -0.009, CI95 [-0.339, 0.336], SE 0.174, z = -0.05 (bar 3.727). 2x: -0.040, CI [-0.322, 0.258], z -0.27. Gross diff +0.134, CI [-0.26,0.547], z 0.65.
Folds (test excess return vs EW): 1 M1 +0.102 | 2 M1 -0.168 | 3 M1 -0.135 | 4 M3 -0.003 | 5 M3 +0.019 -> 2/5 positive (need 3).
Variants (OOS window, net): M1 Sh 0.362 ret 0.368 dd -25.3% turn 3.7/yr | M2 0.375 / 0.411 / -22.1% / 5.6 | M3 0.570 / 0.756 / -21.0% / 11.6 | M4 0.472 / 0.469 / -22.1% / 2.6.
Protocol checks: CI>0 FAIL; return>=EW FAIL (0.461 vs 0.761); maxDD ok (PASS, shallower); 2x FAIL; folds>=3 FAIL; decisions>=100 ok.
Kill rules: Sharpe diff<0.10 FIRED; folds<3 FIRED; 2x-cost return<EW FIRED; maxDD worse by >5pp not fired.
Reading: managed-money positioning adds nothing after 5bp over simply holding the 6 ETFs; the shallower drawdown comes from cash-holding, not skill (M3 turns over 11.6x/yr).
Caveats: 4 trials (program N=258); selection is per fold on train only; ETFs are not the futures (roll drag, tracking); only 6 assets, so few independent bets.
Tests: test_causality.py 5/5 pass (publication lag, truncation, cash accrual, cost charge, weight sum). Command: python run.py --offline

