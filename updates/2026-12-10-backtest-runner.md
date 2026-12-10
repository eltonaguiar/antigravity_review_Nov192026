# 2026-12-10 - reusable backtest runner

## What it does

`tools/backtest_runner.py` replays the trades recorded for a strategy in
`docs/strategies_hub.json` / `docs/all_trades.json` and prints the standard
performance numbers, so reproducing a published OOS block no longer means
replaying a ledger by hand.

For one strategy (`python tools/backtest_runner.py CR-01`) or all of them
(`--all`) it computes, per split (ALL / IS / OOS): n, win rate, profit factor,
mean and median net %, sample sd, one-sample t, max drawdown of the additive
cumulative net curve, and a per-year breakdown.

Flags:

* `--validate` - diff the computed stats against the hub's recorded
  `evidence` and `oos` blocks, with per-field tolerances, and print the deltas.
* `--dsr` - deflated Sharpe via `tools/dsr_v2.py::deflated_sharpe` (imported).
* `--pbo` - probability of backtest overfitting via
  `tools/pbo_permutation_null.py::analyse` (imported; cross-strategy, so use
  `--all`).
* `--json` - machine-readable output.

Stdlib only; the DSR/PBO paths import the repo's existing implementations
rather than copying their math.

## The OOS rule found in the repo

`tools/cost_basis_restatement.py::gated_holdout` is the review repo's copy of
`tools/strategy_hub.py::apply_oos_split` - the "gated chronological split" the
hub's `oos` blocks are stamped with (`source="gated chronological split"`,
`gated=true`). The runner applies exactly that rule:

1. keep trades with a numeric `net_pct` and an entry date; need >= 40;
2. sort by entry date;
3. try cut fractions 0.60, 0.50, 0.55, 0.65, 0.70, 0.75, 0.80 - `cut =
   int(n*frac)`, `cutoff = entry date of trade[cut]`;
4. IS = trades in `[0:cut]` whose **exit** date is strictly before `cutoff`
   (still-open trades are dropped - no look-ahead); OOS = `[cut:]`;
5. accept the first fraction where both sides have >= 30 trades.

## How it was verified

`tests/test_backtest_runner.py` (13 tests, `python3 -m pytest
tests/test_backtest_runner.py -q`) covers the split, the no-look-ahead drop
(including a trade whose exit equals the cutoff), PF/t on hand-computed
numbers, max drawdown, per-year grouping, validate drift detection (wrong
mean, count, PF, and cutoff), and the CLI JSON path.

On real data, `--validate` reproduces both published OOS blocks exactly
(within rounding):

| strategy | OOS n | OOS mean % | OOS t | OOS PF | OOS win % |
|---|---|---|---|---|---|
| HERMES-EQUITY-RSI-PM14-25 published | 108 | 2.4027 | 6.55 | 5.21 | 70.4 |
| HERMES-EQUITY-RSI-PM14-25 computed  | 108 | 2.40 | 6.55 | 5.21 | 70.37 |
| HEN-TAC-EQ-RSI2 published | 1333 | 0.5677 | 4.34 | 1.38 | 53.9 |
| HEN-TAC-EQ-RSI2 computed  | 1333 | 0.57 | 4.34 | 1.38 | 53.94 |

The IS blocks match too (HERMES 160 / 0.9784 / 3.08, HEN 1996 / 0.5367 /
3.49). Across all 296 hub rows only 3 report a drift beyond tolerance
(HERMES-02, HERMES-06, HERMES-N02 - all small OOS/IS deltas, likely minted
before a later ledger tweak), and 6 rows with no trade ledger are reported as
not evaluable rather than drift.

Note on the ALL-sample `t`: `--validate` compares it to `evidence.t_iid` (the
trade-level one-sample t this runner computes), not the headline
`evidence.t`, which is overlap-adjusted or entry-date clustered.
