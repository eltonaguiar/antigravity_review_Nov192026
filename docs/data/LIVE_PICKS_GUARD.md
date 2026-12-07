# Live picks: the non-clobber guard

`docs/data/live_picks_tracker.json` is written by another seat that refreshes **marks but
not structure**. The correction ships as the derived, read-only view
`docs/data/live_picks_effective.json`. The guard in `tools/check_picks_guard.py` makes both
halves of that contract enforceable; `.github/workflows/picks-guard.yml` runs it on every
change to either data file or to the picks tooling.

## What it asserts

| group | assertion |
|---|---|
| **read-only** | SHA-256 of the live tracker before and after the derivation pipeline (in-process and via `tools/build_live_picks_effective.py`). One byte of movement fails the run. The builder also re-checks the hash immediately before its atomic replace and aborts rather than publish a torn view. |
| **regenerable** | the artifact reproduces field-for-field from its source (pinned snapshot `a892cac` or the live file); `source_as_of` is present and matches the marks it claims; `generated >= source_as_of`. |
| **staleness** | the artifact's `source_as_of` is compared with the live file's `as_of_utc`. Beyond 12h (`--max-staleness-hours`), or any lag under `--strict-staleness`, the run fails and prints the refresh command. Inside the window it is a WARN with the age - never silently rendered as current. |
| **structure** | the live file's structural fingerprint (leg identities + exclusion set) must equal the pinned one. A marks-only writer that adds/removes/re-labels legs fails with the diff named (`S0`). |
| **invariants** | 12 rows - 1 USD-basket row = 11 legs; 9 instruments; SPY is 1 instrument with 3 legs and 27.273% weight; 6 of 11 legs EXIT on a named daily close; `action == EXIT iff close <= stop`; brackets equal entry-2*atr / entry+3*atr; unique leg ids; weights sum to 100. |
| **artifact** | 11 positions, 9 instruments, SPY 1x3; mean -2.972, 6 EXIT, excess -7.207, survivors 5, post-exit -0.913, realised -4.689 (pinned scope) or the live derivation's own values (live scope); the artifact must match one of the two, never "neither". |

Structural invariants hold for any refresh. Mark-dependent values are asserted only against
the pinned snapshot; the guard detects whether the artifact is a view of `a892cac` or of the
current live file by matching marks, so a legitimate refresh does not need a code edit.

## Commands

```bash
python tools/check_picks_guard.py                  # the guard (CI entry point)
python tools/check_picks_guard.py --selftest       # negative controls: mutate scratch copies
python tools/check_picks_guard.py --strict-staleness
python tools/check_picks_guard.py --root <copy>    # run against a scratch tree
python tools/build_live_picks_effective.py --source live   # refresh the view from live marks
python tools/build_live_picks_effective.py --check         # is the view current?
python tests/test_live_picks_guard.py              # acceptance tests (standalone runner)
```

Exit codes: `0` pass, `1` a check failed, `2` an input is unreadable, `3` the selftest or a
builder run was torn (the live file moved mid-run).

## When it fails

* **`G3 ... THE DERIVED PIPELINE MUTATED THE LIVE FILE`** - a tool under test wrote to the
  live tracker. Fix the writer; do not relax the guard.
* **`A15 ... STALE`** - the marks moved on. Run
  `python tools/build_live_picks_effective.py --source live` and commit the result with the
  live file.
* **`S0 ... live structure moved`** - the live file's leg set or exclusion set changed. If
  it is intended (a new pick was added by the owning seat), update `STRUCT` in
  `tools/check_picks_guard.py` in the **same reviewed commit**; otherwise find the writer
  that re-shaped the book.
* **`A5 ... view of nothing`** - the artifact was re-measured against neither source.
  Rebuild it.

## Acceptance evidence (2026-12-07)

`python tools/check_picks_guard.py` -> `OK - live file untouched, artifact current/regenerable,
invariants hold` (live sha256 unchanged across the run). `--selftest` -> all 8 controls `ok`:
clean input passes, a 12-position live file fails, a 3-SPY-instrument live file fails, a
hand-reverted artifact fails, a stale `source_as_of` fails, a pipeline that appends one byte
to the live file fails, and the restored input passes again. `python
tests/test_live_picks_guard.py` -> 15/15 pass.
