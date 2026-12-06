# Fill convention (normative)

Why this file exists: the ledger records only dates and `net_pct`. A return cannot be audited
without knowing which price each leg was filled at. This document fixes the convention, and
`tools/execution_sim.py` measures which convention the existing ledger actually obeys.

## The convention every new row must satisfy

1. **Signal at bar close t** -> **fill at the open of bar t+1**. No same-bar fills.
2. **Exit** at the open of the first bar after the exit signal, unless a stop or target is touched
   first, in which case the fill is the level, not the open.
3. **Stop before target.** When a single bar's range contains both, the trade exits at the stop.
   Assuming the target is the single most common way backtests manufacture profit.
4. **One bar minimum.** Entry and exit cannot be the same bar.
5. **Costs charged on both sides** at the recorded bps; slippage is not modelled separately and
   must be stated as absent in any claim of net return.
6. **No fill without a bar.** If the symbol has no bar after the signal date, the trade is
   excluded with reason `no_bar_after_entry_or_exit` - never silently dropped.

## Measured: the current ledger is a look-ahead artifact

Sampled 1,500 canonical trades; 700 matched a price file under both conventions
(`docs/execution_sim.json`):

| convention | within 25 bps | median gap | impossible (>200 bps) |
|---|---|---|---|
| A same-bar close->close | 35.3% | 5.8 bps | 20.3% |
| B next-open->next-open (tradeable) | 19.3% | 21.5 bps | 24.4% |
| C next-open entry, close exit | 23.5% | 18.9 bps | 22.2% |

The ledger fits **A** best and loses roughly 15.7 bps of median return per trade the moment a
tradeable fill is required. That is the signature of entries priced at the close of the bar that
generated the signal: returns nobody could have captured.

## Current standing under the normative convention

`tools/ledger_reconcile.py` now uses convention B and records exclusion reasons:

    matched 275 of 600 sampled | within 25 bps 20.7%
    median implied cost 24.0 bps | excluded {'no_price_file': 126, 'no_bar_after_entry_or_exit': 199}

The price-reconciliation gate stays FAIL at 20.7% (needs 80%). It will not pass by
re-running the reconciliation; the strategies have to be re-run under this convention.

## Consequence for every other number

Any statistic computed from `docs/all_trades.json` inherits convention A. That includes the
overlap/compounding table, the DSR table and the regime table. The convention does not change the
*sign* of the class-level verdicts (everything already failed), but it is why the ledger cannot be
presented as evidence of tradeable returns.


## Calendar rule (added after the date audit)

An entry stamp must be a date on which the symbol actually has a bar. `tools/calendar_audit.py`
checked all 75,382 trades against each symbol's own calendar
(`docs/calendar_audit.json`):

| class | trades | non-session | weekend | holiday gap | median bars to fill |
|---|---|---|---|---|---|
| EQUITY | 4547 | 27.18% | 0 | 1236 | 1.0 |
| FUTURES | 22425 | 16.43% | 0 | 3685 | 1 |
| ETF | 7318 | 10.80% | 0 | 790 | 1 |
| COMMODITY | 2569 | 9.15% | 0 | 235 | 1 |
| BOND | 2147 | 6.99% | 0 | 150 | 1.0 |
| FOREX | 9557 | 6.44% | 3 | 612 | 1.0 |
| CRYPTO | 12081 | 0.02% | 0 | 3 | 1 |
| OPTIONS | 444 | 0.00% | 0 | 0 | None |
| MEMECOIN | 64 | 0.00% | 0 | 0 | None |

Two findings matter:

1. **FOREX has 3 weekend entries.** The FX market is closed then, so those fills are
   impossible as stamped - not "one bar late", not "slippage", impossible.
2. **Equity 27.18% and futures 16.43% of entries fall on a non-session day**, i.e. a holiday. The
   median fill is then the next bar, so the stamp hides one bar of look-ahead on a quarter of the
   equity book. That is exactly the same defect the fill-convention test measures in prices; this is
   its calendar twin.

Rule: a stamp must be a session date. If the strategy signs on a holiday, the record must say so and
the fill is the next bar, with the gap recorded - never a same-day fill.


## Coverage caveat (added after the per-strategy recompute)

The reconciliation figure covers **103 of 158 strategies**. `55` have no price CSV at all — their symbols are
`n/a` labels, pair or composite names — so their recorded returns cannot be checked against any market
series. `docs/price_coverage.json` lists them.

That cuts both ways for a reviewer:

- the 20.7% within-25 bps figure is a statement about the two thirds of the book that has prices,
- for the other third the honest answer is "unverified", not "verified and passed".

Any claim of the form "our ledger reconciles with market prices" must carry that denominator.
