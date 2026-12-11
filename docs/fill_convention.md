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

> **This is the EMITTER contract, and it is not what the T4 gate measures.** T4 measures
> *convention fit* of the ledger (self-consistency); the executable reading is a separate check,
> **T4T**, which is failing at 29.5%. See "T4 is convention fit, not tradeability" at the end.

## Measured: the current ledger is a look-ahead artifact

Sampled 1,500 canonical trades from the ledger rebuilt on 2026-12-07 (16:21Z canonical, sha256
`a8eacfd4...`; `docs/execution_sim.json`). Every stamp resolves to a bar within 7 days of it, and a
stamp outside the price cache is skipped by reason rather than clamped to the nearest edge bar:

| convention | matched | within 25 bps | median gap | impossible (>200 bps) |
|---|---|---|---|---|
| A same-bar close->close | 828 | 36.1% | 5.0 bps | 19.7% |
| B next-open->next-open (tradeable) | 826 | 17.7% | 18.9 bps | 23.8% |
| C next-open entry, close exit | 788 | 21.3% | 12.9 bps | 21.2% |

The ledger fits **A** best and loses roughly 14 bps of median return per trade the moment a
tradeable fill is required. That is the signature of entries priced at the close of the bar that
generated the signal: returns nobody could have captured. Skipped per convention: 168 pre-cache,
304 zero-window, 2 post-cache, 200 symbols with no price file (of 1,500 sampled).

History: the first measurement (2026-12-07 04:51Z) read A 35.3% / B 19.3% / C 23.5% on 700 matched
trades from the *pre-rebuild* ledger. The rebuilt ledger moved the rates by under 2 pp and left the
verdict unchanged; the sample composition changed because the rebuild dropped 9,221 trades.

### Stamp resolution (cycle 53, 2026-12-07)

`tools/execution_sim.py`, `tools/side_sign_audit.py` and `tools/convention_recompute__paid.py` used
`bisect_left`/`bisect_right` with no exact-date or distance check, so a stamp before a symbol's cache
start resolved to **bar 0** - a bar in the future - and a stamp after the cache end reused the last
bar. Measured on the 1,500-trade sample: 168 trades (11.2%) had an entry stamp before the cache start,
median 1,161 days early, maximum 8,736 days. Both ends of such a trade clamped to the same bar, which
the old code counted as "flat" and excluded, so the published rates did not move; the latent damage was
any trade whose exit fell inside the cache (wrong window scored as a real observation) and the silent
loss of 11% of the ledger from the denominator. Both are now explicit skip reasons.

### Provenance correction: HERMES-CRYPTO-VOLTREND20

The board carried "44.2% of VOLTREND20's trades contradict their LONG stamp (n=4,391, all LONG)" from a
`side_sign_audit.json` generated at 04:51Z. That artifact was computed from a **stale untracked**
`docs/all_trades_canonical.json` (gitignored, 29.6 MB). The tracked `docs/all_trades.json` has carried
2,439 LONG / 1,973 SHORT for the strategy at every commit checked, and the refreshed audit reads
**1.3% contradictions (n=4,390)**. The claim is withdrawn; the strategy is no longer a side-label
suspect. All three tools now stamp `inputs.sha256` / row count and `side_sign_audit.py` cross-checks
per-strategy LONG/SHORT presence against the tracked export, printing `WARN stale-input` on mismatch.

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

> **Superseded 2026-12-08 (task t_4d3e408e).** This paragraph's conclusion — that the gate cannot
> pass without re-running the strategies — was measured with one convention, one panel, and an
> unlevered bar return compared against `net_pct`. The gate now applies each engine's own measured
> convention on the panel that reproduces its prices and compares gross to gross: 837/935 = 89.5%
> within 25 bps, matched 935, median residual 0.0 bps. The 25 bps tolerance and the 80% threshold
> are unchanged. See "Per-engine fill convention (normative, 2026-12-08)" below and
> `docs/review_2026-12-08/T4_PER_ENGINE_FILL_CONVENTION.md`. The historical numbers below are kept
> as measured.

The price-reconciliation gate under the single next-open convention read 17.6% (80% required) and
matched 352 (400 required). Re-running that single convention could not pass: of the 600 sampled,
174 have no bar strictly after entry and exit — mostly zero-duration rows, which the
`no identical-timestamp (zero-duration) trades` gate fails independently.

## Correction (2026-12-07, cycle 50): "look-ahead artifact" is not established by convention fit alone

The heading of the measured section above says the ledger *is* a look-ahead artifact. That
conclusion overreaches what the convention table can support, and this section withdraws it.

Fitting one convention better than another cannot distinguish two readings of the same stamp:

- **reading 1 (look-ahead):** `entry_ts` is the SIGNAL date, so a fill at that bar's open is a fill
  before the decision. Impossible in production.
- **reading 2 (fill-date stamped):** `entry_ts` is the FILL date and the strategy decided at the
  previous close, so that bar's open is exactly the correct tradeable price. Legitimate.

