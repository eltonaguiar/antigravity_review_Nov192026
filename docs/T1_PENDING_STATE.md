# T1 `PENDING` — the bounded wait for a first closed forward trade

Status: implemented 2026-12-08. Design and rejected alternatives:
[`adr/0001-zero-closed-forward-trades.md`](adr/0001-zero-closed-forward-trades.md).

## What the state means

The forward gate (`check_T1` in `tools/verify_action_plan.py`) passes only when the progress
artifact is fresh **and** at least one forward trade has closed. For months the second half was
false on a *working* pipeline, and `FAIL` was the only way to say so, which made "nothing has
closed yet" indistinguishable from "the shop is broken".

`PENDING` names the first case without changing the predicate:

| State | Meaning | Blocks the stamp? | `--strict` exit |
|---|---|---|---|
| `PASS` | `fresh and closed > 0` | no | 0 |
| `FAIL` | predicate false **and** evidence exists to judge it | yes | 1 |
| `PENDING` | predicate false **only** because nothing has closed yet | **yes** | 3 |

`--strict` returns 1 when any check FAILs and 3 only when PENDING is the sole non-pass, so a
defect always outranks a wait and a wait never returns 0.

## When it is emitted

All five must hold; anything else is `FAIL`:

1. `docs/forward_progress.json` is inside its 24 h freshness window;
2. `closed_tests == 0`;
3. `docs/prereg_forward_audit.json` reports at least one runnable registry row;
4. at least one **open position** exists with a parseable `entry_ts` — the clock starts when a
   position exists, because before that nothing could close. A row that never opened (KYT-05,
   registered 2026-06-19, no position) cannot grant the whole gate a wait;
5. `days_elapsed <= T1_DEADLINE_DAYS` (45).

Past the deadline the same check returns `FAIL` with `reason=no_close_within_deadline`, so
"waiting" cannot become permanent.

## The evidence line

```
PENDING fresh=True closed_tests=0 closes_required=1 opened_at=2026-12-04 deadline_days=45
days_elapsed=4; registry runnable=8/9 blocked=1; reason=no_closed_forward_trades
```

`closes_required` is 1 on purpose: the claim under test is "this pipeline can produce a resolved
forward trade at all". Statistical adequacy belongs to T3/T5 and the DSR/PBO stamps.

## Where it is visible

- `docs/action_status.json` → `checks[T1].state = "PENDING"`, and `summary.pending` counts it.
- `docs/gate_stamp.json` → still `BLOCKED`, with `blocking` containing `T1` and a reason reading
  `P0 T1 is PENDING: ...` (not `is FAIL`).
- `docs/readiness.html` → the scorecard's row 1 badge stays **FAIL** (a wait is not a pass, and
  the page's cross-page contract polices PASS/FAIL/NOT WIRED); the state, its `opened_at` and its
  deadline are printed verbatim in the `T1 state` cell and in row 1's evidence.
- `tools/gen_readiness.py` aborts if a `PENDING` T1 carries no `opened_at` / `days_elapsed` /
  `deadline_days`, or if `gate_stamp` is not blocking T1: an unbounded wait, or one that stopped
  blocking, would render as progress.

## Reproducing the state locally

```
python tools/verify_action_plan.py            # prints T1 PENDING and writes action_status.json
python tools/verify_action_plan.py --strict   # exit 3 while nothing has closed
python tools/gate_render.py --stamp           # BLOCKED, reason "P0 T1 is PENDING: ..."
python tools/gen_readiness.py                 # page shows the state and the deadline
python tools/verify_readiness.py              # RD-1..RD-4 still pass with a PENDING source
```

Regression coverage: `tests/test_gate_render.py` ("P0 PENDING still blocks exits 1").
