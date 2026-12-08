# Registry sync job - production proof (2026-12-08)

The defect: `docs/kyt_preregistrations.json` is a mirror of the FTE repo's
`docs/strategy_hub/kyt_preregistrations.json`, and no workflow ever ran
`tools/registry_sync.py --sync`. Only `gates.yml` touched it, and only as a
check, so every FTE registry change reddened the hardening gates until someone
edited the mirror by hand (gates run 47998237973 red at 05:57:05Z, green again
46 s later).

The repair is `.github/workflows/registry-sync.yml`: a `repository_dispatch`
from FTE (plus a 6-hourly safety net, never a push trigger) runs `--sync`, gates
the repaired mirror *before* committing, commits only
`docs/kyt_preregistrations.json` when it changed, then gates the pushed tree
again in the same job. The gate itself is unchanged - it stays the verifier.

## What was observed

1. **The job's own wiring is gated.** `hardening gates` run
   [48000048904](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48000048904)
   on main@50453ab, green, with `tests/test_registry_sync_workflow.py` (5/5)
   and the existing registry suites (9/9, 14/14).
2. **A no-op run commits nothing.** `registry sync` run
   [48000233570](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48000233570)
   on main: `nothing to do: mirror already equals the source of record`,
   `nothing to commit (no-op run)`, gate `IN SYNC` before the commit and again
   after, and `main` stayed at 50453ab.
3. **The drift is reproduced, not hand-fixed.** Commit 293b3ca on this branch
   restored the mirror to its pre-advance bytes (16,717 B, sha `1c601e0a...`,
   the exact state the card describes). No workflow ran on that push - a
   `head_sha` query for it returns no runs - so no red gates run was created.
4. **The sync job advanced the mirror.** `registry sync` run
   [48000379888](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48000379888)
   read `VERDICT: DRIFT` (16,717 B vs 22,225 B), wrote 22,225 B
   (sha `95700bf6...`), passed the gate *before* committing, pushed a single
   commit `cf04b77` authored by `github-actions[bot]` -
   `chore(registry): mirror the FTE registry (sync run 48000379888)` - and
   passed the gate again on the pushed tree.
5. **The review repo went green without an intervening red run.** The only
   gates run for this branch is the pull-request run on this PR, whose head
   contains `cf04b77`; it is green.
6. **The provenance refusal still fires.** Running the same tool against a
   copy of the source with `KYT-05R` deleted returns exit 2,
   `VERDICT: SOURCE REJECTED ... lost its KYT-05/KYT-05R provenance`, and
   leaves the mirror byte-identical. `tests/test_registry_sync.py` case C2
   pins that, including the case where the mirror already equals the broken
   source.

This branch exists to produce that evidence. The only intended tree difference
against main is this note; the mirror is byte-identical to main's.