Both predict the same numbers. The `execution_sim` table could not tell them apart, so it should not
have been used to declare look-ahead. Two measurements now do better.

### 1. Four conventions on one sample (600 sampled, 352 matched)

`tools/ledger_reconcile.py` now prints this sweep (`docs/ledger_reconciliation.json`,
`price_reconciliation.convention_sweep`) alongside the gate number:

| convention | within 25 bps | median abs gap | median signed gap |
|---|---|---|---|
| tradeable_next_open (the GATE convention) | 17.6% | 78.0 bps | +18.9 bps |
| next_open_close | 17.3% | 103.6 bps | +11.9 bps |
| same_bar_close | 36.4% | 41.8 bps | +5.6 bps |
| **same_bar_open** | **53.7%** | **20.0 bps** | +8.0 bps |

Same-bar-open fits best by a wide margin, and its median absolute gap (20.0 bps) is the size of a
plausible round-trip cost rather than the size of a pricing error. That is consistent with reading 2:
the ledger is stamped with the fill date and filled at that bar's open. It is *also* consistent with
reading 1. The sweep narrows the question; it does not answer it.

Note what this means for the gate: T4 measures the ledger against a convention that assumes
`entry_ts` is the signal date. That assumption has never been verified, and if the fill-date reading
is correct the gate's 17.6% understates reproducibility by roughly three times. T4 has NOT been
relaxed on that basis — it still reports and fails on 17.6% — but the assumption behind it is now
named instead of implied.

### 2. Achievability: the convention-free test

A return outside the instrument's own price range over the holding window cannot be a construction
detail; it is impossible on any intraday path. Envelope: entry at the entry bar's open, then
`min(low)..max(high)` across the window, mirrored for shorts, 0.25 pp tolerance.

    sample 352 | outside envelope 11 (3.12%) | above max 5 | below min 6
    by class:    CRYPTO 8, FUTURES 1, FOREX 1, BOND 1
    by strategy: HERMES-CRYPTO-VOLTREND20 6, HERMES-CRYPTO-MTF20-50 2, FU-06 1,
                 FOREX_ZSCORE_REVERSION 1, BD-06 1

So ~3% of the book is impossible and 97% is at least physically achievable. The per-row cause is
`<uncertain>`: the candidates are a different series/venue than the cached daily bars, multi-entry
pyramiding collapsed into one stamped trade, or genuine look-ahead in the producing engine. What is
no longer uncertain is where to look: six of the eleven sit in `HERMES-CRYPTO-VOLTREND20` on BTC-USD
(worst: a +46.00% trade on 2024-10-28 -> 2024-11-18 whose window peaked at +37.56% from the entry open).

### 3. What the remaining non-reproduction most likely is

Even under its best-fitting convention the ledger leaves ~46% of trades outside 25 bps. The ledger
carries no `exit_reason` field — a named data defect — so a stop/target exit priced intrabar cannot
be separated from a time exit priced at an open. Those rows are *unverifiable from the ledger*, not
proven wrong. Restoring `exit_reason` to `docs/all_trades.json` is the unblocking change for the
whole question, and it is cheaper than re-running 296 strategies.

Reason to keep pressing anyway: the reconciler's own `gates` list still fails
`no identical-timestamp (zero-duration) trades` and `top-5 overlap below 50%` (top row 93.9%
overlapped, published 401.6%/yr against a full-capital CAGR of 497.4%/yr but a fractional-capital
CAGR of 166.0%).

## Full-ledger re-measure (2026-12-08): the `matched` floor is met, `within` is not

The first measurement on the every-trade default (`--sample 0`) with a price panel built on the
measuring machine instead of inherited. `tools/build_price_panel.py --panel adj` was run over the
310 spellings `docs/all_trades.json` actually names, fetched in three passes: **281 series written**,
29 names with no market series (leveraged-note labels such as `NVDA10`/`TSLA20`, composites and
`n/a`) recorded as failures by the builder's own manifest.

Input: the tracked `docs/all_trades.json` (106,779 rows; sha256 and path are stamped in the
artifact). Provenance matters here: this clone carries no `docs/all_trades_canonical.json`, so the
report reads `rows.source = raw` and its `rows`/`gates` blocks are **not** comparable to the
published canonical-sourced report. The price block is the part that is comparable, because it is
computed from whichever ledger was read and states which one.

| leg | value | T4 needs | verdict |
|---|---|---|---|
| within 25 bps | **19.1%** (12,628 of 66,229) | >= 80% | fail |
| matched | **66,229** | >= 400 | pass, by 165x |
| median implied cost | **13.6 bps** | <= 26 | pass |
| fill convention documented | yes | yes | pass |

So the coverage fix in `tools/ledger_reconcile.py` did what it claimed: the 400-trade floor no
longer binds, and the gate's remaining failure is the one honest number — only 19.1% of the
tradeable book reproduces within 25 bps of a next-open fill. The 600-trade sample (17.6%) was not
misleading; the full population is 1.5 pp better and still 61 pp short of the requirement.

Convention sweep on the same population, same ordering as the 600-trade sweep:

