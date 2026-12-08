# Pages refreshed after the P0 unblock — what moved, and what now stops it moving back

Task: `t_37ac30e0` (follow-up to `t_8f47eaea`, main `22294a8`, hardening-gates run 47993396819
all 27 steps green). Written 2026-12-08.

## The state the pages now publish

| fact | value | artifact |
|---|---|---|
| research gate | **CLEAN**, 14 pass / 0 fail / 0 manual | `docs/action_status.json`, `docs/gate_stamp.json` (blocking `[]`) |
| T1 | PASS — `closed_tests=1`, `open_legs=19`, `unserved=none`, registry 8/8 runnable, 0 blocked | T1 evidence string |
| KYT-05 forward record | 9 closed trades, mean +1.93%, 2026-07-07 → 2026-11-04, 6 legs open | `docs/forward_progress.json` |
| T4 | PASS — 89.5% of 935 matched fills within 25 bps, median implied cost 0.0 bps, 1,500 sampled (seed 7), seed-11 replication 90.7%; tolerance 25 bps, threshold 80% unchanged | `docs/ledger_reconciliation.json` |
| ledger | 105,028 valid of 106,781 raw, identity holds, 1 duplicate removed, 0 exit-before-entry | same |
| KYT-05R | superseded duplicate, **not a trial** | `docs/kyt_preregistrations.json` → `superseded_entries` |

## Surfaces that were stale, and who owns each one now

| surface | owner | was | now |
|---|---|---|---|
| `docs/state.html` | `tools/build_state.py` | "BLOCKED on two P0s", 12 pass / 2 fail, T1 `closed_tests=0`, T4 18.3% of 383, a 600-trade sample matching on 383, the 15.4/35.2/51.2 convention sweep and "1.57% impossible" — all typed into the builder | the gate sentence, the pass/fail split and the ledger/T4 paragraph are **assembled from `action_status.json` and `ledger_reconciliation.json` at build time**; the ELI5's fill figure is read from the same artifact. No typed number survives. |
| `docs/state.json` | hand-maintained data for the page | `classes[0].forward` "T1's closed_tests=0 is structural"; `classes[2].forward` 9 tests / 0 closed / 13 legs; `classes[5].forward` the BLOCKED paragraph; `challenges[19]` and `[21]` the same | rewritten to the numbers above; the FX and futures forward rows now state the closed test, the open legs and the CLEAN gate. The 5-survivor registration's own `gate_state` is labelled as that registration's, not the research gate's. |
| `docs/readiness.html` / `.json` | `tools/gen_readiness.py`, `tools/build_readiness.py` | regenerated but G1 read `NOT WIRED` while the validator derived `FAIL` (the renderer could not see `forward_progress.json`) | G1 now derives from `forward_progress.json` by **the validator's own rule**; `tools/verify_readiness.py` passes 5 of 5 (RD-1..RD-4 + banner). `readiness.json` no longer lists KYT-05R and carries KYT-05 at 9/100. |
| `docs/readiness_verification.json` | hand-written record | its `contradicted_by` text quoted T1 FAIL and gate_stamp BLOCKED as if current | the pre-fix findings are preserved **verbatim** in `docs/review_2026-12-07/readiness_verification_findings.json`; the live record is now a v2 re-verification that names the current artifacts and points at the dated history |
| `docs/preregistry.json` / `.html` | `tools/preregistry.py` | KYT-05 badged `MUTATED`, KYT-05R badged `NEW` and listed as a live registration | KYT-05 is `CORRECTED` with the recorded from/to, kind, unchanged fields and an attribution of **every** moved field; KYT-05R is carried as `SUPERSEDED` (bytes preserved, not a trial, not counted) |
| `docs/strategies.html` (two forward tables) | new `tools/refresh_forward_tables.py` | upstream's copy of upstream's `prereg_forward.json`: KYT-05R at 0/100, KYT-05 at 0/100, "Generated 2026-12-07T14:52:35" | re-rendered from **this repo's** `docs/forward_progress.json` in upstream's own markup: 8 tests, KYT-05 at 9/100 with its 6 open legs, no KYT-05R |
| `docs/overview.html` | `tools/build_overview.py` | 9 forward tests, 0 closed | 8 tests, 9 closed trades |
| `docs/index.html`, `docs/overview.html` banner | `tools/stamp_banner.py` (Pages build step) | "Render-time gate: BLOCKED · 12 pass / 2 fail · blocking T1, T4" | stamped from `gate_stamp.json` → CLEAN / 14 pass / 0 fail |
| `docs/strategies_merged.html` | no builder in-repo (`tools/check_merged_page.py` validates structure only) | status strip, class-strip badge, tab tooltip and footer all said BLOCKED / 12 pass / 2 fail | CLEAN / 14 pass / 0 fail |
| `docs/live_picks_tracker.html` + `docs/data/live_picks_tracker.json` | no builder (the page is a shell over the JSON) | "strategy gate is BLOCKED (12 pass / 2 fail)" in prose, in the JS banner and in the JSON `note` | CLEAN / 14 pass / 0 fail; the stale "0 closed forward trades so far" line reads 1 |
| `docs/market_snapshot.html` + `docs/data/market_snapshot.json` | no builder | "The gate is BLOCKED" twice, and `informational_only: "... gate BLOCKED, no capital"` | research gate CLEAN |
| `docs/clean_data_tests.html`, `docs/picks_vs_benchmark.html`, `docs/simulations.html` | no builder | footers "gate BLOCKED · 0 proven" / "Gate state: BLOCKED"; a table header tooltip "No row is PROVEN while the gate is BLOCKED" | "gate CLEAN"; the tooltip now states the actual promotion condition (PBO ≤ 0.05 **and** DSR ≥ 0.95 at N=110 and N=296) |

