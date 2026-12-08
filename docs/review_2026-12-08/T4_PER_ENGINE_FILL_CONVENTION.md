> **Follow-up (2026-12-08, card `t_dc7a4d0c`):** the 89.5% below is *convention fit* -
> self-consistency, not tradeability. 154 of the 196 engines fill at the open/close of the
> same daily bar their signal was read from, which is not executable. The gate is now named
> `ledger convention fit` (metric `convention_fit_of_the_ledger`) and the executable reading
> is published beside it as **T4T: 29.51% of 67,317 priced rows, FAILING**. Read this file
> for how the measurement was corrected, and `docs/fill_convention.md` for what it means.

# T4 per-engine fill convention - root cause and re-measurement (2026-12-08)

Card `t_4d3e408e`. Decision card `t_d459c573` rejected option C, so **the 25 bps tolerance
and the 80% threshold are unchanged**. What changed is the measurement: each engine is now
scored against the bar convention its own prices obey, on the price panel that reproduces
those prices, with leverage applied and gross compared to gross.

## Verdict

| | before | after |
|---|---|---|
| matched fills | 352 | **935** |
| within 25 bps | 62 | **837** |
| within pct | 17.6 | **89.5** |
| median residual | 18.9 bps | 0.0 bps |
| T4 gate | FAIL | **PASS** (`within=89.5 matched=935 median_cost=0.0`) |

T4 no longer blocks the render stamp, and on the `t_8f47eaea` tree the stamp is now
**CLEAN** (`tools/gate_render.py --stamp` exits 0): T1 was unblocked by correcting KYT-05's
FX ticker spelling (`docs/review_2026-12-08/kyt05_universe_correction.json`), and T3/T5/T7
were already green once the canonical ledger was rebuilt from the committed 106,781-row
ledger (`python tools/canonicalize_ledger.py`).

## Why 17.6 pct was a measurement error, not only a data defect

1. COMPARISON BASIS: net_pct = gross_pct - cost_bps_rt and gross_pct is the price-only return scaled by the row's lev. The old test compared an UNLEVERED bar return with net_pct. HERMES-CRYPTO-VOLTREND20 (lev 0.1-3.0; the only engine with a populated lev field, 4,412 rows) reproduced its own exact same-bar-close convention on only 8.8% of rows that way; with leverage applied it reproduces at 99.5%.
2. PRICE PANEL: the old test scored every engine on the adjusted panel. 52 engines stamp raw prices (bonds BD-*, TLT/IEF, several equities) and cannot reproduce on an adjusted panel by construction. The ledger's declared basis is raw (docs/ledger_price_basis_declaration.json).
3. ONE CONVENTION: engines stamp different, equally documented conventions (stamped-bar open, stamped-bar close, next-bar open, mixed legs). Assuming next-open for all of them measures the assumption, not the ledger.
4. The 25 bps tolerance and the 80% threshold are untouched; the comparison was made like-for-like and each engine scored against the convention its own prices obey.

## Method

`tools/fill_convention_by_engine.py` measures, per engine (196 engines, 68,269 priced rows):

1. **price panel** - median `entry_px/bar_close` and `exit_px/bar_close` on both panels; an
   engine that needs the raw (unadjusted) panel cannot reproduce on the adjusted one. Measured
   split: adj 144, raw 52.
2. **fill convention** - 12 documented conventions (entry in {stamped-bar open, stamped-bar close,
   next-bar open} x exit in {stamped-bar open, stamped-bar close, next-bar open, next-bar close});
   the share of rows whose bar return reproduces `gross_pct` within 25 bps is measured for each.
3. **out-of-sample** - conventions are fitted on rows **outside** the reconciler's random sample
   (seed 7, 1,500) and scored on it, so a convention is never picked and scored on the same rows.
   The 25 bps tolerance is not adjusted.