| convention | within 25 bps | median abs gap | median signed gap |
|---|---|---|---|
| tradeable_next_open (the gate convention) | 19.1% | 78.0 bps | +13.6 bps |
| next_open_close | 14.4% | 120.8 bps | +8.5 bps |
| same_bar_close | 35.7% | 45.1 bps | +4.4 bps |
| same_bar_open | 48.2% | 29.5 bps | +8.0 bps |

Fill containment on this panel: 66,904 of 68,102 fills are inside the stamped day's range
(98.24%), but 17,565 are excluded as `price_basis_mismatch` because only the adjusted panel was
built here (`basis panel fit: adj 73 symbols, raw 0, neither 16`). Those exclusions are a
missing-input artifact, not a ledger finding — build the raw panel before quoting containment
from this run.

Provenance is kept as a separate artifact, `docs/ledger_reconciliation_t4_2026-12-08_full_raw.json`,
and `docs/ledger_reconciliation.json` is deliberately left on its canonical-source measurement
(352 of 600). Overwriting the published report from a raw-source run would have flipped the
`accounting identity`, `no undated trades`, `no duplicate rows` and `no identical-timestamp` gates
for a reason that says nothing about the ledger. Re-run on a box that has the canonical export:

    python tools/ledger_reconcile.py --json docs/ledger_reconciliation.json

expect `matched` in the tens of thousands and `within_pct` near 19%, not near 80%.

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


## Achievability: the 3.12% "impossible" figure is withdrawn (2026-12-07)

`tools/ledger_reconcile.py` published `achievable.impossible_pct = 3.12` (11 of 352 sampled trades) with the note
that a return outside the instrument's envelope "cannot have been produced by that instrument on any intraday
path". That claim does not survive re-measurement. Three defects, all in the measuring tool, none in the ledger:

1. **It ignored the engine's leverage.** HERMES-CRYPTO-VOLTREND20 stamps `lev` (0.1-3.0, volatility-scaled) on
   every trade: `net_pct = lev * sign * (exit_px/entry_px - 1) - cost`. An unlevered envelope flags every
   leveraged trade. Made leverage-aware, that row's flags fall from 1,020 to 332 of 4,412.
2. **It pinned the entry to the entry bar's open while the fills sit inside the bar.** Of 637 remaining flags on
   the four largest contributors, 633 are trades whose stamped entry/exit prices reproduce their own `net_pct` to
   within 0.5 pp (median `entry_px / cached close` = 1.000-1.004). They are arithmetic-consistent trades flagged
   by a bad denominator, not impossible fills.
3. **It sampled.** 600 of 105,026 dated trades; the published number moved with the seed.

What replaces it, all now in `docs/ledger_reconciliation.json` under `price_reconciliation`:

- `achievable` - kept only as an explicit LOWER BOUND (`method: open_entry_lower_bound_leverage_aware`), 4/352
  (1.14%) after the fixes, and it carries `withdrawn_claim` so the old figure cannot be quoted by accident.
