# T4T 29.51% → 95.09%: the emitter fill correction was reverted by the ledger mirror

Issue: [#61](https://github.com/eltonaguiar/antigravity_review_Nov192026/issues/61) — "Hardening gates fail on published claims, DSR disclosure and fill reconciliation".
Date: 2026-12-13. Base commit: `a4487645`. Failing run: [49133323935](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/49133323935), steps 22 and 34.

## What was broken

By 2026-12-13 the hardening run was red on exactly two steps:

| Step | Failure |
|---|---|
| 22 Fills stamped on the bar after the signal | `emitter_fill_remint --check: FAIL - no reminted trade found; the ledger is back on the pre-fix fills` |
| 34 Gate acceptance tests | `test_no_daily_bar_engine_fills_on_its_own_bar`: executable fills 29.51% vs the 80% bar |

The fills had already been fixed once — commit `c36eb89c` ("fix(emitter): fill on the bar after the signal - T4T 29.51% -> 95.29% PASS") re-priced 64,310 fills onto the next bar's open and stamped `signal_bar` / `entry_fill_bar` on every row.

They were then silently reverted. The ledger mirrors on 2026-12-09 (`2aa6cd62`, `4a977b43`, `a0156f45`) re-adopted upstream's rows wholesale, which carried upstream's same-bar fills and none of the remint stamps. Measured on `a4487645`: the hub carries **106,790 embedded trades and 0 with `entry_fill_bar`**.

The revert was also *self-concealing*. `tools/emitter_fill_remint.py` selects its work set from `docs/fill_convention_by_engine.json`, and that measurement was still the 2026-12-08 one (0 `NON_TRADEABLE_FILL` engines). So the tool answered:

    no engine is measured NON_TRADEABLE_FILL: the fill correction is already applied; keeping the recorded diff, nothing to re-mint

— a stale artifact silencing the repair it should have triggered. Nobody could reproduce the fix because the tool refused to look.

## What was measured

Re-running the measurement against the ledger actually being published:

    python tools/fill_convention_by_engine.py --out docs/fill_convention_by_engine.json

    169 of 213 engines fill on their own daily bar with no intraday stamp
    68,681 of 72,448 priced rows (94.8%)
    T4T 28.95% of 71,434 rows

## The fix

1. **Re-measured, then re-minted.** `fill_convention_by_engine.py` on the published ledger, then `emitter_fill_remint.py --apply`:

       169 non-tradeable engine(s); re-priced 66,064 of 75,110 trades on 169 row(s); 65,637 changed
       export: re-priced 68,118, changed 68,049
       trade_log: 106,790 rows, 66,064 changed

   Unpriced rows are left untouched and counted by reason (`pre_cache` 6,710, `no_panel` 194, `no_bar_after_exit` 68, `no_bar_after_entry` 15, `bad_price` 3, `one_bar_minimum` 2). Statistics, cluster `t` and the DSR are re-minted from the repriced ledger by the single mints the tool already uses.

2. **The tool can no longer be silenced by a stale measurement.** `tools/emitter_fill_remint.py` gained `measurement_predates_ledger()`: when nothing is selected *and* `docs/fill_convention_by_engine.json` is older than the hub's ledger vintage (`regenerated_at`, falling back to `generated_at`), the tool refuses with the measurement command to run instead of reporting "already applied". Ambiguous/missing stamps are treated as unknown, never as stale.

3. **A latent test defect on the same path.** `tests/test_t4_convention_split.py::test_thresholds_state_the_split` asserted `freeze_log[-1]["values_changed"] is False` — true only while the 2026-12-08 T4/T4T rename entry happened to be last. A legitimate 2026-12-10 freeze (`pbo.status` corrected, `values_changed: true`) landed after it, so the test failed on every honest entry. It never fired because the suite aborted earlier at `test_no_daily_bar_engine_fills_on_its_own_bar`. The assertion now finds the rename entry by content, which is what it meant.

4. **Regenerated the downstream artifacts, in dependency order.** `verify_action_plan.py` → `action_status.json`; `ledger_reconcile.py` → `ledger_reconciliation.json` (from the canonical, quarantine-aware ledger, so `source: canonical` and `quarantined_undated: 1752` are preserved); `remint_hub_clusters.py --apply`; `render_review_rows.py --ids <167 drifted> --apply`; `sync_render_rescope_rule.py` (EQ-05); `gen_readiness.py`; `build_state.py`; `gate_render.py --stamp`; `commit_gate_stamp.py --write`.

Nothing was weakened. Thresholds, floors and 25 bps are unchanged; no gate was relaxed or skipped.

## Verification

Local replay of all 34 executable steps of `gates.yml` against these artifacts (each step run in its own shell, `if: always()` semantics):

- step 22 emitter contract: `OK - 66064 reminted trade(s) ... T4T=95.09% of 71434 rows`; `tests/test_emitter_fill_remint.py` 9/9
- step 34 gate acceptance: `test_t4_convention_split.py` 9/9 (was failing at 29.51%)
- `verify_action_plan.py`: **PASS 15 | FAIL 0 | MANUAL 0 | PENDING 0** (T3, T4, T4T all pass)
- `gate_render.py --stamp`: **CLEAN** (was BLOCKED on T3, itself a fall-out of regenerating the reconciliation from the raw ledger without its quarantine)
- `commit_gate_stamp.py --write`: `CLEAN (15 pass / 0 fail), and every shipped page agrees with it`
- `test_render_review_rows.py` 10/10, `test_sync_render_rescope_rule.py` 13/13, `eq05_sector_proxy_audit.py --check` OK, `gen_readiness.py --check` renders identically apart from its own render stamp, `verify_readiness.py` RD-1..RD-4 PASS

Reconciliation diff versus `origin/main` is confined to the intended gate: identical `rows` block (`raw_total 106790`, `valid 105038`, `undated 0`, `quarantined_undated 1752`, `identity_holds true`), and the only gate that moved is `tradeable fill reconciliation` **False → True (29.51% → 95.09%)**. The three pre-existing failures (zero-duration trades, top-5 overlap, majority-beat-own-benchmark) are unchanged and were already red.

Steps 8 (`commit_gate_stamp --check`) and 28 (dispersion coupling) cannot pass before the commit exists / without a base SHA; both are satisfied by the CI run on the pushed commit.

## Why it happened, and what still would

The mirror is an **operator-run** tool (`tools/mirror_upstream_ledger.py`), invoked with an upstream checkout; no workflow calls it. Its docstring already enumerates the review-side blocks it preserves — the fill convention was not one of them. After this change the next mirror run will trip the remint refusal ("the measurement predates the ledger") instead of silently reverting, but the durable fix is to have the mirror re-run the remint, or to add the same coupling check the dispersion measurement has. That is deliberately left out of this PR: it is a behavioural change to a tool that touches every published row and deserves its own review.

Status: **paper only, no capital authorised.** These are run diagnostics on a research ledger, not a statement that any strategy is suitable for live trading.

## Follow-on: the dispersion restatement the repricing forces

Repricing the ledger changes every dispersion measurement taken on it, so the CI coupling step ("a ledger change regenerates the dispersion measurement") is satisfied only by re-measuring, and every page that quotes a survivor count must then restate that count's V/SD. Done in dependency order:

| Artifact | Before | After |
|---|---|---|
| `docs/dsr_cluster_neff.json/.html` | rebuilt | 32 / 15 / 3 published-neff-clustered pass |
| `docs/dsr_dispersion_measurement.json` | canonical_ledger SD 0.165193 | **0.1622658** (V 0.0263302) |
| `docs/dsr_sensitivity.json` | `sd_cross_sectional` 0.1651926 (2026-12-09) | **0.1622658** (2026-12-13) |
| `docs/dsr_pbo_gate_report.json` | 2026-12-08 | regenerated |
| `docs/contracts.html`, `docs/dsr_conventions.html`, `docs/dsr_cluster_neff.html`, `docs/strategies_audit.html`, `docs/strategies_financial_audit.html`, `docs/strategies_quality_picks.html` | cited the superseded basis | restated at the same precision (57 numeric cells) |

`check_dsr_disclosure.py --strict`: **PASS - 37 DSR survivor count(s) across 72 page(s) all carry V, SD, N and construction** (was FAIL, 20 of 37 with no matching basis).

Note for the next operator: the two `strategies_*` pages and `dsr_conventions.html` are hand-authored, so those restatements are direct edits, not generator output. If a future rebuild of `contracts.html` or `dsr_cluster_neff.html` re-emits the old basis, the citation source is `docs/dsr_sensitivity.json` — regenerate that first.

Local replay after these changes: **34 of 34 executable steps pass except step 8**, which compares the working-tree stamp against HEAD and can only pass once the commit exists.
