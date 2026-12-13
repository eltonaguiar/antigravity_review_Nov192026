# 2026-12-13 — Purged walk-forward BTC/ETH 5m–3h ML: prediction up, tradability still zero

Full findings: `docs/MEASURABLE_IMPROVEMENT_WALKFORWARD_RESULTS_2026-12-13.md`
(code/data/results in `docs/research/intraday-forecast-study/`).

What was broken / missing:
- The landed exploratory Ridge study (single split, 31 days) had no walk-forward,
  no cost tiers, and no model comparison — its own README listed these as next steps.
- `results.json` reproduce check: identical numerics, only CSV SHA fields differ
  (CRLF checkout bytes). Restored; no churn committed.

What changed (this branch only):
- `walkforward_horizons.py`: 2026 full-year Binance 5m (99,648 bars/symbol),
  5 expanding folds, purge+embargo=H bars, step=H decisions, 14 causal features,
  ridge/logreg/hgb/lgbm/xgb + always-up/momentum/drift baselines, costs @11/20/25bp.
- `test_walkforward.py`: feature causality, decision non-overlap, purge gap (3/3 pass).
  Caught en route: pandas-3 µs-vs-ns timestamp unit bug in decision times — fixed
  by explicit naive-UTC ns normalisation.
- `results_walkforward.json` + cached `walkforward_<SYM>_5m.csv` (SHA-256 recorded).
- Findings doc above.

Verified results:
- Classifiers beat prior Ridge on AUC in 32/32 cells; ETH 15m HGB AUC 0.5459
  (fold range .536–.554), BTC 15m LogReg 0.5343 — fold-stable forecast skill.
- Momentum_r3 anti-predictive everywhere (AUC .465–.484): reversal dominates.
- **0/40 ML cells pass** AUC≥0.53 + net@25bp>0 + ≥3/5 folds. Best gross @15m
  +0.39 bp/decision vs 11 bp perp / 25 bp house RT (28–64× gap). No forward
  registration made; ETH 180m HGB (+7.43 bp gross, n=1,659) is a watch cell only.

Per-asset-class board unchanged by design (2026-12-09T13:18:47Z: overall reject;
CRYPTO reject on 461 rows, ETF/commodity insufficient_data) — forward accrual
from pass-bar cells only remains the binding constraint.