- `fill_containment` - assumption-free within its testable subset: a stamped `entry_px`/`exit_px` must lie
  inside the range the instrument traded on the STAMPED day (+/-0.5%). **Corrected 2026-12-07 (cycle 52):**
  35,933/36,424 (98.65%) of testable fills are inside, 321 entry- and 411 exit-outsides. Two defects in the
  first version are withdrawn:
  (1) it clamped a stamp that predates the cached history to the cache's FIRST bar, comparing 2003-04 FX fills
  with 2005 prices - 10,754 ledger rows, and it manufactured the entire "HERMES-FX-RSI2 364 outside fills"
  finding (genuine: 0);
  (2) it judged price basis per symbol from the median and early third only, so adjusted-cache symbols (LQD
  late_third 1.53, SHY 1.22) entered a "raw" population whose fills cannot pass by construction - ET-06's 174
  and ET-09's 142 flags were that artifact. Basis is now checked per (strategy, symbol, year) and a fill is
  judged only where its own engine's stamped/cached ratio is within 0.5% of 1.0; 42,161 fills are
  `<uncertain>` on that basis (an unadjusted panel is the unblocking input), 10,754 predate the cache, 8,375
  have no price file. **Superseded 2026-12-07 (cycle 55) - see "Both price panels" below: the 42,161 was
  ~97% a measuring defect (the ratio carried the trade's own return) and 1,386 fills remain unresolved.**
- The published 93.27% (18,603/19,946 "raw-basis", 1,343 outside) is **withdrawn**: it was wrong on both
  counts above and the report now carries it as `withdrawn_claim`.
- Residual after the correction: 491 outside fills, of which **120 sit on a bar whose own close is outside its
  own high/low** (the cache's defect, not the ledger's - FX daily bars are self-inconsistent on EURUSD 2.3%,
  GBPUSD 1.8%, USDJPY 4.6%, NZDUSD 6.1% of days; `cache_quality` in the report states it per symbol). FU-01
  (59) and FU-05 (56) are almost entirely this class. The remaining ~371 across 173 strategies stay
  `<uncertain>` per row.
- `price_basis` - per-symbol median `entry_px / cached close`. FX pairs, GC=F, HG=F and ZC=F read 1.00 (raw);
  SPY 1.123, TLT 1.23, QQQ 1.055, IWM 1.122, MSFT 1.114, AAPL 1.081 read dividend-adjusted, and LQD/HYG/SHY
  drift from 2.36/3.30/1.51 (2005) to ~1.02 (2026): **the cache is not on one price basis and the basis is not
  stationary**, so 50 of 173 strategies are not containment-testable against it at all.

Why these tests were blind until now: `tools/strategy_hub.py::write_all_trades` published six fields and dropped
`exit_reason`, `entry_px`, `exit_px`, `gross_pct`, `cost_bps_rt` and `lev` even though the submissions carry them
on 88.8% / 93.2% / 93.2% / 93.1% / 82.5% / 4.1% of trades. It now publishes all thirteen columns, and
`docs/all_trades_canonical.json` inherits them unchanged. `field_coverage` in the report states the coverage on
every run, so a later reader can tell "absent" from "not passed through".

## Both price panels + a both-leg basis test: containment measured on 80,570 fills (2026-12-07, cycle 55)

The `fill_containment` population above (36,424 fills, 98.65% inside, 42,161 "basis mismatch") is
**withdrawn**. It was measured on a biased subset: the basis ratio divided `entry_px` by the **exit
bar's close**, so the ratio carried the trade's own return. Any engine whose median trade moves more
than 0.5% was classified "different price basis" and dropped — including engines that matched the cache
exactly.

Measured, on the current canonical ledger (105,026 dated trades) and the 75-series panel:

| | pre-fix | corrected |
|---|---|---|
| fills measured | 36,424 | **80,570** |
| both legs inside the stamped day's range | 35,933 (98.65%) | **79,358 (98.50%)** |
| entry-outsides | 321 | 706 |
| exit-outsides | 411 | 925 |
| excluded `price_basis_mismatch` | 42,161 | **1,386** |
| excluded `entry_before_cache_start` | 10,754 | 7,220 |

Two changes, both in `tools/ledger_reconcile.py`:

1. **Basis judged from both legs, not the entry price against the exit close.** Per (strategy, symbol)
   cell (year cell >= 3 samples, cell >= 5, symbol >= 50), the medians of `entry_px / entry-bar close`
   and `exit_px / exit-bar close` must both be within 2% of 1.0. The two populations are far apart — a
   matching panel reads 0.9964-1.0004, a dividend basis difference reads 0.77-1.36 — so the threshold
   sits in a wide gap, not on a cliff. `price_basis` now prints both medians and the fit flag per panel.
2. **Two panels, chosen per cell.** `tools/build_price_panel.py --panel raw` builds an unadjusted
   (as-traded, `auto_adjust=False`) panel beside the dividend-adjusted one, both from yfinance over the
   same 75-symbol universe; the manifest (per-file sha256, fetch time, 0 failures) is published in
   `fill_containment.raw_panel`. A fill is judged on the panel that reproduces its own engine's prices:
   **adjusted n=63,639 (98.30% inside), raw n=16,931 (99.23% inside)**.

Symmetry check that the split is real and not a preference for raw: bond/equity engines stamp raw
prices (TLT medians 1.2291 adjusted vs 0.9964 raw; SPY 1.1268 vs 0.9974), while IEF/LQD/SHY-based rows
stamp **adjusted** prices (1.0004 adjusted vs 0.7713 raw). Crypto and FX are identical on both panels
(BTC-USD 1.0000 / 1.0000), which is why the old formula's exclusion of `HERMES-CRYPTO-VOLTREND20` (old
ratio 0.9249, 4,025 fills) was pure self-inflicted bias.

Proof harness: `tools/verify_fill_containment_basis.py` (7 checks, exit 0). It reproduces the
withdrawn 42,161 exclusions from the pre-fix formula on the current ledger, shows a BD-01/TLT fill
(2005-03-24 -> 2005-03-29) that is outside the adjusted bar's range and inside the raw bar's, shows an
adjusted-basis cell (BH-MSFT/MSFT: adjusted 1.0/1.0, raw 0.9467/0.9556) that must not be judged on the
raw panel, and re-derives the artifact's own `by_panel` sums and `inside_pct`.

Residual, stated plainly: **1,212 fills (1.50%) have at least one leg outside the stamped day's range
on the panel that matches their engine, and 231 of those sit on a bar whose own close is outside its
own high/low** (the cache's defect, not the ledger's). By strategy: HEN-TAC-EQ-RSI2 116 of 2,027
measured (0 on bad bars), FU-01 114 of 12,104 (99 on bad bars), HEN-TAC-ETF-RSI2 103 of 2,006 (0),
FU-05 77 of 5,750 (71), HERMES-N01 59 of 613 (0). The FU-* populations are almost entirely the cache
defect; the HEN-TAC RSI2 pair and HERMES-N01 are the honest open lead - about 5-10% of their fills
cannot be re-derived from the daily bar. That lead is answered in the next section: they are not stop
fills at levels outside the day's range, and only three legs in the whole ledger are unexplained.

