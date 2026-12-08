# Hub cost divergence — resolved (fte export re-minted at declared cost)

**Status: fixed.** The 9 ids in `hub_vintages_costs_vs_ledgers.json` disagreed on
DSR@296 because the fte export measured their statistics at the engine's cost while
the row declared `cost_bps_rt` (identical trades on both surfaces). The fte hub is
now re-minted at every row's declared cost, and DSR@296 recomputed from either
surface's own `evidence.trades` agrees to **0.0 (≤ 1e-6) on all 9 ids**.

| id | evidence bps before → after | mean net % before → after | DSR@296 (both surfaces) |
|---|---|---|---|
| E1-MIMO | 30 → 30 | 1.0078 → 0.7344 | 0.458778194 |
| HERMES-N07 | 5 → 10 | 0.314 → 0.264 | 0.531498453 |
| HERMES-N03 | 10 → 12 | 1.8011 → 1.7811 | 0.724496530 |
| HERMES-N04 | 10 → 10 | 1.3751 → 1.3751 | 0.517658141 |
| HERMES-N05 | 20 → 60 | 8.0329 → 7.6329 | 0.086407511 |
| HERMES-CRYPTO-ALT-CROSS-MOM | none → 20 | 1.764 → 1.584 | 0.077218899 |
| S1-MIMO | 30 → 30 | 2.5674 → 2.4674 | 0.915688799 |
| ET-06 | none → 8 | -0.1535 → -0.1535 | 0.000020960 |
| ET-08 | none → 8 | 1.0395 → 1.0395 | 0.281230118 |

(DSR@296 = the row-variance basis the hub publishes: `sr0 = bracket(296)/sqrt(n)`,
`DSR = Phi((sr-sr0)*sqrt(n-1)/denom)`.)

## What landed where

* `eltonaguiar/findtorontoevents_antigravity.ca` main:
  * `aae3e8b` — the emitter fix (`tools/cost_basis.py` + `tools/check_cost_basis.py`,
    `strategy_hub.reclassify_from_trades` reprices every trade at
    `max(declared, measured)` before any statistic is minted). It had existed only on a
    local branch, which is why the 00:01Z export still published the stale numbers.
  * `a975ded` — `tools/remint_hub_at_declared_cost.py` (re-mint without re-running the
    ingest pipeline, so the price/benchmark blocks are not degraded) + the re-minted
    `docs/strategy_hub/strategies_hub.json` + `tools/verify_hub_cost_remint.py` and the
    agreement artifact `docs/strategy_hub/cost_remint_dsr_agreement.json`.
  * `6e3ae83` — CI step calls `check_cost_basis.py` without a flag it does not define.
  * `4bcefed` — re-verification against this repo's current hub vintage.
* Ledgers are untouched (106,781 trades before and after); status labels, benchmark,
  price-reproduction and OOS blocks are unchanged.

## Residuals (not cost)

Against this repo's 2026-12-08T00:26:58Z hub, 210 of 224 rows with ≥10 trades agree at
DSR@296 within 1e-6. The 14 residuals (EQ-04, ET-10, ET-11, FX-02, FX-10, CM-03, CM-05,
CM-09, FU-05, PC_JANUARY_MICROCAP, PC-11_rsi50, CH-B1, CH-B6, CH-C6) are rows whose
ledgers differ beyond the cost convention (stop-fill/basis drift) or whose `net_pct`
rounding leaves a sub-basis-point residue; none is in the 9.
