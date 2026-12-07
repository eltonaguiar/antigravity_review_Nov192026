# Live picks — authoritative schema and reconciliation (`live-picks-effective/v2`)

Status: **locked** · Owner of this spec: the audit seat · Written 2026-12-07 ·
Supersedes: the ad-hoc field set in `docs/data/live_picks_effective.json` (`live-picks-effective/v1`)
and the `summary` block in `docs/data/live_picks_tracker.json`.

This is the document the three implementation tracks code against. It defines the vocabulary,
the canonical field set, the derivation formulas, the invariants, and the reconciliation evidence
for every number the correction claims. Someone who has never seen the spreadsheet can implement
from this file alone: read §1–§4 for the contract, §5 for the proof that the contract is the
right one.

**Nothing here authorises a change to either data file.** `docs/data/live_picks_tracker.json`
is written by another seat; `docs/data/live_picks_effective.json` is a derived, non-mutating
view. This task only writes the spec (§8 says which of the two the page should read).

---

## 0. Pinned snapshot — every number in this spec is reproducible

A live book with live marks cannot be audited against a moving file: `docs/data/live_picks_tracker.json`
was rewritten twice during this audit alone (19:17Z by `tools/check_picks.py`, 19:28Z by the mark
refresher — see §6). So the snapshot the correction was computed from is pinned by git object, not
by wall clock:

| item | value |
|---|---|
| source file | `docs/data/live_picks_tracker.json` |
| pinned ref | commit `a892cac` (`picks: mark every active pick against live closes …`) |
| source `as_of_utc` | `2026-12-07T18:56:34+00:00` |
| source schema | `live-picks-tracker/v2` |
| rows in `picks[]` | 12 |
| derived artifact built from it | `docs/data/live_picks_effective.json` (`generated` 2026-12-07T19:16:49Z) |

Reproduce the source at any time with
`git show a892cac:docs/data/live_picks_tracker.json`. The artifact is a **field-for-field
transform** of that object: its `positions[]` array equals the 11 priced rows of `a892cac` in file
order on `symbol, side, entry_px, mark_px, stop, target, pnl_pct, strategy, source` — verified, no
exceptions (§5.7). That equality is the foundation of the whole reconciliation: the artifact adds
no data, it only re-shapes and re-aggregates.

---

## 1. Vocabulary — what counts as what

The defect being fixed is a category error, so the words are defined before the fields.

- **row** — one element of `live_picks_tracker.json` → `picks[]`. There are 12. A row is *not*
  a position.
- **non-position row** — a row with no `entry_px` (currently exactly one: the FOREX-F3
  `USD basket (EUR GBP AUD NZD JPY CHF CAD SEK NOK)` row). It describes a currency basket
  basis, has no entry price, therefore no P&L, no stop, and cannot be exited. It is **never**
  counted as a position, **never** included in a mean, and **never** given an action.
- **leg** — a row with a numeric `entry_px`. A leg is one risk unit: one entry, one mark, one
  stop, one action, one P&L. There are **11** legs at the pinned snapshot.
- **instrument** — the tradable symbol a leg is in (`SPY`, `QQQ`, …). Several legs can be the
  same instrument. There are **9** distinct instruments across the 11 legs, because SPY carries
  3 legs from 3 different strategies at 3 different entries.
- **the book** — the set of legs. Headline statistics (mean P&L, cash-hurdle excess, action
  counts) are computed over **legs**, never over rows. Exposure statistics (concentration,
  per-instrument P&L) are computed over **instruments**.
- **weight** — share of the book's notional. The source carries **no position size field**, so
  the schema defines weight as leg-count share under an explicit **equal-notional assumption**:
  `weight_pct = 100 × legs / n_legs`. One leg = 9.09%, three legs = 27.27%. If a `notional`
  field ever appears, weight becomes notional-based and §3.5 takes over; until then the
  assumption is stated on the face of the view, not buried.
- **cash hurdle** — the return available for doing nothing, 4.235% (13-week T-bill, 2026-12-07).
  Every book return is quoted as an excess against it, never against zero.

---

## 2. Canonical schema v2

Top-level object. Field names marked *(v1 alias)* exist in the shipped v1 artifact and must be
accepted on read for one release; a v2 writer emits only the canonical names.