What still cannot be tested here, and why: 7,220 fills predate every panel (`entry_before_cache_start`),
8,375 have no price file (symbols like `NVDA10`, `TSLA20`, `n/a` — leveraged-note labels and composites,
which no market series can honestly stand in for), 7,243 carry no fill price, and 226 have a stamped day
missing from the panel that fits their basis. Those stay `<uncertain>`, not violations.

## Every residual outside fill classified, with a control per class (2026-12-07, cycle 56)

The 1,212 outside rows above are **1,631 fill legs** (entry and exit are separate fills; 793 rows have
one leg outside, 419 have both). `tools/classify_fill_residual.py` classifies each leg and publishes
`docs/fill_residual_classification.json`; `tools/verify_fill_residual.py` re-derives every membership from
the panels (8 checks, exit 0, and it fails 2 of 8 on a deliberately mislabelled artifact).

| class | rows | legs | median miss | of which <=2% | symbol's median daily range |
|---|---|---|---|---|---|
| `cache_self_inconsistent` | 231 | 240 | 0.89 | 199 | 1.18 |
| `other_panel_material_fit` | 65 | 112 | 1.85 | 37 | 1.55 |
| `date_shift_localised` | 20 | 28 | 0.97 | 16 | 1.47 |
| `local_window_only` | 886 | 1241 | 1.04 | 851 | 1.26 |
| `near_miss_0.5_2pct` | 5 | 5 | 0.77 | 5 | 1.5 |
| `near_miss_2_5pct` | 2 | 2 | 2.14 | 0 | 1.8 |
| `unexplained` | 3 | 3 | 8.4 | 0 | 1.43 |

What the classes mean, and what each one would have cost to misread:

- **`local_window_only` (1,241 legs, 76.1%)** - the fill price fits *some* bar within +/-20 sessions of the
  stamped date, just not that day's. The median miss is 1.04% while the symbol's median daily range at
  those dates is 1.26%, i.e. the fill sits inside roughly one day's normal movement of the bar. This is
  the class the HEN-TAC RSI2 pair and HERMES-N01 are made of: their fills are plausible for the
  instrument, and the daily bar under-records the session the engine priced.
- **`cache_self_inconsistent` (240 legs)** - the bar itself has its close outside its own high/low. A cache
  defect, not a ledger one; unchanged from cycle 55.
- **`other_panel_material_fit` (112 legs)** - fits the same day on the *other* price panel where the two
  panels differ by >=2% on that date. Real basis evidence, not a knife edge: the panels differ by a median
  1.3% on the 2,206 sampled dates, so this is only claimed where the split is material.
- **`date_shift_localised` (28 legs, 1.7%)** - fits a bar within +/-2 sessions and *nothing* 3-20 sessions
  away. The only shape that is evidence of a date-attribution error, and it is small.
- **`near_miss_*` (7 legs)** and **`unexplained` (3 legs, 0.18% of legs, 0.004% of fills measured)** - the
  honest end of the residual. The three unexplained legs are MSFT 2006-04-05 (8.40% outside the bar),
  SI=F 2004-04-14 (6.37%) and SI=F 2004-03-10 (11.24%); each is listed with its bars in the artifact.

**A class was withdrawn before publication.** The first pass called 556 rows `adjacent_bar_fit` - "the price
fits a neighbouring day, so the date is off by one bar". The control killed it: of 891 legs that fit a bar
within +/-2 sessions, **844 (94.7%) also fit a bar 3-20 sessions away**. A test that fires almost
everywhere is not evidence of a date shift, so the class was replaced by `date_shift_localised`, which
requires both halves (fit near AND fit nowhere in 3-20). That change moved 556 rows to 20. The same run
measured the exact-print alternatives: 71.0% of outside legs match no adjacent open/close at all
(prev_close 85, next_open 101, next_close 206, prev_open 161, same_bar_open 22), so the residual is not a
simple off-by-one fill convention either.

Bottom line for the site: containment stands at **79,358 / 80,570 (98.50%)**, and of the 1,631 outside legs,
1,628 (99.82%) are explained by the cache, the price basis, a local-range price, a localised date shift or a
sub-5% near-miss. Three legs remain unexplained in this taxonomy; none is a case of a price the instrument never traded near
its stamped date, and all three are pre-2007 rows on instruments whose vendor history is thin. **Cycle 57
supersedes this sentence**: the three are exit legs of STOP trades (see the next section), one a gap-through
fill and two on degenerate flat prints.


## Stop fills: the gap-through-stop class (2026-12-07, cycle 57)

The cycle-56 note ended with "three unexplained legs, all pre-2007 rows on instruments whose vendor history is
thin". That explanation was wrong, and the class it hid is not a data defect at all.

