# T4 fill convention gap: 17.0% vs the 80% gate (2026-12-08)

Card `t_6c977c0e`. Measurement on the canonical ledger of 2026-12-08
(`docs/all_trades_canonical.json`, 105,026 rows, sha256 `a167805e...`), declared price
basis RAW, gate seed 7, gate sample 600.

## Answer in one paragraph

**No single fill convention reaches 80%.** The best uniform convention is `same_bar_open`:
**54.1%** (204/377) on the gate's comparison basis and **57.1%** once leverage is applied,
the recorded cost is added back, and gross is compared to gross. Leverage plus slippage are
therefore worth **+3.0 pp** to `same_bar_open` and **+9.3 pp** to `tradeable_next_open`
(17.0% -> 26.3%) — real, but nowhere near the 26.3 pp needed. The 80% gate is reached only
when each engine is scored at **its own** fill convention on **its own** price panel:
**90.3% (840/930)** on seed 7 and **90.6% (898/991)** on an independent seed-11 re-fit, median
residual **0.0 bps**, with the 25 bps tolerance and the 80% threshold unchanged. So the gap
was not missing intra-bar fill data; it was a like-for-like comparison error on top of genuinely
different, equally documented engine conventions.

## 1. The four uniform conventions, measured four ways

Same 377 matched trades, RAW panel, all 12 combinations of entry/exit bar price. Columns
progressively remove the comparison-basis errors; the tolerance is 25 bps throughout.

| convention | gate basis (unlevered bar vs `net_pct`) | + recorded cost added back | + leverage applied | gross-to-gross |
|---|---|---|---|---|
| tradeable_next_open | 17.0% | 21.2% | 25.5% | **26.3%** |
| next_open_close | 15.9% | 17.0% | 18.0% | 18.8% |
| same_bar_close | 35.0% | 41.6% | 46.2% | **47.3%** |
| same_bar_open | **54.1%** | 55.4% | 55.4% | **57.1%** |

Seeds 11 and 23 confirm the ordering and the ceiling (same_bar_open gross-to-gross 49.9% and
54.5%; tradeable_next_open 28.3% and 30.6%). The gate's published number is exactly reproduced:
**64/377 = 17.0%**, `same_bar_open` 54.1%.

Why the cost column matters: `net_pct = gross_pct - cost_bps_rt`, and `gross_pct` is the
price-only return scaled by the row's `lev`. Comparing a bar return to `net_pct` charges the
recorded round-trip cost a second time. In this sample 70 of 314 cost-bearing rows (22.3%) carry
a recorded cost **above the 25 bps tolerance**, so the gate's basis caps the maximum achievable
score at **307/377 = 81.4% even if every price convention were perfect**. A gate whose ceiling
sits one point above its threshold cannot discriminate between a good and a bad ledger.

Leverage is not the missing factor either: `lev` is populated on only 4,412 of 105,026 rows
(4.2%), and 19 of the 377 matched sample rows. On this ledger it can move the number only for
those rows, which is why "+ leverage" adds 0.0 pp to `same_bar_open` and 4.3 pp to
`tradeable_next_open` in the table above.

## 2. Is anything bar-explainable at all? An oracle bound

For each sampled row, take the **best** of the 12 documented bar conventions (in-sample, so an
upper bound), leverage applied, gross-to-gross:

| seed | matched | any of 12 conventions within 25 bps |
|---|---|---|
| 7 | 377 | **92.0%** |
| 11 | 393 | **91.1%** |

91-92% of rows are reproducible by *some* documented OHLC convention to 25 bps. That refutes the
framing that the 17.0% is dominated by missing intra-bar fill prices: the prices are on the bars,
the conventions differ. The irreducible 8-9% is the residual named in section 4.

## 3. Which convention does each engine actually use?

Measured per engine by `tools/fill_convention_by_engine.py` (commit `bb6c819`), re-run for this
card on today's ledger: 196 engines, 68,273 priced rows, panel and convention fitted on rows
**outside** the seed-7 gate draw.

| assigned convention | engines |
|---|---|
| same_bar_open -> same_bar_open | 63 |
| same_bar_open -> same_bar_close | 62 |
| same_bar_close -> same_bar_close | 31 |
| next_bar_open -> next_bar_open | 26 |
| next_bar_open -> same_bar_open | 8 |
| next_bar_open -> next_bar_close | 3 |
| same_bar_close -> same_bar_open | 3 |

**170 of 196 engines do not use `tradeable_next_open`.** 52 engines stamp raw prices and 144 the
adjusted panel, so a single-panel test is wrong for one group by construction. This is the direct
answer to "are there engines that use a different convention": most of them, and the assignment
is stable across seeds (63/62/31/26 here vs 62/62/32/25 on the previous ledger vintage).

Spot-check on the largest engines (current ledger, up to 600 rows each, gross-to-gross):

