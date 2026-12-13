# BOND ETF result: NO-IMPROVEMENT (2026-12-13)
Data: Yahoo chart adjclose (total return, distributions included), cached CSVs + SHA-256 in results.json. Common window 2007-12-19..2026-12-11 (EMB inception limits it; HYG 2007-04, MUB 2007-09, BND 2007-04, others 2002-2003). OOS (5 expanding folds, 21d embargo): 2011-12-19..2026-12-11.
Universe SHY IEF TLT AGG LQD HYG TIP MUB EMB BND. N=14 variants (Bonferroni alpha 0.0036). Costs 3bp/side, 2x=6bp. Cash earns 0 (understates de-risked variants; conservative caveat). Signals at close t, trade close t+1.

| OOS (train-selected per fold) | Sharpe | Ann ret | MaxDD |
|---|---|---|---|
| Strategy net | 0.366 | 1.15% | 12.1% |
| Strategy gross | 0.428 | 1.36% | 11.9% |
| Strategy net, 2x cost | 0.304 | 0.95% | 12.4% |
| EW same-universe buy-hold (decides) | 0.463 | 2.32% | 19.1% |
| AGG alone | 0.409 | 1.87% | 18.4% |

Sharpe diff vs EW, block bootstrap (21d, 2000): 95% CI [-0.366, +0.184]; Bonferroni CI [-0.501, +0.307]; 2x cost CI [-0.430, +0.122]. Deflated Sharpe prob 0.77 (not significant by itself, strategy Sharpe is below benchmark anyway).
Folds with positive excess return: 2 of 5. Selected per fold: TREND_210, TREND_210, TREND_210, VOLTGT_0.03, TREND_126. Decisions (trading days with turnover): 1421.

Pass criteria: Sharpe CI excludes 0 FAIL; net return >= EW FAIL; maxDD <= EW+5pp pass (lower DD); survives 2x FAIL; >=3 folds positive FAIL; >=100 decisions pass.
Verdict: NO-IMPROVEMENT. Strategies lowered drawdown (12% vs 19%) but gave up more return than risk; Sharpe lower than EW. Credit-regime variants were worst (full-OOS Sharpe 0.20); best single variant by OOS Sharpe was VOLTGT_0.03 (0.56) but that is post-hoc, not a result.

Caveats: ETF proxies only; ~15y OOS in a falling-then-rising-rate regime, few independent regime episodes; Sharpe uses 0% cash; EW benchmark daily-rebalanced with no cost (slightly favourable to benchmark); survivorship: fixed current liquid ETF list. Comparison to audit3 BOND PF 0.6434 n=36 / intrabar PF 0.2925 n=43 is indicative only (different metric); this EW benchmark is far more informative than those signal-pick bars.
Verification: `python test_causality.py` -> "causality OK" (all 14 weight functions truncated and recomputed equal; execution lag checked). `python run.py [--offline]` reproduces.