## The preregistry chain: how a correction is now recorded instead of published as a mutation

`tools/preregistry.py` reads `docs/kyt_preregistrations.json` (the mirror of the forward source of
record, pinned by `tools/registry_sync.py`) for two new things:

* `tests[].universe_correction` — the recorded from/to, kind, evidence and "fields unchanged" list.
  An entry whose published spec differs is badged `CORRECTED` **only if every difference is
  attributed**. The recorded field must reproduce the new value exactly; a `gate.trials`/`gate.t_min`
  move is accepted only when the family really lost that many registered tests to supersession and
  both hurdles equal the within-family Bonferroni quantile `z(1 − 0.025/trials)`. Anything left over
  is published as `MUTATED` with the unattributed fields listed. Today KYT-05 attributes two
  effects: `universe` (the recorded =X correction) and `gate.trials 5 → 4` / `gate.t_min 2.58 → 2.50`
  (the z_fade family lost KYT-05R, so its Bonferroni hurdle recomputed).
* `superseded_entries` — an id there keeps its published bytes and its chain entry but is badged
  `SUPERSEDED` and excluded from the live tests. Dropping it would delete the record of a filed
  trial and would make `tools/publish_gate.py` fail on a removed pin.

The rebuild also republished 29 hub rows whose `status` had moved since the 23:20Z publish; each is
badged `MUTATED` with the moved fields named (`status: CANDIDATE -> OBSERVE` and similar), which is
the audit trail the tool documents. `docs/preregistry_pins.json` was re-recorded in the same commit
for the 30 ids whose spec moved (KYT-05 + those 29 hub rows); that two-file diff **is** the review
mechanism — the chain alone cannot catch a consistent rewrite.

`preregistry.json` entries 180 → 181 (KYT-05R kept as superseded, one hub row newly registered);
counts: 179 unchanged / 0 new / 1 corrected / 1 superseded / 0 mutated after the rebuild.
Two runs on unchanged inputs produce an identical body and page (the only moving field is the
`generated_at` stamp).

## The new gate: a page may not quote a gate snapshot the artifacts have moved past

`tools/check_gate_phrases.py` (+ `tests/test_gate_phrases.py`, wired into `gates.yml` after the
render-status gate) reads `docs/gate_stamp.json` and checks every shipped page/JSON under `docs/`
(excluding `archive/`, `code/`, `06_AUDIT2_PAGE/`, `PROVEIT/`, `strategy_hub/` and the dated
`review_*` records) for:

