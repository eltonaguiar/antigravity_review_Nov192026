# H-273 — Does a change in volatility predict price direction? (2026-12-01)

**Verdict: NO.** 140 tests, 0 survive BH-FDR. This is the sixth independent rejection of
price-direction prediction in the estate. The one test that clears a net Sharpe of 1.0 is a
93%-long beta curve, not a direction signal.

## Design

- Assets: SPY, QQQ, BTC-USD, ETH-USD, GLD.
- Horizons: 1 day and 5 days.
- Features known at close `t` only: `d_rv20`, `d_logrv20`, `d_rv5`, `d_logrv5`, `accel_rv20`,
  `z_d_rv20` (plus lags), and H-272's `d_fcst_rv20`.
- Variants: univariate rules, logistic, HistGB, H-272-delta variants (7 per asset/horizon).
- Both sides: direct (vol change → direction) and inverted (vol change → reversal), to avoid a
  one-sided test.
- Evaluation: rolling 750d/125d walk-forward with purge = horizon; 70/30 chronological split;
  last 30% untouched OOS; fill at close `t`, exit close `t+h`; 5/10/12 bp per side on turnover;
  200 blocked-label permutations with a full pipeline refit.

## Results

| Metric | Value |
|---|---|
| Tests | 140 |
| Survive BH-FDR | **0** |
| Minimum BH-adjusted p | **0.697** |
| Tests with raw p < 0.05 | 7 (exactly the 7.0 expected under a global null) |
| AUC mean / median / sd | 0.5000 / 0.5000 / 0.022 |
| Max AUC | 0.555 |
| Best net Sharpe at 12 bp | QQQ, h=1, logistic: **1.22** (BH p=0.697) |

The QQQ test is not a direction model:

- Long 93.2% of days.
- Hit rate 0.5503 versus always-long 0.5485 — an edge of +0.18 pp.
- Per-year OOS AUC: 0.508, 0.474, 0.543, 0.494, 0.504 (mean 0.503).
- Excluding the last 20–180 days, Sharpe stays 1.22–1.44: it is a bull-market long, not a
  crash-dependent anomaly.

The inverse hypothesis fails too: mean OOS Sharpe at 12 bp is −0.99 inverted versus −0.63 direct.
Neither side has skill; the negative means are the OOS bull tape (buy-and-hold OOS Sharpe: SPY
+0.85, QQQ +0.82, GLD +0.82, BTC +0.59, ETH −0.07).

Costs are not the binding constraint: at 5 bp the same QQQ test is the best (+1.32) and still fails
BH.

## H-272 reproduced as non-incremental

The HistGradientBoosting vol-level forecast scored R² 0.686–0.914 against naive persistence
0.956–0.983 on every asset. The H-272-derived delta feature therefore inherits no incremental value:
the best of its 20 tests is GLD h=1 at +0.80, BH 0.750.

## What this does and does not prove

- Does prove: a change in realized volatility, including the H-272 forecast delta, does not predict
  next-day or next-5-day direction after costs and family-wise correction.
- Does not prove: that volatility is useless. Trailing `rv20` remains a valid risk-sizing input
  (the 2σ crypto cell is a risk signal, lift 3.1). It is not a directional trade signal.
- Does not prove: that some other information class (order flow, options positioning, macro) cannot
  work. It rules out this one.

## Artifacts

| File | Bytes | SHA-256 |
|---|---|---|
| `ml_voldelta.py` | 17,855 | `c5b0f1baa38dc79477bf00f6b3fd0c51369f605922806eddc9ed3cd747a3eae0` |
| `ml_voldelta_results.json` | 285,208 | `4f84337e385d894c559692ac51a78eaea046bbd66d7711965fa1080a3309ca32` |
| `ml_voldelta.log` | 10,992 | `33813a8f4c8e5d857c17301f320990a9c9fd33b60173d5b198055dcebd9bd1f2` |

Reproduction: `python results/voldelta_2026-12-01/ml_voldelta.py` on gx10, data from the cached
research store, seeds fixed in the script. The JSON contains all 140 rows, including the BH and
Bonferroni columns, so the null can be re-derived without rerunning.