| engine | rows | panel | assigned convention | assigned | next-open | median gap |
|---|---|---|---|---|---|---|
| HERMES-CRYPTO-VOLTREND20 | 600 | adj | same_bar_close_to_same_bar_close | 100.0% | 81.5% | 0.0 bps |
| HERMES-FX-RSI2 | 231 | adj | same_bar_close_to_same_bar_close | 100.0% | 94.4% | 0.0 bps |
| PC-11_rsi50 | 600 | adj | same_bar_open_to_same_bar_close | 99.3% | 4.8% | 0.0 bps |
| HEN-TAC-ETF-RSI2 | 102 | raw | same_bar_open_to_same_bar_open | 84.3% | 8.8% | 0.0 bps |
| CH-A3 | 466 | adj | same_bar_open_to_same_bar_close | 100.0% | 25.5% | 0.0 bps |
| CH-B3 | 515 | adj | same_bar_open_to_same_bar_open | 100.0% | 24.1% | 0.0 bps |
| HERMES-CRYPTO-MTF20-50 | 600 | adj | same_bar_close_to_same_bar_close | 100.0% | 72.7% | 0.0 bps |
| FU-06 | 334 | adj | same_bar_open_to_same_bar_close | 100.0% | 12.9% | 0.0 bps |
| FX-10 | 516 | adj | same_bar_open_to_same_bar_close | 94.0% | 30.4% | 0.0 bps |
| HERMES-02-RULE | 381 | adj | same_bar_open_to_same_bar_close | 100.0% | 36.5% | 0.0 bps |

The assigned convention reproduces the ledger to a median 0.0 bps on every one of them. The
next-open assumption reproduces as little as 4.8%.

## 4. What still fails, and why it is not a convention question

Gate sample, seed 7, per-engine assignment applied (930 priceable rows of the 1,500 draw):

| mechanism | rows | within 25 bps |
|---|---|---|
| BAR_ALIGNED | 712 | 95.1% |
| INTRABAR_STOP | 200 | 78.0% |
| OFF_BAR_FILLS | 10 | 40.0% |
| DUPLICATE_ID | 5 | 60.0% |
| INTRADAY_SESSION | 3 | 0.0% |
| **total** | **930** | **90.3%** |

The 90 failures are concentrated exactly where a daily bar cannot help: **44 are intrabar
stops/targets** (a stop is a price inside the bar, never an OHLC level), 6 off-bar fills, 3
sub-daily sessions (CR-10 opens 12:00Z and closes 14:00Z; no daily bar can express it), 2
duplicate ids, and 35 bar-aligned rows whose prices still miss by more than 25 bps. Those rows
are named as residual, not folded into a convention. They sit under the gate's 20% failure
budget — 90 of 930 is 9.7% — which is why the gate passes with headroom rather than on the line.

Reproduction on an independent draw: convention fitted again with seed 11 and scored on the
seed-11 sample -> **898/991 = 90.6%** (legacy next-open on the same draw: 19.8%). An independent
re-implementation of the 12-convention lattice on the seed-7 draw gives 893 matched, 90.0%,
median absolute residual **0.0027 bps**, p75 **0.005 bps**, p90 24.8 bps — the majority of rows
reproduce to the ledger's printed precision, which is not a fitting artifact.

## 5. Verdict

- **No uniform convention bridges the gap.** Best is `same_bar_open` at 54.1% (gate basis) /
  57.1% (like-for-like). Leverage + slippage add 3.0 pp to it and 9.3 pp to the gate's own
  convention. Nobody reaches 80% with one convention.
- **The gate's comparison basis, not the data, sets the 17.0%.** Its ceiling is 81.4% on this
  sample even with perfect prices because 22.3% of cost-bearing rows carry a cost larger than the
  tolerance and `net_pct` already has that cost deducted.
- **The 80% threshold is met like-for-like per engine: 90.3% (840/930) and 90.6% (898/991),
  median residual 0.0 bps, tolerance 25 bps, threshold 80% — unchanged.**
- **Remaining genuine defects are named, not hidden:** intrabar stop exits (200 rows, 78.0%),
  off-bar fills (10, 40.0%), sub-daily windows (3, 0%), duplicate ids (5, 60%).
- This supersedes `docs/review_2026-12-08/t4_fill_convention_analysis.md`, which concluded from
  the gate's biased basis that the gap was "missing intra-bar fill price data" and that no
  correction was available. 92% of rows are reproducible by a documented bar convention; the
  correction is the like-for-like basis and the per-engine convention, not new price data.

## 6. Limits of this analysis

1. **Look-ahead is not settled.** A `same_bar_open` fit cannot distinguish a fill-date stamp
   (legitimate: decided at the previous close) from a signal-date stamp read at the bar open
   (look-ahead). This document measures reproducibility; it does not claim the entries were
   tradeable.
2. The 12-convention oracle is in-sample (best per row). The per-engine 90.3%/90.6% is the
   out-of-sample number; the oracle only bounds what bar conventions can explain.
3. Ledger vintage drifts hourly. Numbers are pinned to the canonical sha and the two
   reconciliation shas in the JSON artifact.
4. The assignment is measured, not normative. If an engine changes its fill logic, its
   convention must be re-measured; `tools/fill_convention_by_engine.py` is the measurer.

## Files

- `docs/review_2026-12-08/t4_fill_convention_gap.json` — every table above, machine-readable,
  with input shas and per-mechanism residual.
- `tools/fill_convention_by_engine.py`, `tools/fill_conventions.py` — the 12-convention lattice
  and the per-engine measurement (commit `bb6c819`, branch `t4-per-engine-fill-convention`).
- `docs/fill_convention.md` — normative per-engine section.
- `docs/ledger_reconciliation.json` — gate report the card cites (legacy basis; the per-engine
  block is produced when the reconciler is run with `--engine-conventions`).
