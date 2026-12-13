# RESULT: EQUITY and ETF, daily bars, walk-forward vs same-universe EW

**Verdict: NO-IMPROVEMENT for both sub-universes.** N = 14 pre-registered variants (HYPOTHESES.md, none added). Paper only.
Data: Yahoo adjusted close, 2005-01..2026-12-11 (Stooq tried once, needs JS/key, dropped). SHA-256 per CSV in results.json.
Test window 2010-01-04..2026-12-11 (5 expanding folds, train on prior data, 21-day purge, selection by train net Sharpe).
Execution: month-end signal, trade at next close, earn from the day after (unit-tested). Cost 5 bp/side (also 10 bp, 0 bp). ~200 monthly decisions.

| (test window, net 5bp) | Sharpe | Total return | MaxDD |
|---|---|---|---|
| EQUITY (38 tickers) EW monthly-rebal | 0.994 | +1139% | -33.1% |
| EQUITY walk-forward selected | 0.957 | +608% | -18.4% |
| ETF (14) EW | 0.832 | +510% | -29.6% |
| ETF walk-forward selected | 0.525 | +143% | -28.1% |
| SPY buy-hold (same window) | 0.825 | +750% | -33.7% |

Sharpe diff (selected - EW), block bootstrap (21d, 2000): EQUITY -0.037 CI [-0.34, +0.29]; ETF -0.307 CI [-0.50, -0.10].
Folds with positive excess return: EQUITY 0/5, ETF 0/5. Selected variant per fold: equity MKT_MA200 then MKT_MA150 x4;
ETF TREND_MA100_SHY x3, DD_15, TREND_MA200_SHY.
2x cost (10 bp): EQUITY 0.951 vs 0.992 (return 598% vs 1133%); ETF 0.575 vs 0.831, CI [-0.44,-0.07]. Still fails.
Gross (0 bp): EQUITY 0.963 vs 0.996; ETF 0.805 vs 0.833 (CI spans 0). Costs are not the cause; no gross edge.
Bonferroni alpha = 0.05/14 = 0.0036. DSR (equity 1.000, ETF 0.948) is the probability the selected Sharpe beats the
zero-skill expected max of 14 trials; it is NOT a test against EW and does not rescue a Sharpe below EW.

Pass-bar checks (both universes): Sharpe CI excludes 0 in favor: FAIL; return >= EW: FAIL; maxDD <= EW+5pp: pass (de-risking
cuts drawdown: equity -18% vs -33%, ETF about -28% vs -30%); survives 2x: FAIL; >=3 positive folds: FAIL; >=100 decisions: pass.

Fixed-variant info (not selections, net 5bp, Sharpe/return): equity MOM_126_top33 0.92/+1243% and MOM_252 0.91/+1235% beat EW
return (EW 1139%) but Sharpe is below EW and fold-1 excess was about -23%, and the strategies were not train-selected, so they
count as nothing. Best equity Sharpes: TREND_MA200_SHY 1.04, MKT_MA150 1.04 (return 400%/683%, far below EW).
No ETF variant beat EW Sharpe 0.832 (best TREND_MA200_SHY 0.84, return 248% vs 510%).

Interpretation: trend/de-risk rules cut drawdown but gave up much more return (cash drag in a bull-heavy 2010-2026 window,
rf = 0 for all). Momentum ties EW at best. The walk-forward selector favoured defensive variants because the 2005-2009 train
window includes the GFC; that regime preference did not transfer.

Indicative comparison to audit3 pick PFs (EQUITY 1.0418/972, ETF 0.9868/593; intrabar EQUITY 1.1507/422, ETF 0.0796/75):
not comparable (portfolio Sharpe vs signal-pick PF). Plainly: no portfolio-level improvement over a free EW holding.

Caveats: SURVIVORSHIP - fixed 2026-hindsight list of 38 surviving mega-caps (all 38 listed tickers had history, none dropped); inflates EW and momentum levels in both arms, cannot be corrected here. Sharpe uses rf=0; no taxes; no
shorting or leverage; adjusted-close Yahoo data; monthly rebalance only; a different test window or ex-GFC train could differ.
ETF universe starts GLD late 2004 (needs lookback, early NaNs treated as ineligible). Month-end flag uses the calendar only.

Reproduce: `python run.py --offline` (cache/ CSVs), `python test_causality.py` (3 tests PASS).
Files: HYPOTHESES.md, run.py, test_causality.py, results.json, RESULT.md, cache/.

