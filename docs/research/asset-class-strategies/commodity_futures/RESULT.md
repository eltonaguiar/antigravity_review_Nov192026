# RESULT: COMMODITY / FUTURES - verdict NO-IMPROVEMENT (both universes)
Paper research only. Walk-forward, 5 expanding folds, 21d embargo, N=16 pre-registered variants (HYPOTHESES.md), 5bp/side (and 10bp).
Benchmark = equal-weight monthly-rebalanced same universe, same costs. Cash earns 0.

| OOS (net 5bp) | Sharpe | Total ret | MaxDD |
|---|---|---|---|
| COMMODITY ETF strategy (2019-09..2026-12) | 0.517 | 51.8% | -24.9% |
| COMMODITY ETF EW (GLD SLV USO UNG DBA DBB CPER PDBC) | 0.566 | 84.1% | -30.5% |
| FUTURES strategy (2011-05..2026-12) | 0.450 | 88.5% | -28.6% |
| FUTURES EW (11 Yahoo =F series) | 0.552 | 172.2% | -32.4% |

Sharpe diff (strategy-EW): ETF -0.049, 95% CI [-0.48, +0.47]; futures -0.102, CI [-0.27, +0.06]. Bonferroni (0.05/16) CIs wider, both include 0.
2x cost: ETF 0.491 vs 0.558; futures 0.435 vs 0.542 (still below EW). Deflated Sharpe prob: ETF 0.58, futures 0.30 (not significant).
Folds with positive excess return: ETF 2/5, futures 1/5 (need >=3). Single-index: see results.json (GLD / ES=F).
Selected per fold: ETF mostly tsmom_lf_252, donchian_200 once; futures voltgt_10/invvol/voltgt_15.
Criteria failed: (a) CI includes 0, (b) return < EW, (d) 2x, (e) folds. Passed: drawdown (lower DD, but also lower exposure/return).
Gross vs net and every variant/fold are in results.json.

## Caveats
- Trend/vol-targeting cut drawdown ~5pp but gave up more return; this is de-risking, not alpha.
- Futures: Yahoo =F continuous series are roll-spliced and UNADJUSTED; roll gaps appear as fake returns, roll/carry yield is absent. CL negative price days (Apr 2020) returns set to 0. Treat futures as weak evidence; ETF result is primary. ETFs (USO, UNG) carry their own roll drag in adjclose, real for investors.
- Stooq: gc.f returned a JS-gated HTML page, no CSV; dropped (not Yahoo-style retried to loop). Data source: Yahoo chart endpoint; first attempt used range=max which silently returned monthly bars, caught by day-count (146), fixed with period1/period2 and re-run (not a source failure).
- ETF window short (PDBC from 2014-11): OOS ~7.2y, few independent regimes. Survivorship: fixed liquid list, no delisted funds.
- "oos_decisions" counts days with any turnover (includes drift rebalancing), so overstates independent decisions; real independent signal flips are far fewer.
- No borrow/financing cost on shorts or leverage (vol-target is de-lever only, cap 1.0); cash at 0% understates T-bill carry for flat positions (hurts strategies slightly).
- Peer PF stats (futures intrabar 1.2623 n=100; commodity 1.0498 n=251) are signal-pick PFs, not Sharpe: indicative only, not comparable and not confirmed here.
Reproduce: `python run.py --offline`; `python test_causality.py` (2 tests OK).
