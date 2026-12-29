# Pre-existing test failures: triage inventory

Baseline: commit 1321bf36 (before this branch's local commits), clean detached
worktree, `pytest tests/ -q` -> 449 passed, 16 failed. The identical 16 fail on
the branch head, so none are caused by recent changes. This note records what
each red is, so they stay visible and nobody "fixes" them by weakening a test.

Current: 454 passed, 11 failed - the 5 `test_commit_gate_stamp` failures are
fixed (the fixture hashed the CRLF bytes of gate_thresholds.json while the gate
hashes the LF-normalized bytes, so every fixture stamp rendered BLOCKED; the
fixture now normalizes like the gate - no assertion was changed).

| Group | Tests | Root cause | Evidence |
|---|---|---|---|
| T4 convention split (pinned) | test_t4_convention_split::test_check_T4_fails_closed_on_every_renaming | The artifact cannot satisfy both `within >= 80%` and `tradeable_row >= 80%`: the ledger's returns fit only same-bar (look-ahead) conventions. | tracked map: fit 31.8% / tradeable 95.09%; regenerated map: fit 89.4% / tradeable 31.78%. See OVERLAP_GATE_STRUCTURAL_FINDING.md (D3). |
| External data path (ENVIRONMENT-BLOCKED) | test_units_and_annualization (2) | Defaults to `C:/Users/zerou/diag/tournament/investigation/deepdive_v2/ledgers`, which does not exist on this host. Not a code bug and not fixed by editing the test - it needs that data (or a `LEDGERS` env override pointing at a real ledger dir) on the machine. | FileNotFoundError WinError 3 on that path. |
| Published-artifact staleness | test_live_picks_guard (3) | docs/data/live_picks_effective.json was built from pinned ref a892cac (as_of 2026-12-07) while live marks are 2026-12-28: 503.51h behind a 12.0h window (A15). Rebuilding from the pinned ref fixes A17 but leaves A15 stale; `--source live` would refresh it but changes the published book. | check_picks_guard output. Decision pending, artifact left as committed. |
| Artifact / stamp consistency | test_emitter_fill_remint (2), test_merged_pulse_caveats (2) | Emitter group now root-caused: `emitter_fill_remint --check` says "no reminted trade found; the ledger is back on the pre-fix fills", and `--report` refuses because the fill-convention measurement (2026-12-13) predates the ledger of record (2026-12-27). Re-measuring the current ledger is the documented D3 result (fit 89.4% / tradeable 31.78%), i.e. the repair needs the return-construction decision, not a test edit. Merged pulse: not root-caused yet. | `--check`/`--report` output; fails identically at 1321bf36. |

Related honesty red: index.html states CLEAN while docs/gate_stamp.json says
BLOCKED - the page and the stamp disagree.

Rule for all of these: fix the artifact or the source, never the assertion.