```jsonc
{
  "schema": "live-picks-effective/v2",
  "generated": "2026-12-07T19:16:49Z",            // when the view was built (clock)
  "source": "docs/data/live_picks_tracker.json",  // path the view was derived from
  "source_as_of": "2026-12-07T18:56:34+00:00",    // REQUIRED: the marks timestamp, not the build clock
  "source_schema": "live-picks-tracker/v2",
  "source_ref": "a892cac",                        // git object the snapshot came from (provenance)
  "why_derived": "…",                             // one line: why this is a view, not a mutation

  "cash_hurdle": {                                // object, not a bare number (see §7 D-c)
    "pct": 4.235,
    "instrument": "13-week T-bill",
    "as_of": "2026-12-07",
    "source": "docs/live_picks_audit_parent.json"
  },

  "book": {                                       // the denominator contract, all at source_as_of
    "n_rows": 12,
    "n_excluded_rows": 1,
    "n_legs": 11,
    "n_instruments": 9,
    "mean_pnl_pct": -2.972,                       // unweighted mean over legs
    "weighted_mean_pnl_pct": -2.972,              // sum(w_i x pnl_i)/100; equal-notional => same
    "excess_vs_cash_pp": -7.207,                  // mean_pnl_pct - cash_hurdle.pct
    "n_exit": 6,
    "n_hold": 5,
    "concentration": { "symbol": "SPY", "legs": 3, "weight_pct": 27.273 }
  },

  "post_exit": {                                  // the book AFTER the rule is obeyed
    "n_survivors": 5,                             // == n_hold, asserted
    "mean_pnl_pct": -0.913,
    "excess_vs_cash_pp": -5.148,
    "realised_on_exits_mean_pct": -4.689,
    "blended_headline_allowed": false             // see §3.7
  },

  "positions": [ /* leg[], length == book.n_legs, file order preserved */ ],
  "by_instrument": [ /* instrument[], length == book.n_instruments, sorted by weight desc */ ],
  "excluded": [ /* non-position rows, with the reason they were excluded */ ],
  "fixed_by": ["…"],
  "next_action_for_owner": "…"
}
```

### 2.1 `positions[]` — one object per leg

| field | type | unit | required | definition |
|---|---|---|---|---|
| `leg_id` | string | — | **yes** | Stable identity: `sha1(symbol + "|" + strategy + "|" + entry_px)[:8]`. Required because `symbol` alone is ambiguous — three legs are `SPY`. Any consumer that counts or de-duplicates by `symbol` is wrong by construction. |
| `symbol` | string | — | yes | Tradable ticker: `SPY`, `QQQ`, `DIA`, `IWM`, `EFA`, `EEM`, `XLE`, `XLV`, `COST`. |
| `side` | enum | — | yes | `LONG`. All 11 legs are long at the snapshot; the field exists so the sign of `pnl_pct` is defined by the row, not assumed. |
| `strategy` | string | — | yes | Producing strategy id, e.g. `R2_best_six_months`. Two legs of the same `symbol` are distinguished by this plus `entry_px`. |
| `source` | string | — | yes | Origin book: `forward_book`, `hub_open_picks`, `fresh_scan_2026-12-07`. |
| `entry_px` | number | price | **yes** | Entry price. A leg without it is not a leg (§1). |
| `mark_px` | number | price | yes | Latest **daily close** (not intraday). |
| `mark_date` | date | — | yes | Session date of `mark_px`. The action is only valid for this close. |
| `stop_px` *(v1: `stop`)* | number | price | **yes** | Canonical stop = `entry_px - 2 x atr14` (§3.1). Present on all 11 legs. |
| `target_px` *(v1: `target`)* | number | price | yes | `entry_px + 3 x atr14` (§3.1). |
| `atr14` | number | price | yes | 14-session ATR at entry — the number the bracket is derived from, kept so the bracket is auditable rather than asserted. |
| `pnl_pct` | number | percent | yes | `(mark_px - entry_px) / entry_px x 100`, 3 dp. Mark-to-market, unrealised. |
| `margin_to_stop_px` *(v1: `margin_to_stop`)* | number | price | yes | `mark_px - stop_px`. Negative => through the stop. **Price units, not percent** — the v1 name was ambiguous. |
| `breach_kind` | enum or null | — | yes | `null` when holding; `"close below stop"` when `mark_px <= stop_px` on the daily close. |
| `action` | enum | — | **yes** | `EXIT` or `HOLD`. `EXIT` iff `mark_px <= stop_px` **on the daily close**. No other input. §3.2. |
| `action_basis` | string | — | yes | The close the action was decided on, e.g. `"close 2026-12-07"`. Prevents an action being read as an intraday judgement. |
| `source_bracket_px` | number or null | price | no | The **row's own** registered bracket (`sl_px` / `stop_px` in the live file), retained for audit only. **Never** used to compute `action` while `stop_px` exists. See §7 D-b: on `SPY / T-CONTROL-SPY` this field is `734.94` while `stop_px` is `714.52`. |
| `status` | string | — | no | Passthrough of the source row's status (`OPEN`, `CLOSE_SUGGESTED`, `STOP_BREACHED`). Informational; it does not override `action`. |

### 2.2 `by_instrument[]` — one object per instrument

