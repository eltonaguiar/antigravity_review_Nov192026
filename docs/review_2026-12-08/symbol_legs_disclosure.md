# Cycle 76 — a pair fill publishes both legs, not `n/a`

## Cycle 76 (2026-12-08 ~12:10-13:10 EST) — a pair fill now publishes BOTH legs instead of nothing

**Defect (published data).** 1,362 fills across 13 rows published no instrument at all after
cycle 75's `side` promotion. 835 of them name BOTH legs inside the very same trade dict:

| how the fill names its legs | fills | rows |
|---|---|---|
| `long` / `short` fields | 361 | HERMES-CRYPTO-ALT-CROSS-MOM |
| `position` label `long_tlt_short_tip` | 195 | BOND_TIPS_BREAKEVEN_MOMENTUM |
| `position` label `long_lqd_short_hyg` | 125 | BOND_AGGREGATE_CREDIT_MOMENTUM |
| `position` label `long_gld_short_uso` | 79 | COMMODITY_CROSS_SECTIONAL_MOMENTUM |
| `side` label `LONG_BTC_SHORT_ETH` | 75 | HERMES-CRYPTO-ETHBTC-RATIO-MR |

The hub published `symbol: n/a` on all 835, so no price test, no instrument join and no reader
could attribute them. The fte surface published a composite pseudo-symbol instead
(`ETH/BTC (pair LONG SHORT)`), which is a display label no join can use — so the two surfaces
disagreed about how a pair is even represented.

**Fix (additive, both surfaces).** A fill whose own record names two instruments keeps `symbol`
unset (a pair has no single instrument) and publishes `symbol_legs` = `LONG|SHORT` — two scalar
tokens, CSV-safe, ordered by SIDE rather than by however the author wrote the label — plus
`legs_source` (`long_short_fields` / `pair_label`) and `symbol_role: "pair"`.
* review `tools/symbol_attribution.py`: new `resolve_legs()` / `stamp_legs()`, applied to the hub
  (`docs/strategies_hub.json`, 835 fills), the flat export (`docs/all_trades.json`, 760 rows) and
  `docs/all_trades.csv` (two APPENDED columns, so positional consumers keep their offsets).
* fte `tools/strategy_hub.py`: the same rule in `promote_symbol_aliases()` / `_split_side_symbol()`
  and `ALL_TRADES_COLS` (appended `symbol_legs`, `legs_source`), so the next regen carries it.
* `--check` is now a gate: any fill that names both legs but publishes neither `symbol` nor
  `symbol_legs` fails with `CHECK FAIL ... run --apply`. It failed before the edit (835) and passes after.

**Verified.** The hub diff is exactly three appended keys on 835 fills — no row, no evidence block
and no top-level key changed (audited field-by-field vs HEAD: `{'symbol_legs': 835, 'legs_source': 835,
'symbol_role': 835}`, everything else identical). The export diff is the same three keys on 760 rows.
`flat_ledger_parity` 106,785/106,785 (0 net_pct / 0 symbol disagreements).
Gates: publish_gate PASSED; ledger integrity 0 CRITICAL; code links OK; js-lint PASSED;
render_status CLEAN; reconcile OK; gate_pbo_dsr 18/18 PASS; check_dsr_disclosure PASS (36 counts / 61 pages);
`measure_dsr_dispersion --check` OK (the tracked-ledger sha was refreshed, SD unchanged 0.17357989880435423).
Tests: review 18/18 `test_symbol_attribution.py` (6 new, each proven to FAIL on the previous code);
fte 12/12 `test_symbol_alias_promotion.py` (4 new, 2 proven to fail on the old module) + 4/4
`test_strategy_hub_all_trades.py` + 37/37 `test_hub_ledger_export.py`.

**Still unexplained (no instrument source in the record — an engine fix, not a resolver fix):**
527 fills over 8 rows: BOND_RATE_ANTICIPATION 156 (bare `side: LONG/SHORT`, no price columns),
COMMODITY_USO_RSI2_MR 254 (row name says USO; ledger carries `position: long/short` only, and its
prices reproduce the recorded return on just 46.5% of fills), BD-CREDIT-SPREAD-V2 72, VIX_MEAN_REVERSION_SPY 16,
FU_NQ_TREND 14, FU_ES_TREND 11, TREASURY_DURATION_MOMENTUM 2, COPPER_GOLD_RATIO_MR 2.
<uncertain> for the last six: the row NAME names an instrument, but no field in the ledger does, and
inference from a name is not evidence. 410 of these fills are bare direction labels; 478 carry no
instrument field at all.

## Surface map

| surface | before | after |
|---|---|---|
| `docs/strategies_hub.json` (hub of record) | 1,362 fills with no instrument | 835 carry `symbol_legs`, 527 unexplained |
| `docs/all_trades.json` (flat export) | 1,287 `n/a` | 760 carry `symbol_legs` |
| `docs/all_trades.csv` | 14 columns | 16 columns (`symbol_legs`, `legs_source` appended) |
| `docs/symbol_attribution.json` | `pair_hint_fills: 474` | `legs_disclosed: {pair_label: 474, long_short_fields: 361}`, `legs_undisclosed: 0` |

Run `python tools/symbol_attribution.py --check` — rc 0 only when no fill names both legs without
publishing them.
