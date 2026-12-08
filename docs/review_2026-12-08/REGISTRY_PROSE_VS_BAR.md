# The retired filing is in the bar, and now the prose says so

Cycle 69, 2026-12-08. Scope: the KYT-05 / KYT-05R decision that cycle 68 left open.

## The decision, and where it was already made

Cycle 68 flagged FTE `d04ad904bf` as a gate change: it replaced the filed re-registration
`KYT-05R` with an in-place `tests.KYT-05.universe_correction`, which took the z_fade family
from 5 filed trials to 4 and the Bonferroni bar from 2.58 to 2.50. Removing a filed trial
loosens the bar; the review stance is that a filed hypothesis keeps its slot.

FTE `e4bc598` (00:40 EST) answered it the right way: `multiple_testing.retired_trials_counted`
declares `KYT-05R: z_fade`, `family_trials.z_fade` is 5, and `tools/hub_prereg_forward.py`
adds the retired entry back before `bonferroni_t`. The enforced bar is **2.58**, not 2.50.
That is the decision this reviewer would have made, so it stands.

## What was still wrong: the document answered its own question twice

Two prose fields in the same registry still said the opposite of the arithmetic:

| field | said | enforced |
|---|---|---|
| `tests.KYT-05.universe_correction.why_in_place` | "KYT-05R ... is superseded by this correction and is **not counted as a separate trial**" | counted: z_fade 5, bar 2.58 |
| `superseded_entries[KYT-05R].superseded_reason` | "would double-count ... in the trial denominator. Preserved here for the record; **not a trial**" | counted once, by `retired_trials_counted` |

A reader (or a tool keyed on the sentence) quotes 2.50 while the runner judges at 2.58. No
verdict moves today - every z_fade test is `INSUFFICIENT_N` - but the two numbers are the kind
of pair that survives into a review note and is later cited as "the bar was 2.50".

## Fix

1. FTE source of record (pushed `b9a7957f60bc`): both sentences now say the filing is no
   longer *measured* but stays in the z_fade denominator, so the surviving tests keep 2.58 and
   not 2.50; the superseded entry also carries `counts_in_bonferroni_denominator: true` so the
   claim is machine-checkable rather than prose-only.
2. Review `tools/registry_sync.py`: `reregistration_invariants()` already asserted
   `family_trials == active + retired`. It now also requires the structured flag on every
   retired entry and scans every string field of the retired entry **and** of the correction
   that superseded it for exclusion phrasing (`not counted`, `does not count`, `excluded from
   the denominator`, `not a separate trial`, `not in the denominator`), naming the field that
   disagrees.
3. `tests/test_registry_sync.py`: five cases (honest shape passes; flag missing; family_trials
   short by the retired filing; prose exclusion in either location; the shipped mirror must
   pass its own invariant).

## Proof, both directions

Same guard, two documents:

```
ORIGIN/MAIN REGISTRY   ok=False
  KYT-05R.counts_in_bonferroni_denominator is None, expected True
  KYT-05.universe_correction.why_in_place says 'not counted' while multiple_testing counts
  KYT-05R in the denominator: the prose and the bar disagree
FIXED REGISTRY         ok=True, failures=[]
```

Tests: `tests/test_registry_sync.py` + `tests/test_registry_sync_gate.py` -> 27 passed
(the pre-existing case that builds the corrected shape needed the new flag, which is the
contract changing, not a test being bent).

## Gates and measurement

- `tools/registry_sync.py --check` -> exit 0, IN SYNC, mirror sha256 `95700bf6967b`
  (22,225 B, 8 tests) == source of record at FTE commit `9bd40677cff4`.
- `tools/prereg_forward_audit.py --require-sync` -> exit 0; registry_in_sync true;
  registry_sha256 == registry_fte_sha256 == `95700bf6967b...`; KYT provenance ok;
  8 of 8 runner-schema tests runnable, 1 superseded entry.
- `tools/publish_gate.py` PASSED; `tools/render_status_gate.py --check` RENDER CLEAN;
  `tools/gate_pbo_dsr.py` PASS (18/18); `PLAN/tools/check_code_links.py` OK (296 rows, 69
  code_paths, 0 missing); `PLAN/tools/check_ledger_integrity.py` OK (0 critical).

## Not changed

Rule, params, gate, cost, universe and forward windows are untouched. KYT-05R stays in
`superseded_entries` with `counts_as_new_trial: true` and its re-registration provenance. No
live verdict moves: all z_fade tests remain `INSUFFICIENT_N`.