* a status attached to the gate by name — "Render-time gate: …", "Gate status: …",
  "Gate state: …", "strategy gate is …", "research gate is …", the bare footer "gate BLOCKED";
* a pass/fail split near one of those names or near `action_status`.

The verdict banner at the top of `index.html`/`overview.html` is excluded on purpose: `pages.yml`
restamps it from the same stamp and fails closed (exit 2) if the stamp is missing, so its committed
bytes are not a shipped claim. A scorecard with a third figure (`N pass / M fail / K not wired`, the
readiness sheet) is skipped. Both directions are pinned: a consistent page passes, a stale split
fails, a stale verdict fails, a BLOCKED stamp with its own split passes, and a CLEAN claim against a
BLOCKED stamp fails (7 cases, `python tests/test_gate_phrases.py`).

This is the reach that was missing: nine of the surfaces above are hand-typed and have no builder,
so regenerating the artifacts could never fix them.

## Verification run (all locally, in a detached worktree at `origin/main` = 22294a8)

```
python tools/registry_sync.py --check                          IN SYNC (mirror == source of record)
python tools/prereg_forward_audit.py --require-sync           8/8 runnable, 0 blocked, KYT-05R SUPERSEDED
python tools/gate_render.py --stamp                            CLEAN (no P0 failures)
python tools/verify_action_plan.py                             14 pass / 0 fail in CI (local T7 fails only
                                                               because docs/nonoverlap.json is gitignored)
python tools/publish_gate.py                                   PUBLICATION GATE PASSED (registry_entries 181)
python tools/gen_readiness.py --check                          byte-identical
python tools/verify_readiness.py                               5 of 5 PASS
python tools/refresh_forward_tables.py --check                 8 tests, page matches a fresh render
python tools/check_gate_phrases.py                             36 claims across 388 files, all current
python tools/check_dsr_disclosure.py --strict                  PASS
python tools/render_status_gate.py --check                     RENDER CLEAN
python tools/reconcile_strategies_status.py --check            OK (5 quarantined rows masked)
python tools/cost_basis_restatement.py --check                 OK
python tools/remint_hub_dsr.py --check / remint_hub_clusters   OK / OK
python tools/render_review_rows.py --check-drilldown           296 cards, 0 problems
python tools/stamp_stale_copies.py --check                     OK
python tools/check_merged_page.py                              OK
python tests/test_gate_phrases.py                              7/7
python tools/test_verify_readiness.py                          9 cases behave as specified
+ test_dsr_disclosure, test_dsr_basis, test_registry_sync, test_gate_render, test_gate_pbo_dsr,
  test_reconcile_strategies_status, test_cost_basis_restatement, test_dsr_remint, test_cluster_remint,
  test_reconcile_cluster_guard, test_render_review_rows, test_stamp_stale_copies, test_eq05_sector_proxy,
  test_sync_render_rescope_rule, test_freshness, test_snapshot_banner, test_live_picks_book
```

`docs/gate_stamp.json` was left at its `22294a8` bytes (`--stamp` was run and exited 0; its only
difference was a new `generated_at`, and the pages quote the committed stamp).

## Residuals (named, not hidden)

* `docs/forward_progress.json` is upstream-owned (`tools/hub_prereg_forward.py` /
  `tools/hub_forward_progress.py` live in the fte repo). `docs/strategies.html` remains a copy of
  upstream's render for every block except the two forward tables this tool re-renders; a future
  upstream re-mirror (`tools/mirror_upstream_ledger.py --renders`) will copy those blocks back and
  `refresh_forward_tables.py` must be re-run after it. It has a `--check` for exactly that.
* The 5-survivor registration's `gate_state` really is `BLOCKED`; `state.html` now says so as
  *that registration's* state so it cannot be misread as the research gate.
* `tools/verify_action_plan.py` writes `docs/action_status.json`; it must not be run on a checkout
  without `docs/nonoverlap.json` (a gitignored artifact) because T7 then fails and the artifact is
  rewritten with that local failure. CI runs it with the artifact present.
