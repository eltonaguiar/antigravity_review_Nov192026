# ADR 0002 — gx10 PR swarm decisions, 2026-12-29

- **Status:** Accepted (implemented 2026-12-29)
- **Date:** 2026-12-29
- **Context:** local gx10 swarms handling open PRs in this repo and sibling repos; user approved proceeding on previously blocked items.

## Context

Several PRs were blocked behind a red `gates` check whose four failing steps also failed on `main` (last checked run 52439342168: DSR survivor counts basis, fills stamped after signal, gate acceptance tests, render-time gate). The user approved handling the remaining items and asked for each decision and its implications to be recorded.

## Decisions

### 1. Merge policy while `gates` is red on `main`
PRs #123, #124, #126, #127 were merged after each was checked and the failing `gates` steps were shown to reproduce on `main` (pre-existing, not caused by the PR). This did not weaken any gate.
**Implications:** the inherited red on `main` is still real and must be repaired at its root cause. Do not use "main is red too" as a standing reason to bypass a green gate once `main` is fixed.

### 2. PR #121 — edge panels and the trail20 test
The fresh 2026-12-28 panel snapshot marks three COMMODITY symbols gate_on: GLD, SLV, USO (>400-row filter). The old test asserted `len(row["marks"]) == 2`.
**Decision:** update `tests/test_risk_product_ledger.py` to assert the exact symbol set `["GLD", "SLV", "USO"]` instead of the stale count 2. Test run with `EDGE_DATA=data/edge`: 8 checks, 0 failed. PR merged (commit 271ffdd6).
**Implications:** the assertion is tied to the current snapshot universe; a future snapshot with a different qualifying set must update it. CI skips this test unless `EDGE_DATA` is set, so local runs with panel data are required.

### 3. PR #122 — cluster-neff page rebuild and 29 verdict changes
**Decision:** user approved the 29 verdict changes driven by the updated dispersion record (`published_sr0_backsolved` sd 0.0655120 -> 0.0655834, n 237 -> 238; pooled hurdle sd 0.151517 -> 0.148037). PR-scoped disclosure check passed; diff vs main is generated artifacts only. PR merged.
**Implications:** `docs/all_trades_canonical.json` (38 MB) is not in the repo, so the committed measurement is correct-by-pin, not fully rebuildable from source in a plain clone.

### 4. PR #125 — A4 evidence pointer correction
`FA326-A4-FORWARD-ONLY` cited `docs/forward_registries.json` for `CRYPTO-10D-FA-SHORT`, but that entry is not present there (checked 2026-12-29).
**Decision:** corrected the table row and JSON evidence string to cite the #326 discussion thread and to state that the entry was not found in the registry; JSON re-validated. PR merged.
**Implications:** A4, like A2 and A3, relies on discussion-thread evidence only. If it is to be relied on later, locatable artifacts must be committed.

### 5. Sibling repo decision carried here for context
TradingCompetitionFrameworks PR #330 (`scripts/build_dsr_cluster_neff.py`) was independently verified read-only (workflow `.github/workflows/dsr-cluster.yml:34` calls a script missing on main; builder writes only inside the worktree; test passes) and merged by the swarm.
**Implications:** the TCF dsr-cluster workflow now has its in-tree builder; no cross-repo dependency with PRs #122/#123.

## Status at close

- Open PRs/issues in this repo: 0 / 0.
- The four `gates` failures on `main` are NOT yet repaired as of 04:06Z; root-cause repair remains required and is tracked separately. No gate was loosened by the merges above.
