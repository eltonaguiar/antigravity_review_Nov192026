# Forward registry mirror: the drift, the two fields, and the gate

`docs/kyt_preregistrations.json` is a **mirror**. The source of record is the FTE
repo's `docs/strategy_hub/kyt_preregistrations.json`. On 2026-12-07 the mirror
fell behind the record and `docs/prereg_forward_audit.json` still published
`registry_in_sync: true`. This note records what moved and what now prevents it.

## What actually moved

Two fields, both on `KYT-06` (the VIX<25 z-fade row), were added on FTE and never
copied to the mirror. Nothing was removed from the mirror; `KYT-05R` and
`KYT-05` were already correct in both copies.

| path | mirror | FTE (source of record) |
|---|---|---|
| `tests.KYT-06.in_sample.t` | absent | `2.88` |
| `tests.KYT-06.in_sample.t_basis` | absent | "t is the ledger's iid t (2.88); the entry-date-clustered t is 2.84 - both sit on the row's 2.87 Bonferroni bar, which is why the row is ACCUMULATING rather than PROVEN." |

Content diff: 210 bytes (16,717 -> 16,927, LF). The mirror lacked the iid t and
the sentence that says the row is accumulating *because* of where the clustered
t sits against its own Bonferroni bar - the evidence that the row is not proven.

## Why the audit still said `True`

The recorded pair was `registry_sha256 = registry_fte_sha256 = 1c601e0a...` at
`audited_at 2026-12-07T14:51:57Z`. The timeline around it:

| time (UTC) | event |
|---|---|
| 14:51:57 | audit measured both copies: they were equal (`1c601e0a`) - true at that instant |
| 14:53:51 | FTE commit `ed6e7b6a` adds `in_sample.t` / `t_basis` (source becomes `7b758f46`) |
| 14:54:04 | review commit `abd7b69` rewrites the mirror and the audit artifact, but the audit's sha fields were not re-measured: it kept `1c601e0a` for **both** sides |

So the audit was not lying when it was written; it was **stale and echoing
itself**. A sha that both sides report is only meaningful if both are read after
the change, and here the artifact carried its own copy of the answer. That is the
same defect as a typed number in generated prose.

Two more weaknesses in the old check, both fixed here:

1. **Direction.** It read a hardcoded local FTE clone
   (`C:/Users/zerou/findtorontoevents_repo/...`). That checkout is a stale or
   unrelated lineage in general, and CI has no such path at all - where the check
   silently produced `None` instead of a verdict.
2. **Raw bytes.** It hashed raw bytes. The same registry is LF in git/GitHub and
   CRLF in a Windows worktree, so raw hashes disagree for identical content
   (`abcc33de...` vs `1c601e0a...`). Identity is content.

## What changed

- `tools/registry_sync.py` (new) reads the source of record on every run - the
  published FTE file pinned to a resolved commit - and compares
  line-ending-normalised content with the mirror. `--check` exits 1 on drift and
  names the moved fields by test id; `--sync` rewrites the mirror from the source
  and refuses a source that lost the `KYT-05R` provenance. A local
  `--fte-registry` path is still accepted for offline use and is labelled
  `local_file` in the artifact, so it can never masquerade as the record.
- `tools/prereg_forward_audit.py` measures `registry_in_sync` from a fresh read
  of both copies, records the FTE location/ref/commit and the moved fields, and
  pins the provenance of `KYT-05R` (`re_registration_of: KYT-05`,
  `counts_as_new_trial: true`, reason text + its sha256) and `KYT-05`
  (`measurement_void_reason` + its sha256). `--require-sync` exits non-zero on
  drift, an unreadable source, or lost provenance.
- `.github/workflows/gates.yml` runs `tools/registry_sync_gate.py` and then
  `prereg_forward_audit.py --require-sync` as a fail-closed step placed before
  the DSR/PBO gates, so a red gate further down cannot starve it. The step
  captures the exit code instead of letting `bash -e` abort it (see below).
- `tests/test_registry_sync.py` pins the behaviours: CRLF is not drift, a moved
  field is named, sync refuses lost provenance, and no sha is cached between runs.
