# CRYPTO result: NO-IMPROVEMENT (pre-registered N=24, daily, 10 Binance USDT pairs, 2020-09-01..2026-12-12)

Verdict: the walk-forward-selected strategy has a higher OOS Sharpe and return than EW buy-and-hold, but the paired block-bootstrap
95% CI on the Sharpe difference includes 0 at both 1x and 2x costs. Pass bar not met.

| OOS 2022-09-01..2026-12-12 (1564d, 5 folds) | net 1x (20bp/side) | net 2x (40bp/side) | EW B&H |
|---|---|---|---|
| Sharpe | 0.804 | 0.722 | 0.415 |
| Sharpe diff vs EW, 95% CI | +0.389 [-0.335, +1.098] | +0.307 [-0.419, +1.020] | - |
| Total return | +189.9% | +150.3% | +29.3% |
| Max drawdown | -39.9% | -42.2% | -77.5% |
| Folds with positive excess return | 4 of 5 | 3 of 5 | - |
| Deflated Sharpe probability (N=24) | 0.376 | 0.313 | - |

Checks: return >= EW yes; DD within EW+5pp yes; folds >=3 yes at both costs; >=100 decisions yes (908 days with turnover,
includes drift rebalancing, so not 908 independent decisions); Sharpe CI excludes 0: NO. DSR below 0.95. Bonferroni alpha = 0.05/24.

Selection: train-only max Sharpe picked V21 (full EW when BTC > SMA100, else cash) in every fold. Fold net excess return:
+3.3pp, -85.9pp (2023-24 bull, EW +170.5%), +28.0pp, +39.8pp, +38.3pp. Gain is mostly drawdown avoidance (2022, 2025-26 bear legs).
Gross vs net for V21 full window: Sharpe 1.504 gross, 1.440 net, 1.376 at 2x; turnover 16 per year.

Full-window numbers are IN-SAMPLE and informational only (best-of-24 on the test data is not a result): EW B&H Sharpe 0.768,
return +555%, DD -85%; daily-rebalanced EW gross Sharpe 0.895; BTC B&H Sharpe 0.671. Most trend variants (SMA50/100, EMA, Donchian,
BTC regime100) show net Sharpe 0.97-1.44 versus 0.77 for B&H. Cross-sectional momentum (net Sharpe 0.75-0.94, turnover 19-40 per year) and
vol targeting (0.84-0.87) did not clearly beat the EW benchmark; SMA200 and BTC regime200 were worse (0.44, 0.54).

Caveats
- Survivorship: universe is today's liquid survivors (no delisted coins); inflates both benchmark and strategies.
- Only ~6.3 years and effectively one crypto cycle structure; trend following wins mostly by sitting out 2022 and 2025-26 declines. Bootstrap
  CI is wide because of the short OOS sample (~4.3 years). The point estimate is encouraging; it is not statistically established.
- Strong selection concentration (V21 chosen every fold) and V21 is a single SMA length; SMA200 neighbor does badly, so the edge is parameter-sensitive.
- Cost model is flat bp on turnover; no funding/borrowing, cash earns 0, daily close execution assumed.
- Comparison to audit3 CRYPTO PF 0.8118 / intrabar 0.9772 is indicative only (those are signal-pick PFs, not portfolio Sharpe).
- 4h bars not tested.

Files: HYPOTHESES.md, run.py (`python run.py --offline`), test_causality.py, results.json, cached *_1d.csv (SHA-256 in results.json).