| field | type | unit | definition |
|---|---|---|---|
| `symbol` | string | — | The instrument. Exactly one row per distinct `symbol` across `positions[]`. |
| `legs` | integer | count | Number of legs aggregated into this row. |
| `leg_ids` | string[] | — | The `leg_id`s, in file order. Makes the collapse auditable: you can always get back to the legs. |
| `weight_pct` | number | percent | `100 x legs / book.n_legs` (equal-notional), 3 dp. See §3.5. Display may round to 1 dp (27.3); comparisons must allow ±0.05. |
| `mean_entry` | number | price | Unweighted mean of the legs' `entry_px` (equal-notional => the book's effective entry). |
| `mark_px` | number | price | The instrument's close. **All legs of one instrument share one mark** — assert it; if two legs of one symbol carry different marks the marks are stale and the row is invalid. |
| `mean_pnl_pct` | number | percent | Unweighted mean of the legs' `pnl_pct`. Not `(mark - mean_entry)/mean_entry`, which would weight by entry price. |
| `exits` | integer | count | Legs with `action == "EXIT"`. |
| `holds` | integer | count | Legs with `action == "HOLD"`. |
| `action` | enum | — | Instrument rollup: `EXIT` if `exits == legs`; `HOLD` if `exits == 0`; **`PARTIAL_EXIT`** otherwise (§3.3). |

### 2.3 `excluded[]` — the non-position rows

| field | type | definition |
|---|---|---|
| `symbol` | string | Full row label (the basket name, not a ticker). |
| `reason` | string | Why it is not a position, e.g. `entry_px is null - a currency-base row, not an instrument position`. |
| `mark_px` | number | The row's own value, retained so nothing is silently deleted. |
| `pnl_field` | number or null | The row's `pnl_pct` **as-is, for the record only**. It must never enter a mean. |

---

## 3. Derivations — the formulas, exactly

Percentages are 3 dp, half-up on the absolute value. Comparison tolerance for assertions ±0.001.
Prices 2 dp, tolerance ±0.01 (one cent), which is what the source's own rounding produces.

**3.1 Bracket.** For every leg: `stop_px = entry_px - 2 x atr14` and `target_px = entry_px + 3 x atr14`.
Verified on all 11 legs to within one cent (§5.6). This is the book's declared risk rule and it is
the reason there is exactly one stop per leg: the live file also carries `sl_px` / `stop_px` on some
rows from the originating systems, and those are retained as `source_bracket_px`, not as the stop.

**3.2 Action.** `action = "EXIT"` iff `mark_px <= stop_px` where `mark_px` is the **daily close** on
`mark_date`; otherwise `"HOLD"`. Equality counts as through the stop (a close *at* the stop is not
a hold). The comparison is close-based, not intraday: an intraday touch, a wick, or a print a cent
through the level does not liquidate. The morning audit read intraday prices and missed IWM; the
18:56Z close put IWM 0.25 below its stop (§5.5). Conversely the 19:28Z re-mark put IWM back 0.17
above it (§6) — a $0.42 move flips the leg, which is exactly why the rule must name the close it
was evaluated on and not merely say "breached". `action_basis` carries that close.

**3.3 Instrument action.** `EXIT` if every leg exits, `HOLD` if none does, `PARTIAL_EXIT` if some do.
`SPY` at the snapshot is `PARTIAL_EXIT`: 1 of its 3 legs (R2, entry 759.45) is through the stop,
the other 2 (BOND-B1c 728.08, T-CONTROL-SPY 739.63) are not. The rollup is deliberately three-valued:
a two-valued rollup would have to either hide the exited leg or liquidate two healthy ones.

**3.4 Book mean.** `book.mean_pnl_pct = mean(pnl_pct for leg in positions)`, unweighted over legs.
This is the only legitimate headline. The row-based mean (over all 12 `picks[]` rows) is a
different statistic on a different denominator and must not be labelled "the book".

**3.5 Weight.** `weight_pct = 100 x legs / n_legs` per instrument, equal-notional.
`weighted_mean_pnl_pct = sum(weight_pct_i x mean_pnl_pct_i)/100` and must equal `mean_pnl_pct` to
±0.001 while the assumption holds (it is emitted so the day a `notional` field exists the switch is
one formula, not a rewrite).

**3.6 Cash hurdle.** `excess_vs_cash_pp = mean_pnl_pct - cash_hurdle.pct`. **Sign convention:
negative means behind cash.** The UI must render the word (`behind` / `ahead`), because a bare
`-7.21` reads as a loss of 7.21% to most viewers when it is an opportunity cost of 7.21 pp. The
hurdle is read from exactly one place — the `cash_hurdle` object — never inlined in a template.

**3.7 Post-exit split.** With the rule obeyed the book splits:
`post_exit.mean_pnl_pct = mean(pnl_pct for leg where action == "HOLD")` and
`post_exit.realised_on_exits_mean_pct = mean(pnl_pct for leg where action == "EXIT")`, i.e. the exit
legs' marks become their realised fills. `n_survivors == n_hold` is an invariant. A single blended
number over all legs is **not** a headline: it averages realised losses with carried paper losses and
reads better than either population. `blended_headline_allowed: false` exists so a UI cannot do it
by accident; if a blended figure appears at all it must be labelled "flattered by carried losers".

