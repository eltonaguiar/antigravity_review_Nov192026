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
| stale-price check | `stale_check.py` | is the price file a market or a set of repeats? | SHIB 68% identical closes, DOGE 0.3%, WIF 0.1% |
| separate feed | `altfeed_check.py` | does yfinance fix it? | no: `SHIB-USD` is 68.3% identical too |
| exchange feed | `binance_check.py` | does the rule survive unrounded klines? | SHIB 1.3% identical, and at 120 bp **PF 0.76 over full history**, 1.53 in the last 40% |
| forward test | `forward_test.py` | can the survivor be measured forward without being reworded? | registered on the exchange feed, frozen, gate reads `insufficient` at 0 of 100 trades |
| crypto daily search, clean | `crypto_search_clean.py` | does any of 28 rule cells beat holding on clean klines? | no: best confirm Sharpe 0.20 vs luck bar 1.50; pooled PF 1.97, null p=0.23 |
| crypto cross-section | `xs_crypto.py` | does long-short ranking beat a flat market? | no: honest pick confirms at −0.23, null p=0.46 |
| sector ETF momentum | `equity_etf_search.py` | does sector rotation beat equal weight? | no: best confirm 0.10 vs luck bar 1.30, equal weight 0.44 |
| turn-of-month | `tom_check.py` | is the seasonal window real, and is it better than holding? | real (p=0.013 vs random days) but **worse than holding** (0.68 vs 0.76) |
| volatility targeting | `voltarget_check.py` | can we keep return and cut drawdown? | mostly less exposure: SPY vt15 0.86 vs fixed-60% 0.85; QQQ keeps +0.07 (p=0.025) |
| per-class hunt, 8 classes in parallel | `class_hunt.py`, `aggregate_hunt.py` | does any class have a rule that survives its own null? | **0 of 8 significant after BH q=0.10**; best cells are all inside the luck bar |

## Current standing (2026-12-13)

- **No class is money-ready.** 116 readiness snapshots from 2026-05-18 to 2026-12-08, no class with
  `sizing_allowed = true` in any of them.
- **The pick layer subtracts value:** selection alpha −0.276% per trade, CI [−0.51, −0.04], n = 3,192.
- **ML: 0 passes** in the 60-cell grid. New intraday test finds real 1h skill (55.0% hit vs 50.7%
  base) that is smaller than the 20 bp round trip. Taker flow does not improve it.
- **Daily rules vs holding, out of sample:** equity −0.04 Sharpe (loses), fx −0.12 (loses),
  crypto +0.12 (BTC only), meme +0.84 (SHIB only, 13.7% exposure), everything else +0.03 or less.

## The open leads

1. **SHIB 5-day reversion** is registered as FT-2026-12-13-01 and is now demoted, not promoted.
   It beat its random-entry null on the rounded file (PF 3.19, null p95 1.34, p = 0.000). Then the
   clean-feed check showed the file was the problem: local and yfinance `SHIB-USD` have 68%
   identical daily closes, Binance `SHIBUSDT` has 1.3%. On the clean series at 120 bp the rule has
   **PF 0.76 over the full history (n=79)** and 1.53 only in the last 40% (n=41). So the headline
   was partly rounding and partly a recent window.
   The test stands, with the same rule, cost ceiling and pass line (n ≥ 100, PF CI-LB > 1.0), but on
   the exchange feed and frozen at 2026-12-13. Gate today: `insufficient`, 0 of 100 trades.
   Two facts to keep: one bar of entry delay turns it into a loser (2.58 → 0.76), and on the rounded
   file shorting the top decile also pays (PF 1.45), so the effect there is reversion, not drift.
2. **DOGE 5-day reversion on the clean feed** is the more interesting series: PF 2.98 at 120 bp over
   109 trades across 2019-2026, but 1.07 in the last 40%. Stable over history, flat recently. Not
   registered yet; it needs the same clock before it means anything.
3. BTC 200-day momentum. Still a lead; the sweep put xover50_200 ahead of it on confirm, so it is
   not special.
4. **Volatility targeting is a risk lever, not alpha.** On SPY it adds nothing over a fixed 60%
   weight (0.86 vs 0.85 confirm Sharpe) and at a 10% target the fixed 40% book wins (0.96 vs 0.89).
   QQQ keeps a small residual (+0.07 Sharpe, block-null p=0.025). Useful for drawdown control:
   −18.8% instead of −33.7% on SPY.

