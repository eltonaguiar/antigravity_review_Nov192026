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
