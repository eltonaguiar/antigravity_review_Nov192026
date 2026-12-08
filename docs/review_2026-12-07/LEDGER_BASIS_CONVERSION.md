# Ledger price basis: one declared basis, and a recorded fill convention

Task `t_e34ddeaf`. Builds on `docs/review_2026-12-07/ledger_panel_basis_map.json`; **no earlier artifact is
edited**. Tool: `tools/ledger_basis_convert.py` (deterministic, re-runnable). New files in this directory:

| artifact | what it is |
|---|---|
| `ledger_symbol_basis_table.json` | basis + per-date factor per symbol, plus the 537 (engine, symbol) cells behind it |
| `all_trades_basis_converted.csv` | every ledger row with its converted price and the factor used, per leg |
| `ledger_basis_converted_reconcile.json` | the reconciliation, cohorts, attribution, engine conventions, hashes |
| `ledger_basis_converted_reconcile_trades.csv` | per-trade reconciliation rows (matched and excluded, with the reason) |
| `LEDGER_BASIS_CONVERSION.md` | this note |

## 1. The measurement, one level below the map

`t_8472bf97` assumed the ledger was uniformly RAW, the gate ADJUSTED, and a rebuild on one basis would close
the gap. The map showed that is false. It is still one level too coarse:

| level | measurement | result |
|---|---|---|
| symbol (the map's level, extended to all 75 panel files) | ledger px / panel px, both legs, both panels | {'ADJUSTED': 7, 'NO_ADJUSTMENT': 49, 'NO_LEDGER_TRADES': 11, 'RAW': 7, 'UNMEASURED_NO_BAR': 1} |
| (engine, symbol) cell | same test, 537 cells | {'raw': 120, 'adj': 67, 'no_basis_difference': 348, 'unresolved': 2} |

**20 panel-covered symbols carry BOTH raw-priced and adjusted-priced
engines**: AAPL, HYG, IEF, IWM, LQD, MSFT, NVDA, QQQ, SHY, SPY, TLT, XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY.
The map's 21 raw / 21 adjusted split is a trade-weighted majority over engines. Converting at symbol level would
have moved every row of a minority engine the wrong way by the full adjustment factor - at last-common-date
levels that is LQD 32.2%, TLT 26.7%, IEF 22.5%, SHY 19.6%, SPY 16.4%, QQQ 7.6%. LQD, cell by cell:

| engine | cell verdict | legs | median px / raw bar | median px / adj bar |
|---|---|---|---|---|
| CH-B2 | adj | 1084 | 0.663868 | 1.0 |
| CH-C6 | adj | 692 | 0.69779 | 1.0 |
| ET-06 | raw | 624 | 1.0 | 1.54974 |

and SPY, where the minority is the adjusted side:

| engine | cell verdict | legs | median px / raw bar | median px / adj bar |
|---|---|---|---|---|
| HEN-TAC-ETF-RSI2 | raw | 2548 | 1.0 | 1.190583 |
| CH-A1 | adj | 1104 | 0.822227 | 1.0 |
| HERMES-N07 | raw | 1104 | 1.0 | 1.189103 |
| CH-B1 | adj | 1100 | 0.821023 | 1.0 |
| EQ-08 | raw | 1100 | 1.0 | 1.194943 |
| ET-05 | raw | 1100 | 1.0 | 1.189122 |
| HEN-TAC-ETF-MOM12 | raw | 1100 | 1.0 | 1.181182 |
| HEN-TAC-ETF-MACD | raw | 858 | 1.0 | 1.189103 |

Against the map's own labels, on the 42 symbols it measured: **14 agree, 28 are panel-identical (label
arbitrary), 0 conflicts**. Every symbol the map labelled raw is RAW here and every one it labelled adjusted is
ADJUSTED here; the remainder are the symbols whose two panels are identical, where the map itself notes the
label is arbitrary (GLD, BTC-USD, DOGE-USD). Two cells are `unresolved` (the price matches neither panel) and
10 rows ride them; they are excluded and counted, not converted.

## 2. The conversion: ADJUSTED, per trade date, with the factor kept

* `factor(date) = adj_close / raw_close`, applied **per trade date**. The adjustment is a pure per-date
  multiplicative scale on all four OHLC fields (`open_close_scale_max_err_pct` is ~0 for every symbol in the
  table), so a close-derived factor is exact for an open fill.
