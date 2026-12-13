# Strategy and ML research index

What we have tried, what the numbers say, and where the evidence lives. Newest first.

| date | doc | what it answers |
|---|---|---|
| 2026-12-13 | [`PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md`](PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md) | Does any simple strategy beat holding, per class? Do the ML models beat a coin flip after cost? Prior-art index from the money-maker file index. |
| 2026-12-13 | [`MEASURABLE_CONTINUOUS_IMPROVEMENT_PLAN.md`](MEASURABLE_CONTINUOUS_IMPROVEMENT_PLAN.md) | Draft plan for better ML targets and stronger backtest rules. |
| 2026-12-13 | [`../research/forward_tests_2026-12-13/SPEC.md`](../research/forward_tests_2026-12-13/SPEC.md) | Pre-declared paper forward test FT-2026-12-13-01: SHIB 5-day reversion, frozen rule, 120 bp cost ceiling, gate at n ≥ 100. |
| — | [`ML_ALGORITHMS_INVENTORY.md`](ML_ALGORITHMS_INVENTORY.md) | Every ML algorithm tried, with hyperparameters, target, and result. Headline: 0 of 60 configs pass. |
| — | [`EVALUATION_HARNESS.md`](EVALUATION_HARNESS.md) | The DSR/PBO/purged-CV rules and the cost of record per class. |
| — | [`strategy_hub/class_benchmarks/README.md`](strategy_hub/class_benchmarks/README.md) | Which series each class is judged against, and how to recompute one row. |

## Tests run on 2026-12-13, and what each one settled

| test | module | what it asked | result |
|---|---|---|---|
| class scorecard | `class_scorecard.py` | does one simple rule beat holding? | no; only two one-symbol leads |
| rule sweep, 19 families | `sweep.py` | does a rule picked on one window survive another? | no; every pick drops at confirm |
| yearly walk-forward | `walkforward.py` | does re-picking rules every year beat holding? | no; worse than never picking |
| cross-sectional momentum | `cross_section.py` | does relative strength beat the basket? | no; loses in 4 of 5 panes |
| per-trade PF + null test | `challenger.py`, `null_test.py` | is a good profit factor skill or drift? | 6 of 7 classes inside the random-entry null |
| cost sensitivity | `meme_cost.py` | where does the one survivor die? | DOGE at 80 bp, SHIB at 200 bp |
| robustness | `robustness.py` | is the survivor a lucky window, a lucky parameter, or a lucky fill? | parameters fine (9 of 9 cells on SHIB), years mixed, **one bar of entry delay kills it** (PF 2.58 → 0.76) |
| forward test | `forward_test.py` | can the survivor be measured forward without being reworded? | registered, frozen, gate reads `insufficient` at 0 of 100 trades |

## Current standing (2026-12-13)

- **No class is money-ready.** 116 readiness snapshots from 2026-05-18 to 2026-12-08, no class with
  `sizing_allowed = true` in any of them.
- **The pick layer subtracts value:** selection alpha −0.276% per trade, CI [−0.51, −0.04], n = 3,192.
- **ML: 0 passes** in the 60-cell grid. New intraday test finds real 1h skill (55.0% hit vs 50.7%
  base) that is smaller than the 20 bp round trip. Taker flow does not improve it.
- **Daily rules vs holding, out of sample:** equity −0.04 Sharpe (loses), fx −0.12 (loses),
  crypto +0.12 (BTC only), meme +0.84 (SHIB only, 13.7% exposure), everything else +0.03 or less.

## The open leads

1. **SHIB 5-day reversion** is now the only rule that beats a random-entry null (PF 3.19 vs null
   p95 1.34, p = 0.000). It survives 120 bp per round trip and dies at 200 bp. Pass needs n ≥ 100
   closed forward trades and PF CI-LB > 1.0. Paper only, maker orders, small size.
   **Registered 2026-12-13 as FT-2026-12-13-01** in `research/forward_tests_2026-12-13/`. The gate
   reads 0 of 100 closed trades and says `insufficient`. The recorder reproduced the pre-freeze
   PF of 2.735 at 120 bp, so the gate and the backtest use the same accounting.
   **Known weakness:** one bar of entry delay turns it into a loser (PF 2.58 → 0.76 at 120 bp).
   The edge is the single bar after the signal, so the fill has to be at the close the signal is
   read on, and the forward book must log the fill bar. Parameter grid: 9 of 9 cells above PF 1.0
   on SHIB; WIF, a symbol that was not in the search, only 4 of 9. Shorting the top decile also pays
   on SHIB (PF 1.45), so the effect is two-sided there — reversion, not just drift. DOGE and WIF are
   long side only.
2. BTC 200-day momentum. Still a lead; the sweep put xover50_200 ahead of it on confirm, so it is
   not special.

Everything else measured so far is drift, noise, or cost.

## Baseline to beat

Honest intrabar ledger, 2026-12-13: CRYPTO PF 1.028 (n=3,990), EQUITY 1.146 (n=431), FUTURES 1.286
(n=101), COMMODITY 1.066 (n=255), FOREX 0.629 (n=710), ETF 0.080 (n=75). A challenger must beat its
class PF **and** its own random-entry null, or it is not a challenger.

## Where the code lives

`edgeml_repo/research/intraday_2026-12-13/` — `bars.py` (failover loader with taker flow),
`features.py` (causal price and flow features), `engine.py` (purged walk-forward, gate),
`run.py` (grid + improvement ledger), `class_scorecard.py` (per-class daily card),
`sweep.py` (19-family sweep with a luck bar), `walkforward.py` (yearly re-selection),
`cross_section.py` (12-1 relative strength), `challenger.py` (per-trade PF/WR/n),
`null_test.py` (random-entry null), `meme_cost.py` (cost ladder on the survivor),
`robustness.py` (by year, with an entry delay, across a parameter grid).
Pre-declared forward tests and their gate live in `research/forward_tests_2026-12-13/` — that folder
is the source of record, not a copy of `edgeml_repo`, because the gate reads a frozen registry.
Runners pin one thread, run at idle priority, and take a time budget, so a research run cannot take
the desktop to 100% CPU.