- `tests/test_registry_sync_gate.py` stubs exit 0/1/2 through the gate, parses
  this workflow step, and executes its real bash with the codes stubbed, so the
  exit-code distinction cannot be flattened again.

## Exit 0 / 1 / 2: the caller used to flatten the verdict

`registry_sync.py --check` already separated three outcomes. The workflow did
not. GitHub runs `run: |` under `bash -e`, so any non-zero exit aborted the step
and **2 (source unavailable) and 1 (drift) both read as "failed"**; the step
placed first to stay visible was then the step that starved every later one, and
`--require-sync` never ran.

`tools/registry_sync_gate.py` owns the policy now:

| checker exit | gate action | audit artifact written |
|---|---|---|
| 0 | continue to `--require-sync` | `registry_in_sync: true`, last measured `true` |
| 1 | fail closed, moved fields printed, **no retry** | `registry_in_sync: false`, last measured `false` |
| 2 | retry: 3 attempts total, 20 s then 60 s | nothing yet - no measurement happened |
| 2 after retries | exit 2, distinct verdict, pinned fallback labelled stale | `registry_in_sync: null`, previous measurement kept |
| anything else | exit 3, GATE ERROR | nothing written |

**Unknown is a third state.** The original defect published `true` while the
state was unknown; publishing `false` would be just as wrong, because drift was
not observed either. The gate writes `null` into
`docs/prereg_forward_audit.json` and keeps the last measurement as
`registry_last_measured_in_sync` / `_at` / `_fte_commit` / `_fte_sha256` /
`_by`, so a reader can still see what was true when it was last read.

**One writer, three values.** `publish_state()` is the only code that writes the
artifact and every measured path calls it (`0 -> true`, `1 -> false`,
`2 -> null`). The first version of this gate called its only writer on exit 2,
so a measured DRIFT published `false` to the `--json` evidence file and left
whatever `registry_in_sync` the artifact already held - the same "a value that
agrees with itself but not with its source" defect this whole note is about.
See `registry_sync_gate_drift_writes_false.json` for the reproduced chain.

When the current ref is unreadable the gate compares once against the
`registry_fte_commit` recorded by the last audit, prints that the comparison is
**STALE**, records it as `registry_pinned_comparison`, and still exits 2: a
green run that measured nothing current is the defect, not the fix.

Measured: bad ref -> 3 attempts at 20 s and 60 s (81.8 s total), exit **2**,
`registry_in_sync: null`, pinned comparison against `95fbf8113ef1` matched and
was labelled stale. Drift -> one attempt, exit **1**, moved fields named.

## 2026-12-08T05:11Z: the gate caught the source of record being rewritten in place

