# ADR 0001 — Representing zero closed forward trades in a fail-closed gate

- **Status:** Accepted (implemented 2026-12-08)
- **Date:** 2026-12-07
- **Context:** `tools/verify_action_plan.py`, task T1

Implementation notes, including the one narrowing of the proposal, are at the end of this file.

## Context

The forward gate asserts, in `check_T1`:

```python
return (fresh and closed > 0), f"fresh={fresh} closed_tests={closed}..."
```

with the in-code comment *"The PASS condition is unchanged: a forward trade must close."*
The artifact (`docs/forward_progress.json`) is currently fresh, but no forward trade has
realised a P&L yet, so `closed_tests=0` and the gate reports:

```
P0 T1 is FAIL: fresh=True closed_tests=0; registry runnable=8/9 blocked=1
```

That failure is correct on its own terms and has held for 17+ consecutive runs. The
pressure it creates is the problem: because FAIL is the only non-PASS state, everything
that is *not* evidence (no trade opened yet, trade open but not closed, registry row
unmeasurable) renders identically to evidence-of-a-defect. Three responses are then
tempting, and all three are wrong:

1. **Treat `closed_tests == 0` as "no data, therefore exempt"** — the gate stops blocking
   before it has tested anything, and every downstream consumer reads green.
2. **Relax the predicate** (`closed >= 0`, or drop `closed > 0`) — a tautology; the gate
   then passes on a stale-but-fresh file alone.
3. **Count something adjacent as a close** (a paper-pilot observation, a backtest row, a
   same-bar resolution) — this fabricates the exact evidence the gate exists to demand.

The gate is also read by `gen_readiness.py` and the readiness stamp, so any weakening here
propagates into "advertised rows" without a second review.

## Decision

Keep **PASS ⇔ `fresh and closed > 0`**. Introduce a third *reported* state so the reason a
gate is blocking is legible without ever granting credit:

| State | Meaning | Blocks? | `--strict` exit |
|---|---|---|---|
| `PASS` | predicate holds | no | 0 |
| `FAIL` | predicate false **and** evidence exists to judge it | yes | 1 |
| `PENDING` | predicate false **because there is no closing trade yet** | **yes** | 3 |

Rules:

1. **`ok` stays a bool equal to `state == "PASS"`.** Callers (`strict` exit code,
   readiness stamp, the `BLOCKED (n reasons)` summary) keep working unchanged; PENDING is
   an added detail field, never a new way to be green.
2. **PENDING requires a nonempty evidence-free window, not merely a zero.** It is emitted
   only when `closed == 0` **and** `fresh` is true **and** the audit artifact names at
   least one runnable test row. A stale file or an unparseable registry is `FAIL`: those
   are defects, and "we have no data" must not cover for them.
3. **PENDING carries a deadline and escalates.** The record states
   `closes_required`, `first_opened_at`, `days_elapsed`, `deadline_days`. Past the
   deadline, PENDING is reported as FAIL with `reason=no_close_within_deadline`. A gate
   that can sit in "not my fault yet" forever is a PASS with extra words.
4. **Registry progress is reported beside the gate, never as credit.** `runnable=7/8` is a
   useful signal that the machinery works; it is displayed on the same line (as it is
   today) and is explicitly not a substitute for a close.
5. **Exactly one close is required.** The threshold is 1 because the claim under test is
   "this pipeline can produce a resolved forward trade at all". Instead of raising the
   count to make the gate look rigorous, T1 states what it tests; statistical adequacy is
   the job of T3/T5 and the DSR/PBO stamps, which already exist.

Illustrative detail string, unchanged shape for existing log scrapers:

```
PENDING fresh=True closed_tests=0 closes_required=1 opened_at=2026-11-19 deadline_days=45
        days_elapsed=18; registry runnable=7/8 blocked=1; reason=no_closed_forward_trades
```

## Consequences

- The gate remains red until a real forward trade closes. No CI consumer can mistake
  PENDING for success: the exit status is nonzero and `ok` is false.
- An operator reading a red run learns *which* of three things is true — broken shop,
  broken evidence, or simply no trade yet — instead of being told "FAIL" about a pipeline
  that is working as designed.
- The deadline converts "waiting" into a bounded state, so silence becomes a finding.
- Cost: `check_T1` grows a small state machine and the readiness stamp must render a third
  value. PENDING also adds a field an over-eager consumer could misread as PASS; the
  mitigation is that `ok` is unchanged and the strict exit code never returns 0 for it.

## Alternatives rejected

- **PASS on zero closes** — the "no data ⇒ nothing to disprove" fallacy; it inverts the
  fail-closed property the gate exists to provide.
- **Skip the check when `closed == 0`** — an exemption that also removes the freshness
  requirement, unblocking the gate entirely.
- **Lower the floor to `closed >= 0`** — tautological; also breaks `gen_readiness.py`,
  which reads the same predicate to decide whether the ledger is forward-verified.
- **Provisional green ("PASS\\* with a footnote")** — the footnote is what humans skim past;
  a non-PASS state that still exits nonzero is the only version that stays honest.

## Implementation (2026-12-08)

Accepted and implemented. What changed:

| file | change |
|---|---|
| `tools/verify_action_plan.py` | `check_T1` returns a third element naming PASS/FAIL/PENDING; `T1_DEADLINE_DAYS = 45`; `--strict` exits 3 when PENDING is the only non-pass |
| `tools/gate_render.py` | `blocking_tasks` includes PENDING, so the stamp stays BLOCKED and the reason reads `P0 T1 is PENDING: ...` instead of `is FAIL` |
| `tools/gen_readiness.py` | accepts `PENDING` for T1, requires `gate_stamp` to be blocking T1, parses `opened_at` / `days_elapsed` / `deadline_days` (aborts if absent) and renders them; the action-check total includes a pending count |
| `tools/templates/readiness.html` | the action-check sentence carries the pending count |
| `tools/verify_readiness.py` | RD-1 documents that PENDING derives row 1 = FAIL |
| `tests/test_gate_render.py` | a P0 PENDING fixture must block and name the state |

Rules as implemented:

1. `ok` is unchanged (`fresh and closed > 0`); for PENDING it is `False`, so every existing
   caller keeps its meaning and `--strict` never returns 0 for a wait.
2. PENDING requires a nonempty evidence-free window: `closed == 0`, `fresh`, `runnable >= 1`, and
   at least one **open position** with a parseable `entry_ts`. The last clause is this
   implementation's reading of "no closing trade yet": the clock starts when a position exists,
   because before that nothing can close. A test that never opened (KYT-05, registered
   2026-06-19, no position) therefore cannot grant the whole gate a wait.
3. The deadline is enforced: past `T1_DEADLINE_DAYS = 45` the state returns FAIL with
   `reason=no_close_within_deadline`, so "waiting" cannot become permanent.
4. Registry progress (`registry runnable=A/B blocked=C`) stays on the same evidence line and
   grants nothing.
5. Exactly one close is required (`closes_required=1`).

Narrowing of the proposal: the readiness scorecard's badge vocabulary stays PASS / FAIL /
NOT WIRED, and PENDING renders there as **FAIL**. `verify_readiness.py` polices that three-value
vocabulary across pages, and a wait must not look like a fourth pass-like class. The state is not
hidden — it is printed verbatim in the page's `T1 state` cell and in row 1's evidence, with
`opened_at`, `days_elapsed` and `deadline_days`.