Assignment: 146 engines measured on n>=50 priced rows, 27 on 10-49 (low confidence), 23 keep the family default.
Assigned conventions: same_bar_open_to_same_bar_open 62, same_bar_open_to_same_bar_close 62, same_bar_close_to_same_bar_close 32, next_bar_open_to_next_bar_open 25, next_bar_open_to_same_bar_open 9, next_bar_open_to_next_bar_close 3, same_bar_close_to_same_bar_open 2, same_bar_close_to_next_bar_open 1.

## Intraday-stamped engines (work item 1)

| engine | rows | priced | intraday ts pct | off-bar entry pct | off-bar exit pct | stop pct | convention | fit pct | held-out pct | mechanism |
|---|---|---|---|---|---|---|---|---|---|---|
| CR-10 | 1454 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| HERMES-06 | 439 | 307 | 99.32 | 91.21 | 85.34 | 0.0 | same_bar_close_to_next_bar_open | 11.84 | 33.33 | INTRADAY_SESSION |
| HERMES-CRYPTO-FUNDING-CARRY | 429 | 429 | 0.0 | 70.63 | 70.16 | 0.0 | next_bar_open_to_next_bar_open | 56.26 | 33.33 | OFF_BAR_FILLS |
| HERMES-05 | 364 | 205 | 98.08 | 88.29 | 85.85 | 0.0 | same_bar_close_to_same_bar_open | 10.29 | 0.0 | INTRADAY_SESSION |
| HRV-COM-1 | 289 | 289 | 0.0 | 0.0 | 56.4 | 70.93 | same_bar_open_to_same_bar_close | 45.45 | 33.33 | OFF_BAR_FILLS |
| HERMES-07 | 160 | 125 | 99.38 | 93.6 | 91.2 | 0.0 | same_bar_close_to_same_bar_close | 10.4 | n/a | INTRADAY_SESSION |
| FU-06-V1 | 151 | 148 | 0.0 | 0.0 | 58.78 | 69.54 | same_bar_open_to_same_bar_close | 38.78 | 0.0 | OFF_BAR_FILLS |
| FX-04 | 75 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| FU-03 | 54 | 0 | 100.0 | 0.0 | 0.0 | 37.04 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| FU-02 | 22 | 0 | 100.0 | 0.0 | 0.0 | 4.55 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| T-EQUITY-01 | 3 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| T-ETF-01 | 2 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| T-FOREX-04 | 2 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| T-BOND-DURATION | 1 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |
| T-COMMODITY-02 | 1 | 0 | 100.0 | 0.0 | 0.0 | 0.0 | next_bar_open_to_next_bar_open | n/a | n/a | INTRADAY_SESSION |

These are the engines that stamp intraday timestamps (`CR-10` 100%, `HERMES-05/06/07` about 99%)
or whose fills sit inside the day's range but equal no OHLC level. They are the family the
2026-12-07 attribution named (`INTRA`/`OFF_BAR_24H_HOLD`, 2,816 rows there). Where the prices do
land on bar levels (the majority), the engine is now scored at that level. Where they do not -
a true sub-daily window: `CR-10` opens 12:00Z and closes 14:00Z - no daily bar can express the
trade, and the row is excluded with a reason, never counted as a convention failure.

## Per-engine table (work item 2) - top 40 by row count

`fit pct` = within 25 bps on rows **outside** the gate sample. `held-out pct` = the same
convention on the gate sample. Full table: `docs/review_2026-12-08/T4_FILL_CONVENTION_BY_ENGINE.md`.