* Per-row auditable columns: `entry_px_stamped`, `entry_px`, `entry_px_factor`, `exit_px_stamped`, `exit_px`,
  `exit_px_factor`, `price_basis_before`, `conversion_status`, `net_pct_stamped`, `net_pct`, `cost_bps_used`,
  `cost_source`, `fill_convention`. Reversible per row: `converted = stamped * factor`.
* Restated P&L: converting to adjusted changes the return by the dividends accrued inside the hold, so `net_pct`
  is restated on the declared basis (`gross = signed(exit/entry-1)*lev`, `net = gross - cost`) **and the stamped
  value is kept beside it**. Nothing published is overwritten.
* Cost: `cost_bps_rt` is recorded on 82,701 rows. It is absent on 10,907 rows, and on those the engine's own
  `gross_pct - net_pct` still implies the round-trip charge it took; that implied cost is carried forward
  (`cost_source = implied_from_stamped_gross_minus_net` - 6,203 of the 16,474 converted rows) instead of
  restating them as cost-free, which would have manufactured a 10 bps bias in the reconciliation.

Every row's disposition, summing to the ledger:

| conversion status | rows |
|---|---|
| no_basis_difference | 61551 |
| converted_to_adjusted | 16474 |
| no_panel_series | 10778 |
| no_adjustment_data_vintage | 5870 |
| already_adjusted | 5492 |
| no_fill_price | 2566 |
| reconciled_on_raw_panel_identical_basis | 2273 |
| no_factor_for_stamp_date | 12 |
| basis_unresolved | 10 |

**Independent verification that the converted prices are on the adjusted panel** - converted price against the
adjusted bar the engine's own recorded convention points at, with no return arithmetic involved:

| status / engine confidence | legs | median abs err | p90 abs err |
|---|---|---|---|
| already_adjusted / identified | 9618 | 1.718e-05% | 6.566e-05% |
| already_adjusted / unresolved | 248 | 8.21e-06% | 2.403e-05% |
| converted_to_adjusted / identified | 28694 | 1.6e-07% | 1.59e-06% |
| converted_to_adjusted / unresolved | 4254 | 3.9e-07% | 0.73866077% |
| no_basis_difference / identified | 105470 | 4.9e-07% | 2.515e-05% |
| no_basis_difference / unresolved | 12317 | 0.09940406% | 2.3739006% |

Converted rows under identified engines land on the adjusted bar to **1.6e-07%**
median, 1.59e-06% at p90 - exact to float rounding. The tail in
`unresolved` engines is the unknown fill convention of those engines, not the basis (their basis cells passed the
level test).

## 3. The fill convention: measured per engine, written per trade

The card proposed next-open fills because the residual sat 10-40 bps below the close. Measured on the corrected
basis, that does not hold:

| one convention for everyone | n | within 25 bps | median signed gap |
|---|---|---|---|
| next_open -> next_open | 89302 | 27.2% | -0.176 bps |
| next_open entry -> same-bar close | 81435 | 30.67% | -0.504 bps |
| same-bar open -> same-bar close | 81420 | 63.22% | 0.0 bps |

The residual below the close is **the open of the same stamped bar, not the next bar**. Leg-level evidence,
per decisive cell with >=400 legs (`leg_level_evidence` in the reconcile JSON): the entry leg reproduces the same
bar's open at exactly 1.0000 in **76 of 78** cells (within 1e-3 in 77), while the exit leg reproduces that
bar's open or close depending on the engine; a next-bar price never fits. Illustrative cells:

| cell | basis | entry/same-bar open | entry/same-bar close | exit/same-bar open | exit/same-bar close |
|---|---|---|---|---|---|
| CH-A1 / SPY | adj | 1.0 | 0.999398 | 1.001376 | 1.0 |
| CH-B1 / QQQ | adj | 1.0 | 0.999406 | 1.0 | 0.999344 |
| CH-B1 / IWM | adj | 1.0 | 0.998346 | 1.0 | 0.998324 |
| CH-B2 / LQD | adj | 1.0 | 1.000087 | 1.0 | 1.000087 |
| BD-03 / HYG | raw | 1.0 | 1.000459 | 1.0 | 1.000348 |
| BD-01 / TLT | raw | 1.0 | 0.999916 | 1.0 | 0.999347 |

