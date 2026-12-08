# Closed-trade count: which number a page may quote

**Answer.** One count, carried by the ledger of record: **106,781 closed trades**. The review hub
(`docs/strategies_hub.json`), `docs/all_trades.json`, `docs/trade_log.csv`, `docs/strategies.json`
and `docs/ledger_reconciliation.json` all carry 106,781, and the sum of the hub's embedded
`evidence.n` agrees. `docs/all_trades.csv` is the flat upstream export and carries the same count,
so the snapshot banner's "different vintage" sentence has disappeared by itself.

## How the gap closed

The 2026-12-07 cross-check (`ledger_count_crosscheck.json`, kept as the measurement of record for
that day) found the hub at 106,779 while the export carried 106,781. The two-row gap was freshness:
the export had been refreshed from fte main and included ET-05 `SPY 2026-12-01..2026-12-07` and
ET-12 `GLD 2026-12-07..2026-12-07`, plus five advanced exits. A blind re-mirror was unsafe because
it would have reverted the review's transforms (declared-cost restatement, price-identity
quarantine, PBO/DSR demotion).

Two conditions had to land first, and did:

1. the price-identity quarantine now travels with the upstream data (card `t_a31425ab`, fte commit
   `6c1ab587`), so a mirror no longer re-masks the four quarantined rows;
2. the mirror itself is a **ledger-delta merge**, not a copy: `tools/mirror_upstream_ledger.py`
   adopts only the rows that changed upstream (7 ledger rows across 6 strategies), restates them on
   the row's review cost basis, and keeps every review-side block the upstream generator cannot
   produce - `benchmark` (8.7% vintage), `evidence.price_reproduction` ("no panel - gate not
   evaluable"), the DSR vintage, `evidence.cost_basis`, the quarantine fields, the gate provenance
   and the `trade_direction` disclosure. Because the merge republishes `net_pct`, it then re-mints
   `evidence.dsr` from each row's own ledger with `tools/remint_hub_dsr.py` (224/224 reproduce after
   the merge; 5 rows moved).

The mirror ran against fte main `7d98eb112dc701e43fa70fe00d2769f7f0a6de25`
(hub generated `2026-12-08T00:01:02Z`) and wrote `ledger_mirror_106781.json` next to this file.

| artifact | rows before | rows after |
| --- | --- | --- |
| review hub `closed_trade_count` / sum of `evidence.n` | 106,779 | **106,781** |
| review `docs/all_trades.json` | 106,779 | **106,781** |
| review `docs/trade_log.csv` | 106,779 | **106,781** |
| review `docs/strategies.json` (sum of `n_closed_trades`) | 106,779 | **106,781** |
| flat export `docs/all_trades.csv` | 106,781 | 106,781 (untouched) |

## What moved, and what deliberately did not

* The hub's ledger-derived blocks for the six affected rows (BD-06, BD-07, EQ-08, ET-03, ET-05,
  ET-12) were adopted from fte main; ET-05 gained one close (n 406 -> 407) and ET-12 one
  (1,105 -> 1,106). The five other changes are advanced exits or one re-entry, count-neutral.
* The review's row verdicts did not move: `benchmark` (8.7% vintage), `price_reproduction`
  ("no panel"), the 5 QUARANTINED rows, the 0 CANDIDATE demotion and the `trade_direction`
  disclosure are carried through unchanged. `evidence.dsr` is re-minted from the merged ledger, not
  carried stale (see `dsr_remint.json`).
* `docs/all_trades.csv` was **not** rewritten. It already carried 106,781 and is the recorded input
  sha of `docs/pbo_permutation_null.json`; the export's cost basis did not change, so the PBO
  permutation null was not re-run.
* The hub's aggregate panels (`class_performance`, `recent_closed`, `timestamp_view`) are review-side
  computations with no committed generator and were left on their previous vintage. They lag the
  ledger by at most the 7 mirrored rows; every per-row ledger, count and gate is current.
* The static renders `strategies.html` and `drilldown_v4.html` were refreshed from fte main's render
  of the same commit and then re-stamped by this repo's own tools (`render_status_gate.py --apply`,
  `reconcile_strategies_status.py`, plus the hub-recorded EQ-05 re-scope), so the page's count,
  status pills and quarantine cards match the hub rather than the pre-mirror export.

## Residual

One ledger per site is still open on **cost basis**, not count: the export is the upstream emission
basis, `docs/all_trades.json` is the review declared-cost restatement, and the two differ on the
rows the review restated (cards `t_a2d9aca2` / `t_8472bf97`). The count is now the same everywhere.

Gates at the mirror commit: `render_status_gate --check`, `reconcile_strategies_status --check`,
`cost_basis_restatement --check`, `check_dsr_disclosure --strict`, `gate_pbo_dsr`,
`remint_hub_dsr.py --check`, `publish_gate`, `snapshot_banner --check` + `tests/test_snapshot_banner.py`,
plus the reconcile/cost/DSR/EQ-05 acceptance suites - all pass. `gate_render.py` remains BLOCKED on
its pre-existing P0 defects (T1 forward ledger, T4 fill reproduction, T5 trial count), unrelated to
the count.
