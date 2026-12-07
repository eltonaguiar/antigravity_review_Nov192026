# Reproducing every number on this site

Reviewer requirement: a downloadable ledger plus a script that recomputes it. One command does both.

    python tools/reproduce_all.py

It runs twelve generators in dependency order — canonical ledger, reconciliation, effective sample
size, trial registry, regime table, regime permutation, DSR sensitivity, DSR power design, execution
simulation, forward-registry audit, pre-registration registry, gate stamp — and writes
`docs/reproduction_manifest.json` with the exit code and a **stable hash** for each artifact.

Stable hashing strips `generated_at`, `ts`, `registered_at`, `frozen_at` and `last_hash` before
hashing, so two runs that differ only in their timestamp still compare equal. That is what makes
"did this change?" a real question rather than a diff of clocks.

## Current state (2026-12-06T19:46:53+00:00)

    steps 12   failed 0   drifted 0   reproduced_clean True

Two consecutive runs produced identical stable hashes for all twelve artifacts. The gate step exits 1
**by design**: `tools/gate_render.py` blocks while any P0 task fails (currently T1 forward registry,
T4 fill reconciliation). A gate exiting nonzero is the gate working; reproduction is measured on the
artifact, which is why the manifest records both the exit code and the hash.

## Verifying a single claim

Every published figure names its generator:

| claim | artifact | generator |
|---|---|---|
| ledger accounting 79,440 = 75,382 + 1,752 + 2,306 | `docs/all_trades_canonical.json` | `tools/canonicalize_ledger.py` |
| price reconciliation 20.7%, median cost 24.0 bps | `docs/ledger_reconciliation.json` | `tools/ledger_reconcile.py` |
| 110 of 158 strategies below 200 non-overlapping trades | `docs/nonoverlap.json` | `tools/build_nonoverlap.py` |
| 522 enumerated trials vs 48,577 reported | `docs/trial_registry.jsonl` | `tools/build_trial_registry.py` |
| regime gate does not discriminate (28 real vs 25.8 shuffled, p=0.255) | `docs/regime_permutation.json` | `tools/regime_permutation.py` |
| 0 DSR survivors at N>=296, 2 trials affordable at n=300 | `docs/dsr_sensitivity.json`, `docs/dsr_power_design.json` | `tools/build_dsr_sensitivity.py`, `tools/dsr_power_design.py` |
| ledger fits same-bar close (36.1%) not next-open (17.7%) | `docs/execution_sim.json` | `tools/execution_sim.py` |
| forward registry is metadata-only, 0 runnable | `docs/prereg_forward_audit.json` | `tools/prereg_forward_audit.py` |
| 14,255 of 75,382 trades predate their symbol's data | `docs/universe_reconciliation.json` | `tools/build_universe_snapshots.py` |

| derived status 74 advertised -> 0 survive | `docs/status_derivation.json` | `tools/derive_status.py` |
| 3 impossible FOREX weekend stamps, equity 27% on holidays | `docs/calendar_audit.json` | `tools/calendar_audit.py` |
| 55 of 158 strategies have no price series | `docs/price_coverage.json` | `tools/build_price_coverage.py` |
| two forward registries: A unrunnable, B une lapsed | `docs/forward_registries.json` | (composed from `readiness.json` + the audit) |
| BOND is the only class that flips negative | `docs/convention_class_verdicts__b.json` | `tools/convention_class_verdicts__b.py` |

If a row in this table disagrees with the page, the artifact is right and the page is stale — the
artifacts are generated, the prose is not.

Every artifact also carries `inputs`: the ledger path, its sha256, byte size and mtime. `docs/all_trades_canonical.json`
is gitignored, so an artifact built from a stale local copy is not reproducible from the repo - check the sha256
before quoting a number, and re-run the generator if it differs. `tools/side_sign_audit.py` prints
`WARN stale-input` when its input disagrees with the tracked export on per-strategy LONG/SHORT presence.