**What the three legs actually are.** All three are exit legs of STOP trades on a bar that opened *through* the
stop: MSFT exit 2006-04-28 (stamped 26.536, bar 24.00-24.50), SI=F exit 2004-04-21 from HERMES-N03 (6.5575 on a
6.165 flat print) and from HERMES-N04 (6.858 on the same flat print). The cycle-56 table listed them by their
entry dates (2006-04-05, 2004-04-14, 2004-03-10), which is why they read as a vendor-history problem. They are
not. Two of them sit on a degenerate bar (`high == low`), which no print can be judged against; the MSFT one
sits on a perfectly normal bar where the engine stamped a fill **8.4% above the day's high**.

**Why the classifier missed it.** The cycle-56 taxonomy tests "does the price appear in a bar 3-20 sessions
away" and calls a match `local_window_only`. A stop level is *by construction* a recent price (an ATR multiple
below entry), so that test fires on a gap-through fill every time. The class was structurally blind to stop
fills: 73 of the 104 outside stop fills were labelled `local_window_only` and one of the three residuals was
labelled `unexplained`.

**Measured on every stop exit in the canonical ledger** (`tools/audit_stop_fill_gaps.py`, inputs sha256-stamped;
`docs/stop_fill_gap_audit.json`):

| bucket | rows |
|---|---|
| stop exits | 4,859 |
| fill inside the stamped day's bar | 3,949 (81.3%) |
| fill outside the chosen basis panel but contained by the other panel | 27 |
| fill outside the bar on the basis panel | 130 |
| of those: **`gap_through_stop`** | **85** |
|   - confirmed gap (previous close still beyond the stop) | 68 |
|   - unconfirmed (open beyond the stop, prev close not) | 17 |
|   - also outside the *other* panel (basis-unambiguous) | 53 |
| flat bar (`high == low`, cannot adjudicate) | 28 |
| bad bar (open/close outside low..high) | 14 |
| outside but not a gap and not a bad bar | 3 |
| no bar on the exit date | 757 |
| no basis panel resolves for the cell | 23 |

