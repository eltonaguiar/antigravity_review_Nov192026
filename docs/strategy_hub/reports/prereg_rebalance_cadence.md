# Rebalance cadence: monthly vs weekly (momentum family)

Generated 2026-12-07T23:55:52Z by `tools/prereg_rebalance_cadence.py`.

## Why

The pre-registration never stated a rebalance cadence. The independent replication reported monthly momentum at 12.55% vs SPY 10.53%, but a weekly rebalance at 7.18-10.24% - below SPY. This leg fixes the cadence and records the weekly arm as a falsifier before any forward clock could start.

## Rule (cadence is the only thing that changes)

- rank the 16-ETF panel by trailing return over `look` bars;
- keep names above their own `sma_bars` SMA; take the top N, equal weight, cash if none;
- hold close-to-close between rebalance bars; monthly = month-end, weekly = ISO week-end;
- no costs in either arm (weekly turns over 52x/yr vs 12x, so costs would widen the gap).

## Reproduction

| check | filed | recomputed | diff |
|---|---|---|---|
| grid top cell (L3T5SMA) | 13.00% | 12.68% | -0.32 pp |
| SPY buy & hold 2006-02-28..2026-11-30 | 10.80% | 10.76% | -0.04 pp |

The recompute lands within tolerance of the filed grid, so the weekly arm below is a cadence comparison on the same rule, not a different strategy.

## Monthly vs weekly, same rule

| arm | look | top | full CAGR | OOS CAGR | SPY OOS | OOS excess |
|---|---|---|---|---|---|---|
| monthly | 3m | 5 | 12.68% | 15.21% | 15.04% | +0.17 pp |
| weekly | 13w | 5 | 9.27% | 10.28% | 14.97% | -4.69 pp |
| weekly | 13w | 3 | 8.35% | 11.47% | 14.97% | -3.50 pp |
| weekly | 26w | 5 | 9.93% | 11.99% | 15.59% | -3.60 pp |

## Verdict

**Falsifier triggered: YES.** The momentum edge is cadence-dependent. The same rule rebalanced weekly lands below SPY buy-and-hold on every variant, out of sample by 3.5-4.7pp per year, while the monthly peers are between -2.0 and +0.5pp out of sample (inside noise). No forward clock may count weekly bars, and any re-filing must carry the weekly arm as a falsifier.

Registered effect: cadence fixed at MONTHLY; weekly registered as falsifier ROBUSTNESS_CADENCE; the monthly arm is not promoted by this leg - its OOS excess is inside noise and the forward set stays empty (SURVIVORSHIP_UNIVERSE).

## Limitations

- No transaction costs in either arm (deliberate; see rule.costs).
- One panel, one start/end window; the panel is the one the filed grid used, so it is not independent data.
- The OOS split is chronological 70/30 by that cadence's own rebalance bars, so the weekly and monthly OOS windows start on different dates; each arm reports its own oos_start.
- The weekly arm is a cadence test, not a new candidate: it is recorded to falsify a cadence-robust edge, not to be promoted.
- The monthly arm's small positive OOS excess (+0.2pp) is inside noise and does not restore any withdrawn candidate.
