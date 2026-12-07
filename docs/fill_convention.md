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

    matched 352 of 600 sampled | within 25 bps 17.6%
    median implied cost 18.9 bps | excluded {'no_price_file': 74, 'no_bar_after_entry_or_exit': 174}

Correction (2026-12-07): the earlier line here quoted matched 275 / within 20.7% / median 24.0 bps /
excluded {'no_price_file': 126, 'no_bar_after_entry_or_exit': 199}. That sample was symbol-biased:
the price cache held 59 series, so 208 of the ledger's 255 symbols (19.9% of trades) were invisible,
including USDCAD/USDCHF/NZDUSD (4,309 trades) and the USDT crypto pairs. Sixteen series were fetched
and a documented alias map added (`tools/ledger_reconcile.py` SYMBOL_ALIASES: BTCUSDT->BTC-USD,
ETH->ETH-USD, ...; proxies are listed in the report's `price_panel.alias_map`). Coverage of the sample
rose to 352/600 matched (74 no price file left; 40 of those are the symbol `n/a`). The within-25-bps
rate did NOT improve (20.7% -> 17.6%) — the newly covered FX and crypto rows reconcile no better than
the rest, which strengthens rather than weakens the look-ahead finding.

The price-reconciliation gate stays FAIL at 17.6% (needs 80%) and matched 352 (needs 400). It will not
pass by re-running the reconciliation; the strategies have to be re-run under this convention. Of the
600 sampled, 174 have no bar strictly after entry and exit — mostly zero-duration rows, which the
`no identical-timestamp (zero-duration) trades` gate already fails independently.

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

Three findings matter, and the first two correct an earlier version of this section:

1. **No non-crypto strategy is stamped on a weekend.** An earlier claim of "3 impossible FOREX weekend
   entries" was wrong: those 3 trades are dated 2026-12-06, two days after the last available bar
   (2026-12-04), so the cause is a post-data stamp, not a weekend fill. The audit now classifies
   `after_data_end` before `weekend`, because ordering the tests the other way invents an impossible
   fill that never existed. Counts: 3 FX + 1 ETF after the last bar, 0 weekend.
2. **A same-day open and close is not automatically impossible — and my earlier claim said it was.**
   The original text reported "22,263 of 75,382 trades (29.53%) open and close on the same date" and
   concluded they could not exist. An external reviewer attacked exactly that, and the attack was
   right: **14,897 rows carry a time component**, so same-day trades can be legitimate intraday
   positions. Recomputed by resolution:
   - **4 rows have an identical entry and exit timestamp** (all FU-03) — genuinely zero-duration,
     impossible under any one-bar rule.
   - **1,937 rows open and close the same day at different times** — intraday, fine.
   - **20,322 rows are date-only and same-day** — *ambiguous*: with no time component the fill
     convention can neither be applied nor refuted. That is an evidential gap, not a proven defect.
   - **80.24% of the ledger is date-only**, which is the number that actually matters: for four fifths
     of the book the fill convention is unverifiable in principle, not merely unverified.
3. **Equity 27.18% and futures 16.43% of entries fall on a holiday**, where the median fill is one bar
   later. That finding stands unchanged and is the calendar twin of the price-convention defect.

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
