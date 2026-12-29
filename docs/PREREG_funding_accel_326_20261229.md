# PREREG - funding-acceleration family audit answers (#326), 2026-12-29

**Paper only, zero capital.** These four answers were given in discussion
[#326](https://github.com/eltonaguiar/TradingCompetitionFrameworks/discussions/326) and until now
lived only in that thread. They are audit conclusions about an **existing** family - not new
claims. No existing claim is edited, and nothing is added to `families/*.json` or `entries/`.

## Family

- `family_id` **oms1-funding-accel-8**, season OMS-1, hypothesis `funding-accel-short`,
  `trials_declared` 130 (TCF `families/fundacc8.json`).
- Signal `funding_acceleration > 0.05`, SHORT, exit `tp_atr` 2 / `sl_atr` 1.5 / `time_stop_bars` 5.

## The four answers

| id | answer | status | evidence |
|---|---|---|---|
| FA326-A1-THRESHOLD | The 0.05 threshold is a registered family parameter, declared in the family config before the run - not a cut tuned on the results. | registered | `families/fundacc8.json` (`signal.value` 0.05, `trials_declared` 130) |
| FA326-A2-PLATEAU | Results are flat across 0.01-0.20: a plateau, not a peak at 0.05. | measured | #326 audit run - the sweep numbers are in the thread; the sweep output is not committed |
| FA326-A3-BOOTSTRAP | The 5-symbol bootstrap was verified (the family's symbols, resampled, keep the sign of the result). | measured | #326 audit run - the bootstrap output is in the thread, not committed |
| FA326-A4-FORWARD-ONLY | CRYPTO-10D-FA-SHORT stays forward-test only; no promotion is claimed from the audit. | registered | discussion #326 (as checked 2026-12-29, `CRYPTO-10D-FA-SHORT` is not present in `docs/forward_registries.json`) |

A2 and A3 are `measured` with the thread as the only evidence pointer: the audit artifacts were
not committed anywhere, so their numbers are citable only as "reported in #326". If they are to
be relied on later, the sweep and bootstrap outputs must be re-run and committed - this document
does not upgrade them. For A4, the claimed forward-book entry could not be located in
`docs/forward_registries.json` on 2026-12-29; the only evidence is the #326 thread.

## Machine-readable entries

```json
[
  {"id": "FA326-A1-THRESHOLD", "kind": "audit_conclusion", "registered_at": "2026-12-29T02:19:35Z",
   "spec": {"claim_id": "oms1-funding-accel-8",
            "value": "signal threshold 0.05 is a registered family parameter, not a tuned cut",
            "date": "2026-12-29",
            "evidence": "TradingCompetitionFrameworks families/fundacc8.json (signal.value=0.05, trials_declared=130)",
            "status": "registered"},
   "verify": "UNCHANGED"},
  {"id": "FA326-A2-PLATEAU", "kind": "audit_conclusion", "registered_at": "2026-12-29T02:19:35Z",
   "spec": {"claim_id": "oms1-funding-accel-8",
            "value": "flat across 0.01-0.20 (plateau, not a peak at 0.05)",
            "date": "2026-12-29",
            "evidence": "discussion #326 audit run (sweep output not committed)",
            "status": "measured"},
   "verify": "UNCHANGED"},
  {"id": "FA326-A3-BOOTSTRAP", "kind": "audit_conclusion", "registered_at": "2026-12-29T02:19:35Z",
   "spec": {"claim_id": "oms1-funding-accel-8",
            "value": "5-symbol bootstrap verified",
            "date": "2026-12-29",
            "evidence": "discussion #326 audit run (bootstrap output not committed)",
            "status": "measured"},
   "verify": "UNCHANGED"},
  {"id": "FA326-A4-FORWARD-ONLY", "kind": "audit_conclusion", "registered_at": "2026-12-29T02:19:35Z",
   "spec": {"claim_id": "oms1-funding-accel-8",
            "value": "CRYPTO-10D-FA-SHORT stays forward-test only",
            "date": "2026-12-29",
            "evidence": "discussion #326 (CRYPTO-10D-FA-SHORT not found in docs/forward_registries.json as checked 2026-12-29)",
            "status": "registered"},
   "verify": "UNCHANGED"}
]
```

Every entry is `UNCHANGED` against the family as filed: this document records what was asked and
answered, it does not re-register the family.