(The test cannot separate open from close on low-volatility symbols, where a day's range is a few bps - that is
why the discriminating test is the 16-candidate per-engine sweep below, with a holdout, not a single ratio.)

The convention is also not uniform across engines, so it cannot be declared globally at all. It is measured per engine from 16 (entry, exit)
candidates, chosen on the even-index half of that engine's rows and written into every row it owns; the
odd-index half is held out:

| measured convention | engines |
|---|---|
| `same_open->same_close` | 75 |
| `same_open->same_open` | 60 |
| `same_close->same_close` | 38 |
| `next_open->next_open` | 2 |
| `same_close->next_open` | 2 |
| `same_close->same_open` | 2 |
| `next_close->next_open` | 1 |

Engines identified: **128 / 182**,
covering 72850 of 81416 measurable rows. Largest:

| engine | n | recorded convention | within 25 bps | holdout | median signed gap |
|---|---|---|---|---|---|
| FU-01 | 11081 | `same_open->same_close` | 99.98 | 99.98 | 0.0 |
| FU-05 | 5234 | `same_open->same_close` | 97.88 | 98.05 | 0.0 |
| HERMES-CRYPTO-VOLTREND20 | 4390 | `same_close->same_close` | 99.98 | 99.95 | 0.0 |
| HERMES-FX-RSI2 | 3937 | `same_close->same_close` | 100.0 | 100.0 | -0.0 |
| HEN-TAC-EQ-RSI2 | 2026 | `same_open->same_open` | 82.87 | 82.03 | 0.0 |
| HEN-TAC-ETF-RSI2 | 2005 | `same_open->same_open` | 81.5 | 81.04 | 0.0 |
| CH-A3 | 1861 | `same_open->same_close` | 100.0 | 100.0 | -0.0 |
| HERMES-CRYPTO-MTF20-50 | 1859 | `same_close->same_close` | 100.0 | 100.0 | 0.0 |
| CH-B3 | 1812 | `same_open->same_open` | 100.0 | 100.0 | 0.0 |
| HERMES-CRYPTO-MTF20-100 | 1697 | `same_close->same_close` | 100.0 | 100.0 | 0.0 |

The 54 unresolved engines (8566 rows) are published, not hidden. They come in two
shapes - mostly-exact with a far-off minority (HEN-TAC-*: 68-72% of rows within 1 bp, p90 +127 to +180 bps) and
diffuse (CR-10: 1.9% within 1 bp, p10/p90 -73/+68). Neither shape is a basis defect: the basis test for those
cells passed at the price level. It is a per-row data-vintage or timestamp problem that needs its own card.

| engine | n | best convention | within 25 bps | within 1 bp | p10 signed | p90 signed |
|---|---|---|---|---|---|---|
| CR-10 | 1450 | `next_open->next_open` | 41.45 | 1.93 | -72.676 | 68.341 |
| HEN-TAC-ETF-MOM12 | 837 | `same_open->same_open` | 71.92 | 68.22 | -0.0 | 127.054 |
| HEN-TAC-EQ-MOM12 | 807 | `same_open->same_open` | 74.35 | 72.0 | -0.001 | 180.049 |
| HERMES-N03 | 543 | `same_open->same_close` | 63.54 | 48.43 | -72.144 | 70.315 |
| HERMES-N04 | 511 | `same_open->same_close` | 56.56 | 42.86 | -108.374 | 71.595 |
| HERMES-CRYPTO-FUNDING-CARRY | 429 | `next_open->next_open` | 68.76 | 2.56 | -39.31 | 34.775 |
| HERMES-06 | 394 | `same_open->next_open` | 12.94 | 1.02 | -194.308 | 357.094 |
| HERMES-N02 | 386 | `same_open->same_close` | 61.66 | 56.74 | -213.599 | 141.035 |

## 4. Reconciliation against the recorded convention

Tolerance, stated explicitly: |panel-implied return under the trade's own recorded `fill_convention` - the
converted ledger's restated return| <= 25 bps. Cohorts are reported separately because the adjusted panel's
vintage starts 2005-01-03 for the equity/ETF complex; rows stamped before that cannot be placed on the declared
basis and are reconciled as their own labelled raw-panel cohort.

