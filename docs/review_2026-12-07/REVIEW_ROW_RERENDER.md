# The two rows that lagged the hub, and the drilldown card nobody re-checked

Card: `t_6a74ec05` (follow-up to `t_c54dd679`). Report of record:
[`review_row_rerender.json`](review_row_rerender.json) (written by the renderer) and
[`cluster_remint_after_n_drift.json`](cluster_remint_after_n_drift.json) (the
re-mint's own post-write audit).

## The two defects

1. **Page n lag.** `ET-05` published `data-n=406` over a 407-trade ledger and
   `ET-12` `data-n=1105` over 1106. The rows' mean, PF, win-rate, `by_symbol`,
   `span`, `last_trades`, `oos_split` and detail payload were all one trade behind
   the hub. `tools/remint_hub_clusters.py --check` reported this as
   `page n drift (stale count, not a contradiction)` - a report, not a failure.
   It also could not be fixed by the tool that reported it: the remint owns the t
   family and the fixed IS/OOS split, not a whole row.
2. **`docs/drilldown_v4.html` was stale whole.** It is upstream's card render
   copied by `tools/mirror_upstream_ledger.py --renders`; nothing re-checked it.
   The `BD-02` card still said `status BLOCKED_ON_DATA`, `side BOTH`, `data
   yfinance` and the pre-restore rule text over a hub row that is `ELIMINATED`
   with 105 trades.

## Why a builder render alone is wrong

Upstream's `tools/strategy_hub.py` at fte `7d98eb111` (blob `ddeff737`) is what
produced the page, so it is the right formatter. Run as-is against this hub it
also *re-derives* things this hub owns:

- four rows (`BOND_FOMC_RATE_DIRECTION_DRIFT`, `R6_crypto_rp_mom_top3`,
  `HEN-TAC-CRY-MOM12`, `HEN-TAC-ETF-RSI2`) flipped `OBSERVE -> ELIMINATED` under
  the builder's own falsifier pass;
- `227` rows lost their `benchmark` block (`benchmark_vs_spy()` needs the panel
  series and returns `None` without it - the review hub carries the vintage);
- `26` rows got a different `falsifier_state` and `44` a different `horizon`;
- `ET-05` came out `QUARANTINED` with **no chips** - "price identity failed ·
  excluded from evidence" and "pre-quarantine: OBSERVE" are review-side renders
  (`tools/reconcile_strategies_status.py`) the builder never emits.

So `tools/render_review_rows.py` uses the builder as a **formatter**: it pins the
builder's paths, replaces `benchmark_vs_spy()` and `horizon_of()` with the hub
row's own blocks, no-ops the falsifier/quarantine status writers and the
`class_leaderboard` benchmark override, then re-applies the quarantine status cell
and asserts the result reproduces from the hub. The builder's row template, chips,
provenance cell, `data-*` attributes and payload assembly are untouched.

## What moved

| id | page n | hub n | mean | gross | PF | win | status | benchmark chip | OOS cutoff |
|---|---|---|---|---|---|---|---|---|---|
| ET-05 | 406 -> 407 | 407 | +0.4154 -> +0.4128 | 0.495 -> 0.493 | 1.43 | 58.37 -> 58.23% | QUARANTINED (chips kept) | `LAGS ... -9.6%/yr` -> `LAGS SPY -4.1%/yr` | 2013-05-01 -> 2013-06-03 |
| ET-12 | 1105 -> 1106 | 1106 | -0.0327 -> -0.0332 | 0.047 | 0.96 | 51.22 -> 51.27% | ELIMINATED (BACKTEST) | `LOSES -2.6%/yr` | unchanged |

The old `LAGS ... -9.6%/yr` chip was not derivable from the row's own benchmark
block (which said `excess +1.1`); it was a chip from an older hub vintage. The
re-rendered chip is the hub's `excess_ann_pct` (-4.1) in the builder's own chip
text, so the visible claim and the published block now agree. `ET-12`'s
`oos_contradicts` moved with the ledger (`+0.024%/cluster t -0.12` ->
`+0.023%/cluster t -0.14`).

Only those two rows changed in `docs/strategies.html` (296 rows before and after,
non-row bytes identical; the renderer refuses the write otherwise).

## The gate

`page_n_drift` is no longer a carve-out. `audit_page()` fails - and
`rewrite_page()` refuses - any rendered row whose `n` disagrees with its own
ledger, whether it is `n=0` over trades or one trade behind:

```
page: 237 rendered row(s) with a ledger; 0 t-family problem(s)
```

No `page_n_drift` line is printed because the list is empty
(`cluster_remint_after_n_drift.json:page_n_drift = []`). The parent card's
`cluster_remint_whole_row.json` keeps its pre-fix `page_n_drift` entries on
purpose - that file is the record of what was wrong before this re-render; the
post-fix audit is the `_after_n_drift` sibling. Pinned by case K in
`tests/test_cluster_remint.py` (flagged, refused, reported; the ledger's own count
accepted) and by `test_published_page_has_no_n_drift`.

## The drilldown

`docs/drilldown_v4.html` is now regenerated from this hub through the builder's
own `_write_drilldown_v4()` (not copied from upstream), then re-stamped with the
quarantine card note. 13 of 296 cards moved; `BD-02` now reads `ELIMINATED` /
`LONG` / `Binance funding / FRED yield curve` / `curve_steepener [FRED T10Y2Y; TLT
as the duration leg]`, matching the hub row.

Two review-side stamps survive the regeneration, in this order: the re-scoped rule
text of `EQ-05` (published in full, not the builder's 300-character slice, through
`sync_render_rescope_rule.rewrite_card()`'s own guard), and the quarantine card
note. Both are applied before the card is compared, so
`sync_render_rescope_rule.py --check` and `reconcile_strategies_status.py --check`
stay green.

`tools/render_review_rows.py --check-drilldown` is the new CI gate (wired into
`gates.yml` above the stale-copy check): every card must carry the hub's status,
side, data source and rule for its id, and a quarantined card its note. It needs
no builder, so a future mirror copy that disagrees with the hub fails the build
instead of shipping. `tools/mirror_upstream_ledger.py --renders` no longer copies
upstream's drilldown at all - it now requires `--builder`, re-renders every row
whose n lags this hub whole, and regenerates the drilldown from this hub.

## Verification

```
python tools/render_review_rows.py --builder <fte@7d98eb111>/tools/strategy_hub.py \
        --ids ET-05,ET-12 --check              # 0 stale
python tools/render_review_rows.py --check-drilldown   # 296 cards, 0 problems
python tools/remint_hub_clusters.py --check             # 237 rows, 0 problems, no drift
python tests/test_cluster_remint.py                     # 15/15 (12 + case J + case K)
python tests/test_render_review_rows.py                 # 9/9
python tools/sync_render_rescope_rule.py --check        # EQ-05 keeps its full re-scoped rule
python tests/test_sync_render_rescope_rule.py           # 11/11
python tools/reconcile_strategies_status.py --check      # 5 quarantined rows, both renders
python tools/render_status_gate.py --check
python tools/remint_hub_dsr.py --check
python tools/cost_basis_restatement.py --check
python tools/stamp_stale_copies.py --check
python tools/mirror_upstream_ledger.py --check           # four-way 106,781
python tools/publish_gate.py                             # PASSED
python PLAN/tools/js_lint.py                             # PASSED
```

Builder provenance is recorded in `review_row_rerender.json` (path, git blob
`ddeff737`, pinned-blob match, `TRIAL_COUNT` 237 taken from the hub's own
`evidence.dsr_trials`), because "the builder" without a commit is not a
reproducible input.

## Residuals

- `ET-05`'s page detail no longer carries the old review-side `status_source`
  sentence ("deflated Sharpe 0.5595 at N=233 ...") - that string was a page
  vintage the hub no longer holds; the hub says `computed from ledger` and the
  DSR vintage travels in `evidence.dsr*` (recorded in the report's
  `review_blocks.dsr_vintage`). No rendered slot existed for it in the builder's
  payload, so it is reported rather than invented.
- `evidence.price_reproduction` has no rendered slot in the builder's row either;
  it stays in the hub (`priced 0, unevaluable 407 - no panel for this symbol,
  gate not evaluable, not failed`) and is recorded per row in the report.
- The renderer needs a builder checkout (`--builder` / `REVIEW_HUB_BUILDER`). The
  shipped surfaces are still gated without it: n agreement by
  `remint_hub_clusters --check`, drilldown by `--check-drilldown`.