---

## 4. Invariants — what a guard should assert

Two classes. Confusing them is how a guard breaks: **mark-dependent** values are true only of the
pinned snapshot and will drift on the next close.

**4.1 Structural (true for any refresh — assert against the live file every run):**

| # | assertion |
|---|---|
| S1 | `n_legs == len([r for r in picks if isinstance(r.entry_px, (int, float))])` |
| S2 | every non-position row appears in `excluded[]` and no `excluded[].pnl_field` enters any mean |
| S3 | `n_instruments == len({leg.symbol})` and `sum(instrument.legs) == n_legs` |
| S4 | SPY `legs == 3` and SPY `weight_pct == 100 x 3 / n_legs` (27.3 at the snapshot) |
| S5 | `sum(instrument.weight_pct) == 100` within ±0.5 (rounded weights sum to 100.1 — assert on unrounded) |
| S6 | every leg: `abs(stop_px - (entry_px - 2*atr14)) <= 0.01` |
| S7 | every leg: `abs(target_px - (entry_px + 3*atr14)) <= 0.01` |
| S8 | `post_exit.n_survivors == book.n_hold` and `book.n_exit + book.n_hold == book.n_legs` |
| S9 | all legs of one instrument share one `mark_px` |
| S10 | every leg has a unique `leg_id`; no two legs share `(symbol, strategy, entry_px)` |

**4.2 Mark-dependent (true only of `a892cac` / `as_of` 2026-12-07T18:56:34Z):**

| # | assertion | value |
|---|---|---|
| M1 | `book.n_legs` / `book.n_instruments` | 11 / 9 |
| M2 | `book.mean_pnl_pct` | -2.972 |
| M3 | `book.n_exit` / `book.n_hold` | 6 / 5 |
| M4 | `book.excess_vs_cash_pp` | -7.207 |
| M5 | SPY `weight_pct` | 27.273 (27.3 at 1 dp) |
| M6 | `post_exit.mean_pnl_pct` / `realised_on_exits_mean_pct` | -0.913 / -4.689 |
| M7 | `post_exit.excess_vs_cash_pp` | -5.148 |

Assert 4.1 against the live file; assert 4.2 against the pinned ref. `tools/verify_live_picks_effective.py`
implements exactly this split (§9).

---

## 5. Reconciliation evidence

Snapshot `a892cac`, 12 rows, 11 legs. Row numbers are **1-based positions in `picks[]`**.

| row | symbol | strategy | entry | mark (close) | stop | pnl % | action | evidence |
|---|---|---|---|---|---|---|---|---|
| 1 | SPY | R2_best_six_months | 759.45 | 720.02 | 734.34 | -5.192 | **EXIT** | mark < stop by 14.32 |
| 2 | QQQ | R2_best_six_months | 695.32 | 642.95 | 662.66 | -7.532 | **EXIT** | mark < stop by 19.71 |
| 3 | DIA | R2_best_six_months | 520.89 | 503.99 | 505.52 | -3.244 | **EXIT** | mark < stop by 1.53 |
| 4 | IWM | R2_best_six_months | 281.64 | 271.70 | 271.95 | -3.529 | **EXIT** | mark < stop by 0.25 — crossed after the morning audit |
| 5 | EFA | R2_best_six_months | 103.69 | 101.52 | 101.60 | -2.093 | **EXIT** | mark < stop by 0.08 |
| 6 | EEM | R2_best_six_months | 62.07 | 58.01 | 59.93 | -6.541 | **EXIT** | mark < stop by 1.92 |
| 7 | SPY | BOND-B1c | 728.08 | 720.02 | 702.97 | -1.107 | HOLD | mark > stop by 17.05 |
| 8 | *USD basket (9 ccy)* | FOREX-F3 | **null** | 0.628137 | — | +0.004 | **EXCLUDED** | no entry price => not a position |
| 9 | SPY | T-CONTROL-SPY | 739.63 | 720.02 | 714.52 | -2.651 | HOLD | mark > stop by 5.50 — but see §7 D-b |
| 10 | XLE | momentum_trend_v1 | 62.90 | 62.85 | 60.74 | -0.079 | HOLD | mark > stop by 2.11 |
| 11 | XLV | momentum_trend_v1 | 185.34 | 184.76 | 178.84 | -0.313 | HOLD | mark > stop by 5.92 |
| 12 | COST | momentum_trend_v1 | 1104.67 | 1100.07 | 1070.90 | -0.416 | HOLD | mark > stop by 29.17 |

### 5.1 "12 reported positions vs 11 real"

