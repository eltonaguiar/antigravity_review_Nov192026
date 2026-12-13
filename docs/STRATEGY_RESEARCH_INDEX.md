# Strategy and ML research index

What we have tried, what the numbers say, and where the evidence lives. Newest first.

| date | doc | what it answers |
|---|---|---|
| 2026-12-13 | [`PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md`](PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md) | Does any simple strategy beat holding, per class? Do the ML models beat a coin flip after cost? Prior-art index from the money-maker file index. |
| 2026-12-13 | [`MEASURABLE_CONTINUOUS_IMPROVEMENT_PLAN.md`](MEASURABLE_CONTINUOUS_IMPROVEMENT_PLAN.md) | Draft plan for better ML targets and stronger backtest rules. |
| — | [`ML_ALGORITHMS_INVENTORY.md`](ML_ALGORITHMS_INVENTORY.md) | Every ML algorithm tried, with hyperparameters, target, and result. Headline: 0 of 60 configs pass. |
| — | [`EVALUATION_HARNESS.md`](EVALUATION_HARNESS.md) | The DSR/PBO/purged-CV rules and the cost of record per class. |
| — | [`strategy_hub/class_benchmarks/README.md`](strategy_hub/class_benchmarks/README.md) | Which series each class is judged against, and how to recompute one row. |

## Current standing (2026-12-13)

- **No class is money-ready.** 116 readiness snapshots from 2026-05-18 to 2026-12-08, no class with
  `sizing_allowed = true` in any of them.
- **The pick layer subtracts value:** selection alpha −0.276% per trade, CI [−0.51, −0.04], n = 3,192.
- **ML: 0 passes** in the 60-cell grid. New intraday test finds real 1h skill (55.0% hit vs 50.7%
  base) that is smaller than the 20 bp round trip. Taker flow does not improve it.
- **Daily rules vs holding, out of sample:** equity −0.04 Sharpe (loses), fx −0.12 (loses),
  crypto +0.12 (BTC only), meme +0.84 (SHIB only, 13.7% exposure), everything else +0.03 or less.

## The two open leads

1. SHIB 5-day reversion. Pass needs n ≥ 100 closed forward trades and PF CI-LB > 1.0.
2. BTC 200-day momentum, pre-registered, with a three-month forward clock.

Both are paper only. Do not size them.

## Where the code lives

`edgeml_repo/research/intraday_2026-12-13/` — `bars.py` (failover loader with taker flow),
`features.py` (causal price and flow features), `engine.py` (purged walk-forward, gate),
`run.py` (grid + improvement ledger), `class_scorecard.py` (per-class daily card).
Runners pin one thread, run at idle priority, and take a time budget, so a research run cannot take
the desktop to 100% CPU.