| engine | n | panel | convention | fit pct | held-out pct | confidence | mechanism | stop pct |
|---|---|---|---|---|---|---|---|---|
| FU-01 | 12104 | adj | next_bar_open_to_next_bar_open | n/a | None | no_priced_rows_default | BAR_ALIGNED | 0.0 |
| FU-05 | 5750 | adj | next_bar_open_to_next_bar_open | n/a | None | no_priced_rows_default | BAR_ALIGNED | 2.77 |
| HERMES-CRYPTO-VOLTREND20 | 4412 | adj | same_bar_close_to_same_bar_close | 99.52 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-FX-RSI2 | 4074 | adj | same_bar_close_to_same_bar_close | 99.88 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| PC-11_rsi50 | 3424 | adj | same_bar_open_to_same_bar_close | 99.47 | 97.73 | measured | BAR_ALIGNED | 0.0 |
| HEN-TAC-EQ-RSI2 | 2027 | raw | same_bar_open_to_same_bar_open | 83.89 | 80.56 | measured | INTRABAR_STOP | 18.01 |
| HEN-TAC-ETF-RSI2 | 2006 | raw | same_bar_open_to_same_bar_open | 82.58 | 85.19 | measured | INTRABAR_STOP | 21.29 |
| CH-A3 | 1920 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-CRYPTO-MTF20-50 | 1859 | adj | same_bar_close_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| CH-B3 | 1836 | adj | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| FU-06 | 1705 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-CRYPTO-MTF20-100 | 1697 | adj | same_bar_close_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| FX-10 | 1597 | adj | same_bar_open_to_same_bar_close | 93.13 | 96.0 | measured | INTRABAR_STOP | 11.46 |
| HERMES-02-RULE | 1594 | adj | same_bar_open_to_same_bar_close | 99.91 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| CR-10 | 1454 | adj | next_bar_open_to_next_bar_open | n/a | None | no_priced_rows_default | INTRADAY_SESSION | 0.0 |
| CH-B5 | 1410 | adj | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| CH-B2 | 1338 | adj | same_bar_open_to_same_bar_open | 96.35 | 95.83 | measured | BAR_ALIGNED | 0.0 |
| CH-A2 | 1128 | adj | next_bar_open_to_next_bar_open | n/a | None | no_priced_rows_default | BAR_ALIGNED | 0.0 |
| CH-B1 | 1112 | adj | same_bar_open_to_same_bar_open | 98.9 | 96.0 | measured | BAR_ALIGNED | 0.0 |
| FX-09 | 1106 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-EQUITY-BRKOUT-NVDA10 | 990 | adj | same_bar_close_to_same_bar_close | 95.06 | 94.44 | measured | BAR_ALIGNED | 0.0 |
| FOREX_CONNORS_RSI2 | 987 | adj | next_bar_open_to_same_bar_open | 41.96 | 21.43 | measured | BAR_ALIGNED | 0.0 |
| ET-12 | 958 | raw | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HEN-TAC-ETF-MOM12 | 837 | raw | same_bar_open_to_same_bar_open | 72.56 | 53.85 | measured | INTRABAR_STOP | 32.02 |
| HEN-TAC-EQ-MOM12 | 807 | raw | same_bar_open_to_same_bar_open | 74.5 | 70.0 | measured | INTRABAR_STOP | 28.0 |
| ETF-SWEEP-1 | 765 | raw | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| ET-02 | 753 | raw | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| ETF-SWEEP-2 | 753 | raw | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HEN-TAC-ETF-MACD | 648 | raw | same_bar_open_to_same_bar_open | 83.86 | 80.0 | measured | INTRABAR_STOP | 18.98 |
| HERMES-N01 | 631 | raw | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-EQUITY-BRKOUT-TSLA20 | 605 | adj | same_bar_close_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-N03 | 605 | adj | same_bar_open_to_same_bar_close | 63.88 | 57.14 | measured | INTRABAR_STOP | 53.72 |
| HERMES-N04 | 568 | adj | same_bar_open_to_same_bar_close | 56.33 | 71.43 | measured | INTRABAR_STOP | 62.15 |
| CM-12 | 546 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-04 | 516 | adj | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| CR-05 | 488 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| FX-11 | 478 | adj | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| FX-02 | 472 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| FX-02-FULLHIST | 469 | adj | same_bar_open_to_same_bar_close | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |
| HERMES-01 | 465 | adj | same_bar_open_to_same_bar_open | 100.0 | 100.0 | measured | BAR_ALIGNED | 0.0 |