- `docs/data/live_picks_tracker.json` → `summary.positions` = **12**, and the page prints it as
  `d.picks.length + ' open positions'` (`docs/live_picks_tracker.html`, the `#info` block), so the
  UI states "12 open positions".
- `picks[]` has 12 elements, of which row 8 has `entry_px: null`. Legs = 12 - 1 = **11**.
- The artifact's `corrected.real_positions` = 11 and its `excluded` array holds exactly that one row.

### 5.2 "mean -2.82% reported vs -2.97% real"

Both numbers exist in the file and **neither is the 12-row mean of its own rows** — there are three
distinct figures and the audit must not conflate them:

| figure | value | where it comes from |
|---|---|---|
| reported headline | **-2.824** | `summary.mean_pnl_pct` in the live file (copied into the artifact as `as_reported.mean_pnl_pct`) |
| 11-leg mean on the snapshot's marks | **-2.972** | `mean(pnl_pct for rows 1-7, 9-12)` = -32.697 / 11 |
| 12-row mean on the snapshot's marks | **-2.724** | `(sum(pnl_pct) + 0.004) / 12` = -32.693 / 12 |

Why -2.824 is stale, precisely: it was correct when written. At commit `4e0f59d` (18:23Z) the
11-leg mean *was* -2.824 and XLE was +0.04. The 18:56Z re-mark (`a892cac`) moved SPY 720.85 -> 720.02
and XLE +0.04 -> -0.079 and recomputed every row's `pnl_pct`, but **the `summary` block was never
recomputed**: it still says `mean_pnl_pct: -2.824`, `winners: 1`, `losers: 9`, `best: XLE +0.04`,
`worst: QQQ -7.443`. On the file's own rows the true counts are 0 winners and 11 losers and the
worst leg is QQQ at -7.532. So the reported headline is stale by construction **and** sits on a
12-row denominator: add the USD basket row and the mean moves from -2.972 to -2.724, i.e. **+0.248 pp
toward zero**. Excluding it makes the loss worse — the extra row was diluting the mean, not
describing the book.

### 5.3 "the USD basket row is not a position"

Row 8: `entry_px: null`, `mark_px: 0.628137`, `pnl_pct: +0.004`, `status: SCHEMA_VIOLATION`,
`action_note: "entry_px missing: the pick cannot be marked or stopped"`. The file already flags it;
the summary and the page still count it. With no entry there is no P&L to compute, no stop to test,
and no exit to take — its `+0.004` is a number about a currency index, not about a position.

### 5.4 "SPY is 3 legs = 27.3% of the book; 9 instruments, not 12 positions"

Rows 1 (759.45), 7 (728.08) and 9 (739.63) are all SPY from three strategies
(`R2_best_six_months`, `BOND-B1c`, `T-CONTROL-SPY`). Under equal-notional weight, 3 legs / 11 legs =
**27.27%**, rounded 27.3%, in a single instrument. Distinct instruments across the 11 legs =
{SPY, QQQ, DIA, IWM, EFA, EEM, XLE, XLV, COST} = **9**. But the three SPY legs are *not* one
position: different entries, different stops, different actions (row 1 EXIT; rows 7 and 9 HOLD),
so they collapse at the instrument level only — `SPY` = `PARTIAL_EXIT`, 1 exit + 2 holds. That is
why `leg_id` exists (§2.1) and why the instrument rollup is three-valued (§3.3).

### 5.5 "6 of 11 legs are through their stop on a daily close; IWM crossed since the morning audit"

Rows 1-6 all have `mark_px <= stop_px` on the **2026-12-07 close**, so **6 EXIT / 5 HOLD** over 11
legs. The morning audit (`docs/live_picks_audit_parent.json`, 18:23Z) listed 5 breaches and put IWM
0.39 *above* its stop; the 18:56Z close put IWM at 271.70 against a 271.95 stop — through by
**0.25**, i.e. 0.09%. That single leg is the difference between the two audits, and it sits inside a
normal day's noise, which is precisely why §3.2 is close-based and records `action_basis`. (It then
flipped back on the 19:28Z re-mark — §6 — so the rule, not the leg, is what has to be stable.)

### 5.6 The stop rule is uniform — proof that `stop_px` is the right canonical field

`stop_px = entry - 2*atr14` and `target_px = entry + 3*atr14` reproduce the file's `stop` / `target`
on **all 11 legs within one cent**:

