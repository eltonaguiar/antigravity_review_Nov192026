# 2026-12-13 - recover the emitter fill re-mint after a hub re-mirror

## What was broken

`gates.yml` was red on main in three places, all one cause:

- `tools/emitter_fill_remint.py --check`: "no reminted trade found; the ledger is back on the pre-fix fills".
- `tests/test_t4_convention_split.py::test_no_daily_bar_engine_fills_on_its_own_bar`: T4T was
  29.51% of 67,317 rows, against the unchanged 80% bar.
- `tests/test_t4_convention_split.py::test_thresholds_state_the_split` read the LAST
  `freeze_log` entry and asserted `values_changed is False`; the 2026-12-10 PBO status
  correction legitimately appended an entry with `values_changed: true`, so the test was
  asserting about whichever edit happened most recently instead of about the T4 rename.

The hub was re-mirrored from upstream after the 2026-12-08 fill re-mint, which replaced the
re-priced trades with the pre-fix fills (0 of 106,790 trades carried a `fill_remint` stamp).
`docs/fill_convention_by_engine.json` still described the FIXED state (191 next_bar,
5 intraday_same_bar), so `select_engines()` selected nothing and `--apply` was a no-op while
`--check` correctly failed.

## What changed

- `tools/emitter_fill_remint.py`: new `--engines-from PATH` option. It reads the engine list
  from a recorded `FILL_REMINT_DIFF.json` so the same re-mint contract can be re-applied when
  the hub has reverted but the convention artifact already describes the fixed state.
- `tests/test_t4_convention_split.py`: the freeze-log assertion now looks the T4 rename entry
  up by its reason instead of assuming it is the last entry.

## Artifacts regenerated (all by their own committed tools)

- `docs/strategies_hub.json`, `docs/strategies.json`, `docs/all_trades.json`,
  `docs/trade_log.csv`: 64,310 trades on 154 engines re-priced by
  `emitter_fill_remint.py --apply --engines-from docs/review_2026-12-08/FILL_REMINT_DIFF.json`.
- `docs/review_2026-12-08/FILL_REMINT_DIFF.json/.md`: the diff of this pass
  (64,310 priced, 63,884 changed; unpriced rows counted by reason).
- `docs/review_2026-12-07/cluster_remint.json` and the hub summary/page t-fields:
  `remint_hub_clusters.py --apply`.
- `docs/ledger_reconciliation.json`: `ledger_reconcile.py --json ...` (T4T 29.51% -> 95.29%).
- `docs/gate_stamp.json`, `docs/action_status.json`, `docs/status_gate_report.json`,
  `diag/hub_entry_audit.json`, `docs/snapshot_banner_audit.json`: their own tools.

## Verification (local, on this branch)

PASS: `emitter_fill_remint --check` (64,310 stamps, T4T=95.29%), `test_emitter_fill_remint`
(8/8), `test_t4_convention_split` (9/9), `remint_hub_dsr --check`, `remint_hub_clusters --check`,
`cost_basis_restatement --check`, `dsr_denominator_contract --check`,
`reconcile_strategies_status --check`, `stamp_status_counts --check`, `hub_entry_audit --check`,
`check_gate_phrases`, `check_dsr_disclosure --strict`, `snapshot_banner --check`,
`render_status_gate --check`, `gate_pbo_dsr`, `check_hub_freshness --base origin/main`,
`verify_action_plan` (T1/T4/T4T PASS now), `test_gates_no_starvation`.

Still red and NOT touched by this change: T3 (1,752 undated trades in the scored ledger) and
T7 (`docs/nonoverlap.json` / canonical ledger absent). Both need the derived ledger artifacts,
not a code tweak, and are tracked on issue #61.

## Follow-up

The re-mirror can clobber the re-mint again. A post-mirror step that runs the re-mint (or a
mirror that refuses to overwrite stamped trades) would make this durable; not done here.