| cohort | matched n | within 5 bps | within 25 bps | within 50 bps | median signed gap | median abs gap | p90 abs gap |
|---|---|---|---|---|---|---|---|
| raw_vintage_pre2005_unconvertible | 1145 | 88.65 | 89.43 | 90.83 | 0.000 | 0.003 | 32.434 |
| all_cohorts | 81416 | 91.84 | 93.58 | 94.95 | 0.000 | 0.000 | 0.009 |
| adjusted_declared_basis | 80271 | 91.88 | 93.64 | 95.01 | 0.000 | 0.000 | 0.009 |
| identified_engine_conventions_only | 72850 | 97.18 | 97.67 | 98.02 | 0.000 | 0.000 | 0.004 |

Row accounting (identity holds):
**105026 rows = 81416 matched +
23610 excluded**; excluded by cause: {'no_bar_for_recorded_convention': 7971, 'no_factor_for_stamp_date': 12, 'no_panel_series': 10778, 'no_stamped_net_pct': 3306, 'engine_not_measured': 1533, 'basis_unresolved': 10}.

Headline - every measurable row, no sampling:
**within 25 bps = 93.58%, matched n = 81416,
median signed gap = 0.0 bps**
(identified-engine rows only: 97.67% on
n = 72850).
The earlier artifact's 17.6% is a 600-row sample under one wrong convention across all symbols; it is quoted for
scale only, not compared row-for-row.

## 5. Attribution: which fix actually moves the number

Same rows, same 25 bps tolerance, one change at a time, on the ledger's own stamped returns:

| configuration | n | within 25 bps | median signed gap |
|---|---|---|---|
| 1 one panel for all(adj) + next open both legs | 90997 | 26.41 | 0.000 |
| 2 symbol level basis      + next open both legs | 91016 | 26.54 | -0.171 |
| 3 cell level basis        + next open both legs | 91006 | 26.73 | -0.255 |
| 4 cell level basis        + same open->same close | 81336 | 61.68 | 0.000 |
| 5 cell level basis        + per engine recorded convention | 81334 | 90.31 | 0.000 |

Two conclusions, and they contradict the premise this card was written on:

1. **A correct basis barely moves the return reconciliation** -
   26.41% (one panel for all) to
   26.73% (correct cell basis), both under next-open. A basis
   mismatch is a *level* error of 16-32%; across a hold it shifts the return only by the dividends accrued, tens
   of bps. That is exactly why the earlier sweep went 17.6 -> 17.5 and why its root_cause, which claimed the
   basis gap had closed, was wrong twice over.
2. **The fill convention is what moves the number**: one convention for everyone gives
   61.68%, the recorded per-engine conventions give
   90.31%. The ledger was never unreconcilable; it was
   being compared against the wrong bar.

## 6. Limitations, stated rather than smoothed

* **Adjusted panel vintage** - adjusted bars start 2005-01-03 for the equity/ETF complex.
  5870 rows stamped before that on raw-priced symbols have no adjustment
  information at all: they are labelled `ADJUSTED_UNAVAILABLE` and reconciled separately on the raw panel, not
  pretended onto the declared basis.
* **No panel series** - 10778 rows trade symbols with no panel file (penny/microcap
  tickers, `n/a`, pair and multi-leg spellings such as `SPY+QQQ`, `GLD/SLV`). Counted, never converted.
* **Rows a reconciliation cannot use** - 1533 belong to engines with no
  bar at any of their stamps; 3306 (buy-and-hold style) carry fill prices
  but no stamped `net_pct` to reproduce; 7971 fall on a date
  with no bar under their engine's recorded convention (concentrated in engines stamped 1981-2004, before both
  panels). Each is in `ledger_basis_converted_reconcile_trades.csv` with its reason.
* **Panel disagreement at a date** - 61551 rows sit in cells whose two panels agree at
  the cell's trade dates, so no conversion applies; 234 of them land on a specific date where the panels
  disagree by more than 2% and the price-level test is a coin flip. They keep factor 1.0, are flagged
  `panel_disagrees_at_date`, and stay in the denominator.
* **Restatement is not publication** - `net_pct` in the converted CSV is the declared-basis (total-return) value,
  which differs from the published price-return figure for raw-priced engines. Both are carried; no published
  artifact is modified by this run.

## 7. Reproduce

```
python tools/ledger_basis_convert.py
```

Input and output sha256s are recorded in `ledger_basis_converted_reconcile.json`.