| leg | entry | atr14 | entry - 2*atr14 | file `stop` | entry + 3*atr14 | file `target` |
|---|---|---|---|---|---|---|
| SPY R2 | 759.45 | 12.56 | 734.33 | 734.34 | 797.13 | 797.12 |
| QQQ | 695.32 | 16.33 | 662.66 | 662.66 | 744.31 | 744.32 |
| DIA | 520.89 | 7.69 | 505.51 | 505.52 | 543.96 | 543.95 |
| IWM | 281.64 | 4.84 | 271.96 | 271.95 | 296.16 | 296.17 |
| EFA | 103.69 | 1.04 | 101.61 | 101.60 | 106.81 | 106.82 |
| EEM | 62.07 | 1.07 | 59.93 | 59.93 | 65.28 | 65.28 |
| SPY B1c | 728.08 | 12.56 | 702.96 | 702.97 | 765.76 | 765.75 |
| SPY T-C | 739.63 | 12.56 | 714.51 | 714.52 | 777.31 | 777.30 |
| XLE | 62.90 | 1.08 | 60.74 | 60.74 | 66.14 | 66.15 |
| XLV | 185.34 | 3.25 | 178.84 | 178.84 | 195.09 | 195.09 |
| COST | 1104.67 | 16.89 | 1070.89 | 1070.90 | 1155.34 | 1155.33 |

No leg violates it. That is why one field can govern the action: the rule is not an opinion about
which bracket is better, it is the only bracket every leg actually has.

### 5.7 "every number is traceable"

The artifact's 11 `positions[]` objects equal the 11 priced rows of `a892cac` on
`symbol, side, entry, mark, stop, target, pnl_pct, strategy, source` — compared field by field in
file order, zero differences. Every figure in §5 can be recomputed straight off the pinned ref;
`tools/verify_live_picks_effective.py` does exactly that and fails if the equality breaks.

### 5.8 Cash hurdle: -7.21 pp

`-2.972 - 4.235 = -7.207`, so the book is **7.21 pp behind** a 13-week T-bill on the 11-leg
denominator. On the 12-row view it would read -6.959, i.e. **0.25 pp less bad purely from the
denominator** — the same dilution as §5.2. The hurdle is stated as an object (§2) because the repo
already carries a *different* cash figure: `docs/benchmark_sanity.json` → `cash_hurdle_pct: 4.0`,
a strategy-screening default. Two numbers, both called "cash hurdle"; the picks view must cite the
dated T-bill rate (4.235) and never inherit the screening default silently.

### 5.9 Post-exit: 5 survivors -0.91% vs exits -4.69%

- Survivors (rows 7, 9, 10, 11, 12): -1.107, -2.651, -0.079, -0.313, -0.416 → mean **-0.913**.
- Exits (rows 1-6): -5.192, -7.532, -3.244, -3.529, -2.093, -6.541 → mean **-4.689**.
- Survivor excess vs cash: -0.913 - 4.235 = **-5.148**; exits: -4.689 - 4.235 = **-8.924**.

The blended -2.972 sits between the two populations and describes neither. It is also optimistic:
-4.689 is a *paper* loss still carried as open, so a reader who takes the blend as the book's result
is reading a number the exit rule says no longer exists. Report the two populations and the
realised/paper distinction; do not lead with the blend (§3.7).

---

## 6. Drift log — the source moved during this audit

Recorded because it is evidence, not noise: it shows the file has several writers and no owner of
derived fields.

| when (UTC) | ref / actor | rows | legs | mean | breaches | note |
|---|---|---|---|---|---|---|
| 18:23 | `live_picks_audit_parent.json` | 12 | 11 | -2.79 *(own re-pull)* | 5 | morning audit; IWM 0.39 above stop; superseded |
| **18:56** | **`a892cac` (pinned)** | **12** | **11** | **-2.972** | **6** | IWM crossed; the snapshot this spec is built on |
| 19:16 | `live_picks_effective.json` built | 12 | 11 | -2.972 | 6 | derived view, no mutation |
| 19:17 | `tools/check_picks.py` (`7734d83`) | 12 | 11 | -2.972 | 6 | closes `SPY / T-CONTROL-SPY` at `sl_px` 734.94 => 10 open legs; `summary` untouched |
| 19:28 | `070d84a` (mark refresher) | 12 | 11 | -2.904 | **5** | marks re-pulled; IWM 272.12 back above 271.95; `summary` recomputed, `real_positions: 11` added, `positions` still 12. The commit message independently states "11 real positions at mean -2.90% … 5 still below their 2xATR stop (SPY QQQ DIA EFA EEM) and IWM is back 0.17 above its stop" — which matches this spec's derivation exactly |

Consequences the implementation tracks must respect:
1. Never assert a mark-dependent number against the live file — it changed three times in an hour.
2. A refresh that only moves marks must not be able to change the *structure* (leg count, instrument
   count, exclusion set). If it can, the writer is not the owner.
3. `source_as_of` must travel with the artifact, and a stale `source_as_of` must be surfaced
   (`generated - source_as_of` is the staleness), never silently rendered as current.

---

## 7. Defect register