While this policy was being added, FTE commit `d04ad904bf` ("correct KYT-05's FX
universe spelling and retire the duplicate KYT-05R") changed the record itself:
`KYT-05.universe` became the `=X` spellings **in place**,
`KYT-05.measurement_void_reason` was removed, and `KYT-05R` moved into
`superseded_entries`. The mirror still carried the filed row and the
re-registration, so the gate printed **VERDICT: DRIFT** with **7 moved fields**
and exited 1 - not a generic step failure, and not a retry storm.

That is the distinction working. What followed was a policy question, not a
tooling one: `registry_sync.reregistration_invariants()` failed on the **source**
(`KYT-05R is missing`, `KYT-05.measurement_void_reason is missing`), so `--sync`
refused and the mirror could not be moved without deciding whether an in-place
rewrite of a filed test was acceptable.

Main `22294a8` ("close both P0s - KYT-05 ticker suffix + per-engine T4
basis/convention") answered it: the corrected-in-place shape is now an accepted
third provenance shape, pinned by `universe_correction` (`from`/`to`/`kind`/
`unchanged`, with `to` required to match `universe` and to stay `=X`), the
mirror was updated, and `tests/test_registry_sync.py` gained
`test_corrected_in_place_keeps_the_provenance`. After merging that commit the
mirror equals the source (`d213004d`, 19,099 B, 8 tests) and `--check` exits 0.

## 2026-12-08T05:37Z: drift was measured, failed closed - and never written

`publish_unknown()` ran only on exit 2. `published_state("DRIFT")` returned
`False`, but that value reached only the gate's `--json` evidence file, so the
audit artifact kept the previous run's `true`, and the next unavailable run
promoted that stale `true` into `registry_last_measured_in_sync` - the field a
reader trusts as the last real answer. Two published artifacts disagreed and
the audit one was the wrong one.

Reproduced end to end with the real gate (offline: mirror and FTE copies, then
`tests[0].cost_bps_rt` 3.0 -> 7.7, then an `--fte-registry` that does not exist):

| step | exit | evidence JSON | audit artifact | last measured |
|---|---|---|---|---|
| 1 good run | 0 | `true` | `true` | - |
| 2 drift | **1** | `false` | **`true` (stale)** | - |
| 3 unavailable | 2 | `null` | `null` | **`true` (laundered)** |

After the fix - one writer called on every measured path:

| step | exit | evidence JSON | audit artifact | last measured |
|---|---|---|---|---|
| 1 good run | 0 | `true` | `true` | `true` |
| 2 drift | 1 | `false` | `false` | `false` |
| 3 unavailable | 2 | `null` | `null` | **`false`** |

The drift write keeps what the null write keeps: the artifact's own timestamps
(`audited_at` is never touched), the attempt history
(`registry_source_gate_attempts`), the moved fields the checker printed
(`registry_moved_fields`), and now the commit + sha the checker says it actually
read (`registry_last_measured_fte_commit` / `_sha256`, parsed from its report -
never copied from the artifact). A gate error (exit 3) measured nothing and
still writes nothing.

`tests/test_registry_sync_gate.py` pins the chain, not just the single cases:
G8 runs good -> drift -> unavailable and fails if `registry_last_measured_in_sync`
is ever `true` after a measured DRIFT; G9 asserts the evidence JSON and the
artifact agree on all three paths; G10 replaces `publish_state` with a recorder
that does not write and asserts nothing else touches the artifact. Reverting the
gate to "only exit 2 writes" fails five of the thirteen cases.

## Repair

    python tools/registry_sync.py --sync      # mirror <- source of record
    python tools/prereg_forward_audit.py --require-sync
    python tools/registry_sync.py --check     # exit 0 when repaired

Evidence: `registry_mirror_resync.json` (before/after, moved fields, invariants).

## 2026-12-08T05:50Z: the explanation fields are written by every measured path

`publish_state` has written `registry_source_error` and
`registry_source_gate_attempts` unconditionally on every measured path since
`dce4caf` - the null-only write went away with `publish_unknown()`. So the
residual reported after that fix ("after a drift the 404 and the exit-2 history
survive") does not reproduce on main. Run in sync -> unavailable -> drift on one
artifact and the drift leaves `registry_source_error: null`, attempt history
`[{exit: 1}]`, no `registry_source_unavailable_at`, `last_measured: false`, and
`agrees: true` in the evidence.

What was missing was the pin. Nothing failed if those two writes were moved back
under `if state is None`: the headline state would stay correct while its
explanation described a different run. `tests/test_registry_sync_gate.py` now
asserts it:

- G11 `test_unavailable_then_drift_describes_this_run_not_the_previous_one` runs
  unavailable -> drift on one artifact and fails if the 404 text or the exit-2
  attempt history outlives the drift that replaced them.
- G8's final re-drift also asserts the attempt history is `[1]`, not the
  unavailable run's.
- G10's recorder now captures `(state, verdict, attempt exits, error)` and
  asserts all three measured paths ask the one writer for *this* run's values;
  the gate error asks for none.

Mutations: moving the two writes under `if state is None` fails 4 of 14 cases
(including G11, with the leftover 404 text); restricting the writer call to the
null path fails 6. File restored, sha256 unchanged (`f85fb423...`).

Pitfall, measured: `prereg_forward_audit.py --require-sync` runs in the same
workflow step after a green gate and rewrites the artifact from its own payload,
so the gate-owned keys are absent after a green run. It writes what it measured
and drops what it did not - rule 4 - and a drift or unavailable run stops at the
gate, so the gate is the last writer exactly when its explanation matters.
