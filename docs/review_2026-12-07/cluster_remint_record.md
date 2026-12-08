# Entry-date cluster remint on the review hub

Card: `t_8edd4313` (follow-up to `t_dd6473f4`, upstream PR
[#1572](https://github.com/eltonaguiar/findontorontoevents_antigravity.ca/pull/1572)).
Mint provenance: upstream `tools/strategy_hub.py` @ `c361a77f`.
Report of record: [`cluster_remint.json`](cluster_remint.json) · table: [`cluster_remint.md`](cluster_remint.md) · record: this file.

## The defect

`clustered_stats()` bucketed a ledger's trades on
`entry_ts`/`signal_ts`/`exit_ts`/`entry_utc`/`exit_utc`. A ledger stamped
`entry_date` matched none of them, so every trade fell into one empty-day bucket:
`n_clusters=1`, `t=None`, `t_source="undefined (single entry-date cluster)"`, no
rank possible. Upstream fixed the key family, added a per-row invariant and a
30-trade floor on `t_iid`; the review hub is a **manual** mirror of upstream's,
so none of that reached `docs/strategies_hub.json`.

Measured on the review hub before this change: **24** rows published
`n_clusters=1` over up to **361** distinct entry dates with `t=None`, and
**31** rows published a trade-level `t_iid` on a sample below 30 trades -
`T-ETF-01` published `t_iid = -17.89` on n=2, where the two
marks agree to four decimals and the ratio is arithmetic, not evidence.

## What moved (and what did not)

`docs/strategies_hub.json` - only `evidence.t`, `t_iid`, `t_iid_suppressed`,
`t_source`, `n_clusters`, `distinct_entry_dates`, `design_effect` (plus the
stale-overlap block when a ledger stops having that shape, and a
`falsifier_state_stale` note on 5 rows whose
published kill-switch text said the clustered t was untestable; that marker
also rides into the page's `data-detail` payload, because the render has no
visible slot for it and the page would otherwise publish "t clause NOT TESTABLE
(single entry-date cluster)" beside a real clustered t with no disclosure).
**Every other byte of every row is identical** - status, benchmarks, DSR, price coverage,
quarantine stamps, the review cost basis. `--apply` re-reads the written hub and
refuses if any of those moved.

237 rows carry a ledger; `distinct_entry_dates` is published on all of
them for the first time (the field never existed on this hub).

### Cluster repair (n_clusters and t move)

| id | n | distinct entry dates | n_clusters | t | t_source | status (unchanged) |
|---|---|---|---|---|---|---|
| `FX_CARRY_LONG_HIGH_YIELD` | 414 | 207 | 1 -> 207 | - -> -0.20 | entry-date clustered (entry_date) | ELIMINATED |
| `HERMES-CRYPTO-ALT-CROSS-MOM` | 361 | 361 | 1 -> 361 | - -> 1.53 | entry-date clustered (entry_date) | ELIMINATED |
| `HNB4-PENNY-DIPBUY` | 347 | 296 | 296 -> 296 | -1.08 -> -1.08 | entry-date clustered (entry_utc) | ELIMINATED |
| `CR_BTC_DOMINANCE_ROTATION` | 335 | 335 | 1 -> 335 | - -> 2.19 | entry-date clustered (entry_date) | OBSERVE |
| `BOND_CREDIT_MOMENTUM` | 254 | 254 | 1 -> 254 | - -> 0.89 | entry-date clustered (entry_date) | ELIMINATED |
| `COMMODITY_USO_RSI2_MR` | 254 | 254 | 1 -> 254 | - -> -0.15 | entry-date clustered (entry_date) | ELIMINATED |
| `FOREX_ZSCORE_REVERSION` | 244 | 219 | 1 -> 219 | - -> 0.29 | entry-date clustered (entry_date) | ELIMINATED |
| `HNB4-FUT-GAP-REV` | 234 | 234 | 234 -> 234 | -0.46 -> -0.46 | entry-date clustered (entry_utc) | ELIMINATED |
| `BOND_TIPS_BREAKEVEN_MOMENTUM` | 195 | 195 | 1 -> 195 | - -> 0.42 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_RATE_ANTICIPATION` | 156 | 156 | 1 -> 156 | - -> -0.43 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_YIELD_TREND` | 139 | 139 | 1 -> 139 | - -> -0.58 | entry-date clustered (entry_date) | ELIMINATED |
| `OPTIONS_VXX_CONTANGO_TREND` | 136 | 136 | 1 -> 136 | - -> 2.11 | entry-date clustered (entry_date) | OBSERVE |
| `BOND_AGGREGATE_CREDIT_MOMENTUM` | 125 | 125 | 1 -> 125 | - -> 1.30 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_DUAL_MOM_ABS` | 92 | 92 | 1 -> 92 | - -> 1.23 | entry-date clustered (entry_date) | ELIMINATED |
| `COMMODITY_CROSS_SECTIONAL_MOMENTUM` | 79 | 79 | 1 -> 79 | - -> -0.32 | entry-date clustered (entry_date) | ELIMINATED |
| `HERMES-CRYPTO-ETHBTC-RATIO-MR` | 75 | 75 | 1 -> 75 | - -> -1.59 | entry-date clustered (entry_date) | ELIMINATED |
| `BD-CREDIT-SPREAD-V2` | 72 | 72 | 1 -> 72 | - -> 1.76 | entry-date clustered (entry_date) | OBSERVE |
| `BOND_FOMC_POSTMEETING_DRIFT` | 56 | 56 | 1 -> 56 | - -> -0.70 | entry-date clustered (entry_date) | ELIMINATED |
| `PC-01` | 43 | 42 | 1 -> 42 | - -> 0.58 | entry-date clustered (entry_date) | BLOCKED_ON_DATA |
| `OPTIONS_PC_CONTRARIAN` | 40 | 40 | 1 -> 40 | - -> -0.21 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_FOMC_RATE_DIRECTION_DRIFT` | 39 | 39 | 1 -> 39 | - -> 1.25 | entry-date clustered (entry_date) | OBSERVE |
| `VIX_MEAN_REVERSION_SPY` | 16 | 16 | 1 -> 16 | - -> 1.49 | entry-date clustered (entry_date) | OBSERVE |
| `PC_JANUARY_MICROCAP` | 11 | 11 | 1 -> 11 | - -> 0.25 | entry-date clustered (entry_date) | OBSERVE |
| `FX_TRIANGULAR_RELATIVE_VALUE` | 5 | 5 | 1 -> 5 | - -> 1.21 | entry-date clustered (entry_date) | RETIRED |
| `COPPER_GOLD_RATIO_MR` | 2 | 2 | 1 -> 2 | - -> 0.31 | entry-date clustered (entry_date) | RETIRED |
| `TREASURY_DURATION_MOMENTUM` | 2 | 2 | 1 -> 2 | - -> -1.04 | entry-date clustered (entry_date) | RETIRED |

### Trade-level t withheld (n < 30; t and status unchanged)

| id | n | t | t_iid | status (unchanged) |
|---|---|---|---|---|
| `CM-03` | 27 | 2.98 | 2.98 -> - (withheld) | ACCUMULATING |
| `EQUITY_BB_BREAKOUT` | 27 | 0.87 | 0.87 -> - (withheld) | ACCUMULATING |
| `BH-TLT` | 25 | 0.40 | 0.40 -> - (withheld) | ACCUMULATING |
| `BH-ES` | 25 | 2.59 | 2.59 -> - (withheld) | ACCUMULATING |
| `BH-IEF` | 25 | 0.55 | 0.55 -> - (withheld) | ACCUMULATING |
| `CH-C2` | 25 | 4.23 | 4.23 -> - (withheld) | ELIMINATED |
| `FU-02` | 22 | -5.59 | -5.62 -> - (withheld) | ACCUMULATING |
| `CH-B4` | 22 | 2.44 | 2.44 -> - (withheld) | ELIMINATED |
| `BOND_TLT_TREND` | 21 | 1.03 | 1.03 -> - (withheld) | ACCUMULATING |
| `CH-C1` | 17 | 1.03 | 1.03 -> - (withheld) | ELIMINATED |
| `HERMES-08` | 15 | 1.47 | 2.69 -> - (withheld) | ACCUMULATING |
| `OP-02-PROXY` | 15 | -0.81 | -0.81 -> - (withheld) | OBSERVE |
| `FU_NQ_TREND` | 14 | 3.23 | 3.23 -> - (withheld) | ACCUMULATING |
| `CR-02` | 13 | 0.71 | 0.75 -> - (withheld) | ACCUMULATING |
| `BH-SPY` | 12 | 3.16 | 3.16 -> - (withheld) | ACCUMULATING |
| `BH-QQQ` | 12 | 2.77 | 2.77 -> - (withheld) | ACCUMULATING |
| `BH-NVDA` | 12 | 2.84 | 2.84 -> - (withheld) | ACCUMULATING |
| `BH-MSFT` | 12 | 3.18 | 3.18 -> - (withheld) | ACCUMULATING |
| `BH-GLD` | 12 | 1.99 | 1.99 -> - (withheld) | ACCUMULATING |
| `BH-BTC` | 12 | 1.52 | 1.52 -> - (withheld) | ACCUMULATING |
| `FU_ES_TREND` | 11 | 2.85 | 2.85 -> - (withheld) | ACCUMULATING |
| `EQUITY_EARNINGS_GAP_FADE` | 9 | 0.31 | 0.31 -> - (withheld) | ACCUMULATING |
| `EQUITY_RSI35_HOLD30_SMA` | 8 | 0.88 | 0.88 -> - (withheld) | ACCUMULATING |
| `T-EQUITY-01` | 3 | - | 0.33 -> - (withheld) | OBSERVE |
| `T-ETF-01` | 2 | - | -17.89 -> - (withheld) | OBSERVE |
| `T-FOREX-04` | 2 | - | -3.18 -> - (withheld) | OBSERVE |

237 row(s) also publish `distinct_entry_dates` for the first time (the field the review hub never carried).



`docs/strategies.json` (the summary export of the hub): `t` and `t_source` on the
same rows, and `holdout_cluster_t` where the holdout block moved.

`docs/strategies.html`: the t column, the `data-t` sort attribute and the five t
keys inside each row's `data-detail` payload, re-rendered from the hub with the
builder's own formatting rules (71 rows). The page is a
mirror of upstream's render, so re-rendering it from **this** hub also corrects
pre-existing disagreements (upstream's t is not this hub's t). Non-row page text
is byte-identical; every other row is byte-identical.

## The same defect had two more copies

* `tools/cost_basis_restatement.py` carried its own copy of the clustering key
  list and recomputed `t=None` for the re-minted rows, so its gate then reported
  six rows as "published on a basis its declaration contradicts". It now
  delegates to `tools/cluster_mint.py` - one mint, one key family.
* The gated holdout block (`row.oos.cluster_t`, `clusters`) is the same
  measurement on a sub-ledger: 18 rows published
  `cluster_t=None, clusters=1` over up to 145 holdout dates while the block's own
  `fails` list read `"OOS cluster t None < 2"`. Re-minted from the same ledger
  (18 rows). The block is only adopted when the
  recomputation reproduces the published cut (`cutoff` + `n`) and does **not**
  move the verdict; `0` verdict(s) would have moved.

## What this commit deliberately does NOT do

* No status re-rank. A t-dependent re-rank (ladder rung, falsifier kill switch)
  would flip at least three rows upstream found (`BOND_FOMC_RATE_DIRECTION_DRIFT`,
  `OPTIONS_VXX_CONTANGO_TREND`, `BOND_AGGREGATE_CREDIT_MOMENTUM`); that is a
  review decision, not a data repair. Rows whose published kill-switch text
  blamed the missing clustered t carry `falsifier_state_stale` instead.
* The three copies that still quote this snapshot - `docs/audit.html`,
  `docs/code/docs/strategy_hub/strategies.html` and `docs/archive/strategies.html`
  - carry an explicit staleness stamp emitted by `tools/stamp_stale_copies.py`
  (follow-up card `t_277ff04e`, record [`split_t_floor_record.md`](split_t_floor_record.md)).
  The audit's builder is upstream's `tools/hub_pick_audit.py` and the other two
  are copies by definition, so they are stamped rather than hand-edited, and
  `tools/stamp_stale_copies.py --check` is a CI gate.

## Verification

```
python tools/remint_hub_clusters.py --check      # hub + summary + page restate the ledgers
python tests/test_cluster_remint.py              # 12 acceptance cases
python tools/stamp_stale_copies.py --check       # pre-remint copies carry a stamp
python tests/test_stamp_stale_copies.py
python tools/publish_gate.py                     # PUBLICATION GATE PASSED
python tools/cost_basis_restatement.py --check   # every statistic on its declared basis
python tools/remint_hub_dsr.py --check           # every published DSR reproduces
python tools/reconcile_strategies_status.py --check
python tools/render_status_gate.py --check
python PLAN/tools/js_lint.py docs/strategies.html
```

`tests/test_cluster_remint.py` pins the three-points-three-dates case, the
`entry_date`-stamped ledger, the invariant error naming its row, the `t_iid`
floor, the cost-basis delegation, the page's cell formatting and a byte-confined
re-render.
