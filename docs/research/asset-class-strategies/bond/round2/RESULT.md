# BOND round 2 (cash-yield correction): NO-IMPROVEMENT (2026-12-13)
Round-1 NO-IMPROVEMENT verdict survives. The cash=0 artefact is real but not decisive: it flatters nothing here, it only moves the trend/vol/drawdown variants closer to the benchmark.

Data: round-1 ETF adjclose CSVs (10 ETFs, 2007-12-19..2026-12-11) + FRED DTB3 and DGS10 (fetched via browser because plain HTTP to FRED timed out; copied from data_fred/).
SHA-256 (matches MANIFEST.json, recorded in results.json): DTB3 30adddcb...25548, DGS10 d224ca41...8d212d.
Cash = DTB3/100/252, ffill past-only, lagged 1 business day; avg OOS cash yield 1.70%/yr. Residual (1 - weights) accrues it; no cost on cash.
Pre-registration unchanged: 14 round-1 variants untouched + 3 new (TERMSPREAD, CREDIT_TB_100, TREND_EW_MOM63); N=17 (Bonferroni alpha 0.0029, DSR at N=17).
Folds identical to round-1 (5 expanding, 21d embargo; OOS 2011-12-19..2026-12-11). 3bp/side, 2x = 6bp, next-bar execution.

| OOS, train-selected per fold | Sharpe | Ann ret | MaxDD |
|---|---|---|---|
| Strategy net (T-bill cash) | 0.605 | 1.94% | 7.2% |
| Strategy gross | 0.691 | 2.23% | 7.2% |
| Strategy net, 2x cost | 0.519 | 1.66% | 7.7% |
| EW monthly-rebal WITH costs (DECIDES) | 0.458 | 2.28% | 19.1% |
| EW daily-rebal free (round-1 style) | 0.463 | 2.32% | 19.1% |
| AGG alone | 0.409 | 1.87% | 18.4% |
Selected per fold: TREND_210, TREND_210, TREND_210, TREND_126, TREND_126. Decisions 942.

Sharpe diff vs deciding benchmark (block 21d, 2000): 95% CI [-0.214, +0.539]; Bonferroni(17) CI [-0.393, +0.728]; 2x-cost CI [-0.306, +0.455]; vs daily-free [-0.221, +0.536]. DSR prob 0.857.
Pass bar: Sharpe CI excludes 0 FAIL; net return >= EW FAIL (1.94% vs 2.28%); maxDD <= EW+5pp pass (7.2% vs 19.1%); survives 2x FAIL (CI contains 0); excess return positive in >=3 folds FAIL (2 of 5: folds 0 and 3); >=100 decisions pass.
Both benchmarks agree (monthly-with-costs decides; it is ~0.005 Sharpe below the free daily one, so round-1's favour to the benchmark was tiny).

## Artefact quantification (14 round-1 variants, OOS window, net Sharpe, variant-level not selected)
Cash=0 -> T-bill: TREND_126 0.489->0.668, TREND_210 0.445->0.604, VOLTGT_0.03 0.561->0.767, VOLTGT_0.05 0.446->0.504, DDGUARD_0.03 0.457->0.644, DDGUARD_0.05 0.456->0.603. XSMOM (6) and CREDIT_50/100 are unchanged (always invested, so no cash leg).
Benchmark Sharpe 0.458. Variants beating it: 3 with cash=0, 7 with T-bill. Sign flips vs benchmark: 4 of 14 (TREND_210, VOLTGT_0.05, DDGUARD_0.03, DDGUARD_0.05). Pre-registered ARTEFACT-CONFIRMED needed a pass or >=7 flips; 4 < 7 and the pass bar fails.
New variants (T-bill cash): TERMSPREAD 0.171, CREDIT_TB_100 0.251, TREND_EW_MOM63 0.609 (cash=0: 0.086, 0.139, 0.413). Only the last is above benchmark; none selected.

## Difference from the coordinator's SHY-proxy check
SHY proxy: strategy Sharpe 0.508 vs EW 0.463. Real T-bill: 0.605 vs 0.458, a larger gap in the strategy's favour, but the CI still contains 0 and net return is still below EW, as in the proxy. Round-1 (cash=0) was 0.366.

Interpretation: the strategy's Sharpe now exceeds the benchmark's (0.605 vs 0.458) because it holds low-vol cash at ~1.7% with 7% drawdown, but it earns 0.34pp/yr less than EW, and the Sharpe edge is not statistically distinguishable from 0 over ~15y of one rate regime. A lower-risk strategy, not a demonstrated better one.

Caveats: ETF proxies, fixed current liquid list (survivorship); OOS is one falling-then-rising-rate cycle; best variants (VOLTGT_0.03 0.767, TREND_126 0.668) are post-hoc and not results; benchmark kept at 1x cost for the 2x test; avg cash yield is dominated by 2022-26 and near-zero 2012-15, so the correction helps late folds most. Comparison to audit3 BOND PF 0.6434 / intrabar 0.2925 is indicative only (signal-pick PF, different metric).
Verification: `python test_causality.py` -> "causality OK", "all tests OK" (3 new weight fns, cash and term-spread series truncation-causal, 1-day lag, cash accrues positively when out of market and is zero with cash=0, monthly benchmark costs and causality). `python run.py --offline` reproduces results.json.