## What the five new searches on 2026-12-13 settled

No daily-bar timing rule beat holding out of sample: 28 crypto cells, weekly crypto cross-section,
monthly sector momentum, turn-of-month timing, and volatility targeting. The full table is §12 of
`PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md`. Do not spend more compute on another daily-bar
rule search until the forward clock or the intraday ML work moves.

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
`robustness.py` (by year, with an entry delay, across a parameter grid), `stale_check.py`
(identical-close share per series and per year), `altfeed_check.py` (yfinance cross-check),
`binance_check.py` (unrounded exchange klines, cached as `results/*_daily.csv`).
Pre-declared forward tests and their gate live in `research/forward_tests_2026-12-13/` — that folder
is the source of record, not a copy of `edgeml_repo`, because the gate reads a frozen registry.
Runners pin one thread, run at idle priority, and take a time budget, so a research run cannot take
the desktop to 100% CPU.

## External review and the funding test (2026-12-13)

Six models reviewed the method; the points and the adopted fixes are in
`docs/EXTERNAL_CRITIQUE_2026-12-13.md`. Adopted: deflated Sharpe gate, moving-block bootstrap,
honest p-value, and a feed-hygiene check that rejects a series above 2% identical closes
(`research/daily_rules_2026-12-13/stats_gate.py`).

Funding was the first mechanism test, not another price rule: no edge at 40 bp with a 3-day to
1-week hold (time-series z-score worse than 90% of random books; cross-section at Sharpe 0.018,
DSR 0.50, block CI spanning zero). Details in `PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md` §13.
This is closed as a lead at this cost; the mechanism stays open only at lower cost or longer hold.

## Per-class portfolios and the shift null (2026-12-14)

`portfolio_hunt.py` judges the **class portfolio** instead of one symbol, averages a **pre-declared
ensemble** of seven composites, and replaces the random-entry null with a **circular shift of the
whole weight matrix**, which is a valid null for a weighting rule (inverse vol has no entry days).
Deflated Sharpe stays a rejection device, not a promotion gate.
Result: equity `ens_trend6` 1.558 vs basket 1.336, ETF `xs_lowvol` 0.925 vs 0.815, futures
`ens_trend6_vol25` 0.866 vs 0.807, all on a sealed 24-month-holdout confirm window; FX, bond ETF,
commodity and crypto stay noise; meme is not testable. Benjamini-Hochberg over 7 classes leaves 2.
No forward row exists.
Files: `docs/PORTFOLIO_ENSEMBLE_2026-12-14.md`, and the surface cross-check (including the
mutual-fund selection result) in `docs/PER_CLASS_vs_AUDIT_SURFACES_2026-12-14.md`.
Runner: `research/daily_rules_2026-12-13/portfolio_hunt.py --cls <class> --seal-months 24`,
board in `results/portfolio/summary.md`.

## Wide universe, low-vol long/short, class rotation (2026-12-14)

The same protocol on 24-30 names per class removed every candidate: equity +0.222 over basket became
+0.002, and the futures edge was its 2-instrument universe. Commodity low-vol appeared at +0.604
(p 0.0033) and remains the only multi-lane lead. Files: `docs/WIDE_UNIVERSE_TEST_2026-12-14.md`.

A dollar-neutral low-vol book (long bottom third by 60-day vol, short top third) answers the sentence
three lanes had only asserted: the effect is **de-risking, not alpha**. Market-neutral Sharpe is
+0.291 commodity, +0.335 crypto, +0.080 futures, +0.030 bond, -0.405 FX, **-0.433 ETF**, **-0.869
equity**, and no book clears its bar. Files: `docs/LOWVOL_LONG_SHORT_2026-12-14.md`,
`research/daily_rules_2026-12-13/lowvol_ls.py`.

Rotating across class indices on 12-1 momentum beats holding everything on 2010-2024 (0.994 vs 0.802)
but fails the shift null (p 0.661), and loses to holding once crypto is added (0.915 vs 1.064). Files:
`docs/CLASS_ROTATION_2026-12-14.md`, `research/daily_rules_2026-12-13/class_rotation.py`.

What "promoted" means on each surface, and why four surfaces disagree: `docs/WHAT_PROMOTED_MEANS_2026-12-14.md`.
Nine /audit4 additions: `docs/AUDIT4_ENHANCEMENTS_2026-12-14.md`.