The 85 are engine defects, not vendor artefacts: the stamp is the stop *level* on a bar whose open is already
beyond it. Each affected trade is overstated by **mean 2.58 pp, median 1.57 pp, max 21.40 pp** (the corrected
fill is the bar's open, which is inside the bar by construction: 85/85). The previous-close control confirms a
real gap for 68 of the 85; the other 17 are marginal (the fill sits just outside the 0.5% containment band).

**Consequence in the published rows.** Recomputing each affected trade at the open and republishing the
per-strategy mean and t (iid): the largest movement is HRV-FUT-1 (-0.10 pp, t 1.83 -> 1.69), then HRV-COM-1
(-0.054 pp, t 1.65 -> 1.60), HERMES-N04 (-0.038 pp, t 3.26 -> 3.17), HEN-TAC-EQ-MOM12 (-0.022 pp) and
HEN-TAC-EQ-RSI2 (-0.013 pp, t 5.18 -> 5.03). No row's mean changes sign and no status or benchmark verdict
flips; the defect is real but small at the strategy level, large at the trade level.

**Fix (9 fill sites in 8 engines).** Every engine that stamped these ledgers filled at `stop` whenever the bar's
low (LONG) or high (SHORT) breached it. The correct fill is `min(open, stop)` for LONG and `max(open, stop)` for
SHORT, because a bar that opens through the stop cannot fill at the stop. Patched, with a comment naming the
convention: `tools/build_hermes_submissions.py::replay`, `tools/ta_candle_sweep.py::backtest`,
`tools/forward_tracker.py::replay`, `tools/hrv_ledger_recovery.py::replay`, `tools/lab_hermes_edge.py`,
`tools/lab_hermes_edge_final.py`, `tools/lab_hermes_edge_r2.py`,
`tools/backtest_crypto_momentum_breakout_swarm.py`, `tools/emit_equity_breakout_pod.py`. Published hub rows keep
their old fills until the next regen from the corrected engines; the audit artifact is the honest statement of
the size of that correction.

**Classifier change.** `tools/classify_fill_residual.py` gains two stop-aware classes ahead of the window tests:
`gap_through_stop` (a stop exit whose bar opened through the stamp) and `vendor_flat_bar` (a stop exit on a
degenerate `high == low` print, which cannot adjudicate the fill either way). Regenerated: `gap_through_stop`
78 rows (0 before), `vendor_flat_bar` 27, `local_window_only` 886 -> 795, **`unexplained` 3 -> 0**, total outside
unchanged at 1,212. The audit measures 85 exit *legs* where the classifier records 78 *rows*; the seven-row gap
is 5 rows whose basis panel differs between the tools and 2 rows where the other panel explained the fill.


## Per-engine fill convention (normative, 2026-12-08)

**Why.** One assumed convention cannot describe every engine. Three measured defects made the
single-convention number a measurement error rather than a ledger verdict:

1. `net_pct = gross_pct - cost_bps_rt`, and `gross_pct` already carries the row's `lev`. The old
   test compared an **unlevered** bar return with `net_pct`.
2. 52 engines stamp **raw** prices; the adjusted panel cannot reproduce them by construction.
3. Engines stamp different conventions (stamped-bar open, stamped-bar close, next-bar open, mixed
   legs). The assignment is a measured engine property, not a policy choice.

**The lattice.** A convention names the bar price of each leg:

| leg field | meaning |
|---|---|
| `same_bar_open` | open of the bar the leg is stamped on (fill-date reading) |
| `same_bar_close` | close of that bar |
| `next_bar_open` | open of the first bar strictly after the stamp (signal-date / tradeable reading) |
| `next_bar_close` | close of that bar |

Twelve combinations exist (3 entry x 4 exit). `next_bar_open -> next_bar_open` remains the default
for engines with no measurable sample; it is not applied to engines whose own prices contradict it.

**The declaration.** `docs/fill_convention_by_engine.json` (schema `fill-convention-by-engine/v1`,
generated by `tools/fill_convention_by_engine.py`) carries, per engine: the price panel, the
convention, the fitted within-25bps share on rows outside the gate sample, the held-out share on
the gate sample, a confidence label, and the mechanism (`BAR_ALIGNED`, `INTRABAR_STOP`,
`INTRADAY_SESSION`, `OFF_BAR_FILLS`, `SMALL_SAMPLE`). `tools/ledger_reconcile.py` reads it and
applies it; the gate's `fill_convention` field names this document and the declaration.

**The comparison.** The bar-derived return is multiplied by the row's `lev` and compared with
`gross_pct`. When `gross_pct` is absent the recorded `cost_bps_rt` is deducted from the prediction
and compared with `net_pct`. Recorded costs cancel in a gross-to-gross comparison: a cost field is
not a fill level, so charging it twice was the old bias.

**Unchanged.** The tolerance stays **25 bps**; the threshold stays **80%** with `matched >= 400`.
Rows a daily bar cannot express (same-day/sub-daily windows, stamps before the panel start, symbols
with no panel series) are excluded **with a reason** and are not counted as failures; their counts
are published in the artifact. An intrabar stop/target exit is never counted as bar-reproducible.

**What this does not settle.** Convention fit cannot distinguish "entry_ts is the fill" (legitimate)
from "entry_ts is the signal date" (look-ahead) when the fitted convention is a same-bar reading.
The look-ahead question remains open and is tracked separately; this section only fixes which
documented convention each engine is measured against.

## T4 is convention fit, not tradeability (2026-12-08, task t_dc7a4d0c)

T4 went green on 2026-12-08 at 89.5% within 25 bps (matched 935). The measurement behind that
number is careful - leverage applied, per-engine panel, convention fitted on rows outside the gate
sample - but what it scores is **self-consistency**, and the gate's published name said more:

| quantity | value |
|---|---|
| engines on a `same_bar*` convention (entry leg on the stamped bar) | 159 / 196 |
| ...of those, with an intraday or off-bar execution stamp | 5 |
| **...of those on daily bars (`intraday_timestamp_share_pct` 0.0)** | **154** |
| **priced rows they carry** | **64,665 / 68,269 = 94.7%** |
| engines whose fills are executable at the convention that fits | 37 + 5 = 42 |

A daily bar's close is only known when that bar ends. A signal read from that close cannot be
filled at it, and because the ledger's `net_pct` was computed from those same bar prices, a
99-100% "fit" proves the ledger reproduces the series it was generated from - it does not prove an
order filled there.

**The choice, stated:** the gate is **renamed to what it measures** -
`price reconciliation` -> **`ledger convention fit`** (metric `convention_fit_of_the_ledger`) - and
the executable reading is measured and published beside it as **T4T**, which fails. Option 1
(force next-bar on every engine and call the resulting number the T4 verdict) was rejected because
that reports a defect of the **emitter** as a defect of the ledger's arithmetic. It is measured
instead of renamed into a pass.

**The executable reading (T4T):** each engine at the convention it could actually have traded -
its own next-bar convention, or a same-bar convention only where the ledger's fill is an intraday
or off-bar execution - leverage applied, gross-to-gross, on its own panel, 25 bps unchanged:

| quantity | value |
|---|---|
| rows scored | 67,317 |
| within 25 bps | 19,866 (**29.5%**) |
| legacy global `tradeable_next_open` sweep (kept) | 19.1% of 920 |

The fix belongs at the emitter (fill on the bar after the signal, then re-mint `net_pct`). No
change to this measurement can make a same-bar close fill executable.

**The gate-sample floor.** A per-engine verdict is issued only at **n >= 20 gate-sample rows**.
Below that the engine is published as `UNSCORED`, never as a pass: 15 of 196 engines reach the
floor, 181 do not, 47 contribute zero rows, and the 15 engines at the floor carry 685 of 1,275
gate-sample rows. The aggregate still runs on every matched row, and the unscored share is
published (`per_engine.rows_carried_by_unscored_engines`) rather than dropped.

**Worked example** (`docs/fill_convention_by_engine.json` -> `worked_example`, engine
`HERMES-CRYPTO-VOLTREND20`, BTC-USD, SHORT, 2014-11-06 -> 2014-11-27): `entry_px` 349.290009 is
the **close** of the 2014-11-06 bar (bar close 349.290009, O/H/L 339.458/352.966/338.424). The
ledger stamps `entry_ts=2014-11-06T00:00:00` and records no signal bar, so the row is reproduced
by `same_bar_close -> same_bar_close` at a gap of 0.0 bps. The fill price is knowable only at the
end of 2014-11-06; a signal read from that same close is simultaneous with the fill, so this row
cannot have been a tradeable order against that signal. Under the forced next-bar reading the
engine still fits at 91.2%, but the portfolio-wide executable rate is 29.5%, not 89.5%.


## Emitter fix: fills on the bar after the signal (2026-12-08, task t_76c97356)

T4T was red because 154 of 196 engines filled on the daily bar their signal was
read from. The fix is at the emitter, not in the scoring: `tools/emitter_fill_remint.py`
re-prices every trade on an engine measured as `NON_TRADEABLE_FILL` under the
contract above and records both bars on the trade:

| field | meaning |
|---|---|
| `signal_bar` | the bar the signal was read from (the close of this bar) |
| `entry_fill_bar` | the bar whose **open** is `entry_px`; strictly after `signal_bar` |
| `exit_signal_bar` / `exit_fill_bar` | the same pair for the exit leg |
| `fill_convention` | `next_bar_open_to_next_bar_open` |
| `signal_source` | `recorded signal_ts` when the ledger recorded an earlier signal, else `entry stamp` |
| `fill_remint.previous` | the pre-fix entry/exit price and return, kept for audit |

Two cases are distinguished, because the ledger is not uniform:

* **A prior signal is recorded** (`signal_ts` precedes the entry stamp) and the
  recorded entry price already sits on the entry stamp's bar. That fill is
  already post-signal; the price is kept and only the exit leg is moved, since no
  exit-signal bar is ever recorded. The measurement now scores it against
  `signal_bar`, so its tradeability is proven rather than inferred.
* **No prior signal is recorded**, or the signal stamp equals the entry stamp.
  The entry stamp is then the signal bar and the fill moves to the open of the
  next bar. This is the conservative reading: the ledger cannot prove the entry
  stamp was a fill date, so the emitter records the signal bar explicitly.

A row with no price panel, a stamp before the panel starts, or no bar after a
stamp is **left untouched and counted by reason**; nothing is dropped.

The re-mint republishes `gross_pct` and `net_pct` at the row's **declared**
cost, and every statistic derived from the ledger is re-minted from the new
values in the same pass: n, mean, t (single cluster mint), PF, win rate, IS/OOS,
the gated holdout, and DSR (single DSR mint). The before/after per engine is
published in `docs/review_2026-12-08/FILL_REMINT_DIFF.json` and `.md`. Thresholds
did not move: **25 bps**, **80%**, **n >= 400**.

Result, measured on the ledger this pass publishes:

| quantity | before | after |
|---|---|---|
| T4T within 25 bps | 19,866 / 67,317 = **29.51%** | 64,145 / 67,317 = **95.29%** |
| engines on `NON_TRADEABLE_FILL` | 154 | **0** |
| T4 convention fit | 89.5% of 935 | 96.5% of 935 |

The re-mint also normalises **276 rows on 5 engines** whose `net_pct` had been
recorded as a fraction (0.115 for an 11.5% move) rather than percent; they are
counted separately in the diff so the fill model is not credited with a unit
correction. Every other row's only change is the fill bar.

The legacy global `tradeable_next_open` sweep is kept in
`docs/ledger_reconciliation.json -> price_reconciliation.convention_sweep` and
now reads 67.0% of 920: it scores the recorded signal/fill bars, so it is no
longer measuring a stamp that is known to be a fill date as if it were a signal.

Regeneration recipe (needs the price panels at `~/diag/edge/data` and `data_raw`):

    python tools/emitter_fill_remint.py --report   # measure + publish the diff
    python tools/emitter_fill_remint.py --apply    # re-mint hub, summary, export, trade_log
    python tools/remint_hub_clusters.py --apply    # single cluster/t mint
    python tools/remint_hub_dsr.py                # single DSR mint
    python tools/canonicalize_ledger.py
    python tools/fill_convention_by_engine.py
    python tools/ledger_reconcile.py --json docs/ledger_reconciliation.json
    python tools/verify_action_plan.py
    # refresh the rows the re-mint moved (needs the review hub builder):
    REVIEW_HUB_BUILDER=<pinned tools/strategy_hub.py> \
        python tools/render_review_rows.py --ids <affected ids> --apply
    python tools/remint_hub_clusters.py --apply   # re-assert split/t cells on the page
    python tools/sync_render_rescope_rule.py      # re-scoped rule text (EQ-05)
    python tools/build_state.py && python tools/build_readiness.py
    python tools/gate_render.py --stamp

`python tools/emitter_fill_remint.py --check` is panel-free and runs in CI: it
fails if a reminted trade loses its signal/fill bars, if `net_pct` stops
reproducing `gross_pct - cost/100`, or if the published n/mean/PF stop
reproducing from the embedded ledger. A ledger that silently reverts to
same-bar fills can no longer pass.