| id | severity | finding | status at `a892cac` | fixed by |
|---|---|---|---|---|
| PK-1 | high | the USD basket row counted as a position (12 vs 11) | present | §1, §2.3, S2 |
| PK-2 | high | SPY counted as 3 positions instead of 1 instrument with 3 legs (27.3%) | present | §2.2, S3/S4 |
| PK-3 | medium | stop breach recorded, no action follows from it | present | §3.2, `action` |
| PK-4 | medium | breach judged on intraday prints | present | §3.2 (close-based + `action_basis`) |
| PK-5 | medium | no cash-hurdle comparison (-7.21 pp invisible) | present | §3.6 |
| **D-a** | high | `summary` is hand-maintained and stale: -2.824 / 1 winner / 9 losers / best XLE +0.04 do not reconcile with the file's own rows (-2.972 / 0 winners / 11 losers / -0.079) | stale 18:56Z-19:29Z; recomputed at `070d84a` (mean -2.904, `real_positions: 11`) but `positions` still 12 | derive `summary` on write; never hand-enter it |
| **D-b** | **high** | one leg carries **two** stops: `SPY / T-CONTROL-SPY` has `stop` 714.52 (2*ATR14) and `sl_px` 734.94 (hub bracket) with mark 720.02 and `status: STOP_BREACHED`. The book rule (§3.2) says HOLD; the row's own registered bracket says EXIT; `check_picks.py` closed it at 734.94 at 19:17Z. Both readings are defensible, the schema cannot ship two | present | §2.1 `source_bracket_px` + the decision below |
| **D-c** | medium | two "cash hurdles" in one repo: 4.235 (T-bill, picks) vs 4.0 (`benchmark_sanity.json`, screening default) | present | §2 `cash_hurdle` object, single citation |
| **D-d** | **high** | `tools/check_picks.py::classify()` reads `stop_px or sl_px or sl` and **never** the `stop` field. Empirically all 6 R2 legs classify `OPEN` despite being through their stop, and only `T-CONTROL-SPY` closes (via `sl_px`). PK-3 was therefore not a policy gap but a field-name bug in the enforcement tool | present | §2.1 canonical `stop_px`; the enforcer must read it |
| D-e | medium | the page prints `d.picks.length` as "open positions" (12) and renders the null-entry row as a position | present | §8 |

### Decision on D-b (do not re-litigate this in the sibling tracks)

The book rule governs: **`action` is computed from `stop_px` (= entry - 2*ATR14)**, so
`SPY / T-CONTROL-SPY` is **HOLD** and the snapshot reads **6 EXIT / 5 HOLD, 11 legs, mean -2.972**.
Reasons: (i) it is the only bracket present on all 11 legs and it reproduces to one cent (§5.6);
(ii) `sl_px` exists on exactly one row and cannot define a book-wide rule; (iii) it keeps the
tracker's own declared rule ("stop = 2xATR14 from entry") true.

The alternative stays computable and visible because it is a sensitivity, not a rounding difference.
If the owner rules that the registered hub bracket governs, the numbers become:

| metric | book rule (§3.2) | hub-bracket rule |
|---|---|---|
| T-CONTROL-SPY | HOLD, unrealised -2.651% | closed at 734.94, realised **-0.634%** |
| open legs | 11 | **10** |
| mean P&L | **-2.972** | **-3.005** |
| excess vs cash | -7.207 | **-7.240** |
| EXIT / HOLD | 6 / 5 | 6 / 4 |
| survivors mean | -0.913 | **-0.479** |
| realised on exits | -4.689 | **-4.109** (7 exits) |

Both are computable from the same leg table, so switching is a one-line predicate change. The
implementation tracks ship the book rule; `source_bracket_px` carries 734.94 so the other reading
stays auditable.

---

## 8. Recommended path: **(b) point `live_picks_tracker.html` at the effective artifact**

Recommendation: **switch the page's data source to `docs/data/live_picks_effective.json` now**, and
treat adopting the fields into `live_picks_tracker.json` (option a) as the end state, reached only
once that file has a single generator.

Why (b) rather than (a), on the evidence:

1. **The live file has no single owner of derived fields.** Three writers touched it inside one hour
   (§6): the mark refresher, `tools/check_picks.py`, and the commit that layered the v2 schema on.
   Only the refresher recomputed the mean, and only as of 19:28Z; the `summary` had been stale for 33
   minutes before that (18:56Z re-mark -> 19:29Z recompute, D-a). A structural change made there is reverted by the next writer — that is
   not a risk, it is the file's observed behaviour.
2. **`check_picks.py` rewrites the whole file** (`json.dump(data, fh, indent=1)`) from its own
   `classify()`, which does not read the canonical stop (D-d). Any `action` field written into the
   tracker would be recomputed by a function that gets the stop wrong for 6 of 11 legs.
3. **The page already reads exactly one JSON** — `fetch('data/live_picks_tracker.json')` with a
   client-side render. Repointing it is a one-line URL change plus the render fields from §2, with
   zero write-side risk. That is the cheapest correct move available today.
