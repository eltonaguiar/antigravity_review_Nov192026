# ROUND 2 HYPOTHESES (pre-registered 2026-12-13 BEFORE any round-2 run)

Why: round-1 held flat/de-risked capital at 0% cash (same artefact as BOND). Re-test with T-bill cash.
Round-1 files are untouched; round-2 imports round-1 `run.py` (data loaders, 16 variant weight functions, bootstrap, DSR) unchanged.

PRIMARY evidence = COMMODITY ETFs (GLD SLV USO UNG DBA DBB CPER PDBC, adjclose). PDBC starts 2014-11 so the OOS (last 60% of
dates, 5 folds) is only ~7y: few regimes, low power. Futures (11 Yahoo =F, roll-spliced, unadjusted) are SECONDARY, reported only.

Cash: FRED DTB3 (data_fred/DTB3.csv), '.' = missing. Daily cash return = rate/100/252. Forward-fill using only past data,
then lag one business day (cash earned on day t uses the rate known at close t-1). Dates before 2004-01-02 have no rate -> 0 (disclosed; futures train only).
Cash weight on each day = max(0, 1 - sum|w|) of the held target weights (long/short books: gross exposure counts; no short rebate).
Cash earns the rate with no trading cost. Costs: 5bp/side on risky-asset turnover (as round 1), and 10bp (2x). Execution: weights shift 1 day (as round 1).

N = 19 trials:
- The SAME 16 round-1 variants, unchanged, no retuning (tsmom_lf 21/63/252, tsmom_ls 21/63/252, ma 100/200, csmom 63/252,
  voltgt 10/15, donchian 55/100/200, invvol), now with cash = T-bill.
- 3 NEW:
  (a) tb_invvol_trend12: 60d inverse-vol weights over all assets (monthly rebalance), each asset held only while its 252d return > T-bill compounded
      return over the same 252d; otherwise its weight goes to cash.
  (b) tb_invvol_trend6: same, 126d.
  (c) tb_voltgt10_trend12: EW weights (monthly) x 252d trend filter (same rule as (a)); scaled by min(1, 10%/ annualised 60d realised vol of that
      unscaled portfolio); gross capped at 1.0; remainder in cash.
Nothing further will be added; if added, N is incremented and disclosed.

Benchmark that decides: equal-weight, monthly rebalance, same ETFs, 5bp costs (fully invested, so cash-independent). Also reported: EW daily-rebalanced with zero cost, and GLD.
Validation: as round 1. Expanding walk-forward, first 40% of dates initial train, remaining 60% in 5 equal test folds, selection of the best NET Sharpe
variant of all 19 on train data ending 21d before test start (purge/embargo 21d). OOS stream = concatenated selected-variant test returns.

Pass bar (all): paired block bootstrap (21d, 2000) of Sharpe(strat)-Sharpe(EW) 95% CI lower > 0 (Bonferroni alpha=0.05/19 also reported);
net total return >= EW; maxDD <= EW maxDD + 5pp; Sharpe diff > 0 and return >= EW at 2x cost; positive excess return in >= 3 of 5 folds;
>=100 decisions (days with turnover, overstated, as in round 1). Deflated Sharpe with N=19.
Verdict labels: PASS; NO-IMPROVEMENT (fails bar with T-bill cash and artefact is immaterial); ARTEFACT-CONFIRMED (round-1 conclusion changes materially
because of cash: >=1 sign flip of OOS-window Sharpe-vs-EW among the 16 round-1 variants, or the walk-forward outcome moves across the bar).
Artefact quantification: per round-1 variant, OOS-window (post first 40%) net Sharpe with cash 0 vs T-bill; flips = variants whose sign of (variant - EW) differs.
Sharpe is on total returns (not excess over cash), as in round 1.