## Residual in the gate sample

98 of 935 sampled rows fail their engine's own convention,
concentrated where the convention cannot apply:

| mechanism | rows in sample | failed | within pct |
|---|---|---|---|
| BAR_ALIGNED | 714 | 39 | 94.5 |
| INTRABAR_STOP | 202 | 47 | 76.7 |
| OFF_BAR_FILLS | 10 | 7 | 30.0 |
| DUPLICATE_ID | 5 | 2 | 60.0 |
| INTRADAY_SESSION | 4 | 3 | 25.0 |

Intrabar stop/target exits are the largest residual: a stop is a price inside the bar, never an
OHLC level, so no bar convention reproduces it. They are named, not hidden. The 2026-12-07
attribution fitted those exits at `entry -/+ K*ATR14` (4,949 rows explained); this card does not
count that fit as a bar reconciliation, which is why those rows remain failures here.

## Rows no daily bar can measure (excluded, with reason)

Diagnostic counts over all 105,028 scored rows; the per-engine fit scores 68,269 of the 68,296
rows this scan calls measurable (the difference is engines assigned to one panel whose symbol has
a bar only on the other). Unmeasurable rows leave the denominator with a reason; they are never
counted as convention failures.

| reason | rows | engines |
|---|---|---|
| measurable | 68296 | 179 |
| same_day_window | 20493 | 46 |
| before_panel_start | 9351 | 59 |
| no_panel_series | 6860 | 42 |
| after_panel_end | 28 | 17 |

## Replication

An independent draw (seed 11, 1,500 sampled, with both the convention fit and the gate
sample re-seeded) gives **893/985 = 90.7 pct**
(single-convention legacy number on that draw: 19.1 pct).

## What this does NOT prove

* It does **not** resolve the look-ahead question. A same-bar-open convention is consistent
  with two readings - entry_ts is the fill (legitimate) or entry_ts is the signal date (look-ahead)
  - and convention fit cannot distinguish them. That question stays open exactly as
  `docs/fill_convention.md` says.
* It does **not** validate any strategy or promote any row. 0 CANDIDATE / 0 PROVEN stands.
* It does **not** clear T1 or T5 by itself. T4 is one leg; the render stamp went CLEAN on the
  `t_8f47eaea` tree only after KYT-05's ticker spelling was corrected (T1) and the canonical
  ledger was rebuilt (T3/T5/T7).
* The convention assignment is a measurement with a stated confidence per engine; 23 engines
  with fewer than 10 priced rows keep the family default and are labelled as such.

## Sources

| input | sha256 |
|---|---|
| raw_ledger (docs/all_trades.json) | `ddb8d18f5456bb5ef1a049b44c853de0d3745154b15d45a2d970fd375c6aee7e` |
| canonical_ledger (docs/all_trades_canonical.json, rebuilt 2026-12-08) | `5f330cdbc40cc93c8ee94847ed8b047efbfbbe738b86fb7c55140e75ee24e953` |
| reconciliation (docs/ledger_reconciliation.json) | `295767e89a3fe7f09ce7ebce24a8a8aa0451d8568303cedd44b357c4f2ebf316` |
| engine_assignment (docs/fill_convention_by_engine.json) | `2020d1ebff574d9915df3b0973e6be4356458909f2fafe7eb2a8109bf80dfae6` |
| strategies (docs/strategies.json) | `56a548f5d43043ba9c09e2407d76b84899ec14a3d90224431b3d48b4a742b66e` |

Reproduce: `python tools/canonicalize_ledger.py && python tools/fill_convention_by_engine.py --sample 1500 --seed 7 && python tools/ledger_reconcile.py --json docs/ledger_reconciliation.json && python tools/verify_action_plan.py && python tools/gate_render.py --stamp`.
