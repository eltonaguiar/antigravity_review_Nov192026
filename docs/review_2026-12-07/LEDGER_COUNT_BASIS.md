# Closed-trade count: which number a page may quote

**Answer.** Two artifacts carry two counts and both are ledger-backed. `docs/all_trades.csv`
is a mirror of the upstream export and carries **106,781** rows. The review site's hub of
record (`docs/strategies_hub.json`), `docs/all_trades.json`, `docs/trade_log.csv` and
`docs/ledger_reconciliation.json` carry **106,779**. The site-wide defect was that the
snapshot banner read its *"current published hub"* count from the CSV, so eight pages told
the reader the hub had 106,781 and that any other count was stale.

## What was measured

| artifact | rows | basis |
| --- | --- | --- |
| upstream `docs/strategy_hub/all_trades.json` (fte main, hub 2026-12-07T23:06:41Z) | 106,781 | upstream emission |
| upstream `docs/strategy_hub/trade_log.csv` | 106,781 | upstream emission |
| upstream hub `closed_trade_count` / sum of `evidence.n` | 106,781 | generator output |
| review `docs/strategies_hub.json` (2026-12-07T12:03:56Z) | 106,779 | declared-cost restatement |
| review `docs/all_trades.json` | 106,779 | declared-cost restatement |
| review `docs/trade_log.csv` | 106,779 | upstream emission (older vintage) |
| review `docs/all_trades.csv` | 106,781 | upstream emission (newer vintage) |

The two-row gap is freshness, not a decision: the export was refreshed later in the day and
added ET-05 `SPY 2026-12-01..2026-12-07` and ET-12 `GLD 2026-12-07..2026-12-07`, and advanced
five exits (BD-06, BD-07, EQ-08, ET-03, ET-12). The hub and the JSON were not re-mirrored
because a blind re-mirror re-unmasks the four quarantined rows and drops the review's
cost-basis restatement (card `t_a31425ab`).

## What was fixed

* `tools/snapshot_banner.py` now reads `closed_trade_count` from the hub, cross-checks it
  against the sum of embedded `evidence.n`, counts live/paper rows from the hub's own trades,
  and — when the CSV sits at another vintage — names the export instead of quoting it as the
  hub's count. The note disappears by itself once the two agree.
* Nine banner pages re-stamped; `overview.html` regenerated (it had been shipping the literal
  placeholder `{CANON}` because `build_overview.py` templated `{{CANON}}` and never passed a
  value).
* `gates.yml` runs `tools/snapshot_banner.py --check` and `tests/test_snapshot_banner.py`, so a
  banner cannot again claim a count the published hub does not carry.

## What was deliberately not done

* The hub, `docs/all_trades.json` and `docs/trade_log.csv` were not relabelled 106,781. The
  hub's per-row blocks (benchmark vintage, `price_reproduction`, DSR dispersion) are produced
  by review-side paths with no committed tool; importing upstream's row block would import its
  price-reproduction verdict, which contradicts ET-05's quarantine reason.
* `docs/all_trades.csv` was not rewritten down to 106,779: it is the newest upstream mirror and
  the recorded input (`sha256 cce01930…`, 106,781 rows) of `docs/pbo_permutation_null.json`.

## Still open

1. One ledger per site: the CSV and the JSON differ in cost basis on 4,471 rows
   (ledger-rebuild cards `t_a2d9aca2` / `t_8472bf97`).
2. Re-mirror the hub/JSON/trade_log once the quarantine travels with the data (`t_a31425ab`);
   the site's count then becomes 106,781 with no page edit.
3. Re-run `tools/pbo_permutation_null.py` whenever the export's basis changes — measured
   observed PBO 9.13% (emission, 106,781) vs 10.71% (restated, 106,779), both far above the
   5% gate; never hand-edit the artifact.

Full numbers, page tallies and gate results: `docs/review_2026-12-07/ledger_count_crosscheck.json`.
