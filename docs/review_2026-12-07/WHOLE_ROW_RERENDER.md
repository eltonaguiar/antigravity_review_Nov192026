# The four bond rows that said n=0 over a ledger with trades

Card: `t_c54dd679` (follow-up to `t_277ff04e`, and the page half of `t_76878b4a`
/ `t_b77ff146`). Report of record: [`whole_row_rerender.json`](whole_row_rerender.json).

## The defect

After the bond ledger restore, `docs/strategies_hub.json` carried 105 / 85 / 143 /
122 closed trades for `BD-02` / `BD-04` / `BD-08` / `BD-10` while the published
`docs/strategies.html` row for each still said `n=0` and
`prov p-none` - "no closed trades". The whole row was the pre-restore ledger:
`data-n`, `data-mean`, `data-gross`, `data-t`, `data-pf`, `data-wr`, the numeric
cells, the provenance cell and the status cell.

`tools/remint_hub_clusters.py` deliberately did not touch them: it re-renders the
t family only, and attaching a t to a row whose own count says zero publishes
evidence the row denies. The exemption was an allowlist of four ids
(`STALE_ROW_PAGE_VS_LEDGER`) - which is exactly how the contradiction survived a
re-mint that had already restored 237 rows' cluster statistics.

## What moved

The four rows were re-rendered **whole** from the hub with the builder that
produced the page this repo mirrors: upstream `tools/strategy_hub.py` at fte
commit `7d98eb111` (`tools/strategy_hub.py` blob `ddeff737`). The builder was run
against **this repo's** `docs/strategies_hub.json`, so every number in the row is
the hub's, formatted by the builder's own rules. Cross-check: for all four ids the
builder's row at `7d98eb1` has identical `data-*` attributes and visible cells to
the row produced from the review hub (only the embedded `audit3` sub-payload
differs, by float repr) - the row is the builder's output of the hub, not a
hand-shaped row.

Only those four rows changed in `docs/strategies.html`; every other row and all
non-row page text is byte-identical (296 row ids before and after, 4 changed).

| id | page n | hub n | mean | t | PF | win | status | IS / OOS cell |
|---|---|---|---|---|---|---|---|---|
| BD-02 | 0 -> 105 | 105 | -0.244 | -0.70 | 0.83 | 44.8% | ELIMINATED | IS +0.05 (t0.13, n37) / OOS -0.40 (t-0.81, n68) |
| BD-04 | 0 -> 85 | 85 | +0.484 | 0.99 | 1.35 | 49.4% | RETIRED | IS +0.24 (t0.43, n63) / OOS +1.19 (t withheld: n22<30) |
| BD-08 | 0 -> 143 | 143 | +0.272 | 0.81 | 1.20 | 51.8% | RETIRED | IS +0.29 (t0.83, n132) / OOS +0.08 (t withheld: n11<30) |
| BD-10 | 0 -> 122 | 122 | -0.185 | -0.45 | 0.89 | 54.9% | ELIMINATED | IS +0.24 (t0.47, n77) / OOS -0.91 (t-1.35, n45) |

The t family and the fixed IS/OOS split were then re-minted from each row's own
ledger by `tools/remint_hub_clusters.py --apply`, which is why BD-04/BD-08 show
"t withheld: n<30" on their out-of-sample half rather than the ratio of two
marks.

## The gate

`STALE_ROW_PAGE_VS_LEDGER` and its skip are gone. `audit_page()` now **fails** on
a rendered row that says `n=0` while its hub row carries trades, and
`rewrite_page()` refuses to attach a t to such a row; `page_rows_predating_ledger()`
reports the ids and no row is excused by id. Pinned by case J in
`tests/test_cluster_remint.py` (flagged by the audit, refused by the rewrite, and
accepted once the row carries the ledger's own count).

`--check` also reports, without failing, any page row whose n lags its ledger by
a trade (`page n drift`): `ET-05` 406->407 and `ET-12` 1105->1106 are that
pre-existing page-vintage drift, not the n=0 contradiction. Their whole-row
re-render is NOT taken here - `ET-05` is QUARANTINED and its review-side
quarantine chips are not produced by the builder, and both rows' review
`benchmark` vintage would be replaced by the builder's recompute. Follow-up card
opened for a review-side whole-row renderer.

## Verification

```
python tools/remint_hub_clusters.py --check      # 237 page rows with a ledger (was 233); 0 t-family problems
python tests/test_cluster_remint.py              # 13 acceptance cases (12 + case J)
python tools/render_status_gate.py --check       # page advertises no status the data refuses
python tools/reconcile_strategies_status.py --check
python tools/publish_gate.py
```
