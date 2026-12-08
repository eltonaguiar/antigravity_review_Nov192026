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
- `.github/workflows/gates.yml` runs `registry_sync.py --check` and
  `prereg_forward_audit.py --require-sync` as a fail-closed step placed before
  the DSR/PBO gates, so a red gate further down cannot starve it.
- `tests/test_registry_sync.py` pins the behaviours: CRLF is not drift, a moved
  field is named, sync refuses lost provenance, and no sha is cached between runs.

## Repair

    python tools/registry_sync.py --sync      # mirror <- source of record
    python tools/prereg_forward_audit.py --require-sync
    python tools/registry_sync.py --check     # exit 0 when repaired

Evidence: `registry_mirror_resync.json` (before/after, moved fields, invariants).