4. **The artifact has one writer and a pinned provenance** (`source_as_of`, `source_ref`), so a stale
   view is detectable rather than silently current (§6.3).
5. **It is the non-mutating shape the repo already chose.** `why_derived` in the artifact records
   that the derived view exists so the owning seat's writer cannot clobber it. Option (a) reverses
   that decision without first removing the clobberer.

Ordered migration (each step is a separate, reviewable change):
1. Regenerate the artifact to `live-picks-effective/v2`: add `leg_id`, rename to `*_px` (§2.1), add
   `source_bracket_px`, `action_basis`, the `book` / `post_exit` blocks, the `cash_hurdle` object.
   `tools/verify_live_picks_effective.py` (§9) gates it.
   **Prerequisite (verified, do not skip):** the artifact is committed but **not yet published**.
   `https://eltonaguiar.github.io/antigravity_review_Nov192026/data/live_picks_effective.json`
   returns 404 because the Pages workflow never started for the commits that carry it
   (`f89eeee`: `pages.yml` hit `startup_failure` at 19:20; last successful deploy `17794d12`,
   which published the 18:56Z tracker). Pointing the page at a 404 would replace a stale table
   with an empty one — land a green Pages run first (`workflow_dispatch` is enabled as a fallback).
2. Point `live_picks_tracker.html` at `data/live_picks_effective.json`; render
   `n_legs` / `n_instruments` / mean / hurdle / action counts from the `book` block instead of
   `picks.length` (D-e). Keep the tracker JSON untouched.
3. Install the structural assertions (§4.1) in CI so any writer that changes structure fails the
   build — this is the guard that makes step 2 durable.
4. Only then consider (a): make the generator the **only** writer of `live_picks_tracker.json` and
   have it emit the effective view in the same run. At that point (a) and (b) carry the same data
   and the question disappears.

---

## 9. Verifying this spec

```
python tools/verify_live_picks_effective.py                    # artifact internal + pinned ref a892cac
python tools/verify_live_picks_effective.py --live             # also diff against the current live file
python tools/verify_live_picks_effective.py --live --strict    # mark drift becomes a failure
```

Exit 0 = every structural invariant holds and the artifact reproduces from the pinned ref.
Exit 1 = a mismatch, printed as `FAIL <assertion>: expected ... got ...` with the offending row.
The tool is read-only by construction: it opens files for reading and shells `git show`, and never
writes to either data file.

### 9.1 The non-clobber guard (wired into CI)

`tools/check_picks_guard.py` is the enforcement of §6.2 and §6.3, run by
`.github/workflows/picks-guard.yml` on every change to either data file or to the picks tooling:

```
python tools/check_picks_guard.py              # guard: live-file hash, regeneration, invariants, staleness
python tools/check_picks_guard.py --selftest   # negative controls (mutated scratch copies must fail)
python tools/build_live_picks_effective.py --source live   # refresh the view from current marks
```

It hashes `docs/data/live_picks_tracker.json` before and after the derivation pipeline and fails on
a single changed byte; requires the artifact to reproduce from its source with a `source_as_of` and
names a stale one (age + refresh command) instead of accepting it; compares the live file's
structural fingerprint with the pinned one so a marks-only writer cannot silently re-shape the book;
and asserts the §4.1 invariants plus the §4.2 pinned values. `--selftest` proves it fails on a
12-position live file, a 3-SPY-instrument live file, a hand-reverted artifact, a stale `as_of` and a
pipeline that appends one byte to the live file. Details and remediation: `docs/data/LIVE_PICKS_GUARD.md`.

---

## 10. Alias table for v1 readers

| v1 (shipped artifact) | v2 canonical | notes |
|---|---|---|
| `positions[].entry` | `entry_px` | |
| `positions[].mark` | `mark_px` | |
| `positions[].stop` | `stop_px` | the v1 value is already the 2*ATR14 rule |
| `positions[].target` | `target_px` | |
| `positions[].margin_to_stop` | `margin_to_stop_px` | price units |
| `corrected.*` | `book.*` | same fields, new container |
| `post_exit_book.*` | `post_exit.*` | |
| `cash_hurdle_pct` | `cash_hurdle.pct` | the object carries instrument / as_of / source |
| `as_reported.*` | *(removed)* | historical; the reconciliation lives in this file, not in the payload |
| `by_instrument[].mean_entry` / `mean_pnl_pct` / `exits` / `holds` / `action` | unchanged | already canonical |

---

## 11. Changelog

| date | change |
|---|---|
| 2026-12-07 | v2 locked: vocabulary, leg/instrument/book split, `leg_id`, `stop_px` as the single canonical stop, close-based `action` with `action_basis`, three-valued instrument rollup, `cash_hurdle` object, post-exit split, structural vs mark-dependent invariants, drift log, D-a..D-e, recommendation (b). |
