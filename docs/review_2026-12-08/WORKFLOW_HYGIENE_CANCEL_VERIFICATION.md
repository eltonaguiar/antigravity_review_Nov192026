# workflow-hygiene: the cancel-in-progress fix was not on main - now it is, and the 06:17 run is green

Card `t_6d8cd6c1` asked whether the `workflow-hygiene.yml` concurrency fix holds: does the
next `schedule` run (cron `17 6 * * *`) complete without being cancelled by a push?
Artifact: `docs/review_2026-12-08/workflow_hygiene_cancel_verification.json`.

## The premise had to be fixed first

At 05:20Z `origin/main` read **`cancel-in-progress: true`**. The "fix" existed only as an
**uncommitted working-tree edit** in the local clone (branch
`kanban/t_857bb5cc-duplicate-guards`, file modified, not staged). Proof it was never landed:

```
git log --all -S "cancel-in-progress: false" -- .github/workflows/workflow-hygiene.yml
# (no output)
```

So there was nothing on `main` to hold. The next scheduled run would have been cancellable
by any push touching one of the gate's own paths.

Why `true` was wrong even though the file's comment argued otherwise: the group is keyed on
`github.ref`, which separates a PR run (`refs/pull/N/merge`) from a push - the race the
comment describes. It does **not** separate a push from the **scheduled** run: both resolve
to `refs/heads/main`.

## Landed

PR **#33**, merged 2026-12-08T05:28:45Z, squash `b2892e0`, checks `gates` SUCCESS and
`hygiene` SUCCESS. One file, +4/-1: `true` -> `false` plus a comment naming the reason so a
later sweep does not revert it.

## Verification

| check | evidence |
|---|---|
| post-merge push run | #4 `47994570842`, event `push` (runs `--strict-baseline`), **success** 2m21s, head `b2892e0` |
| scheduled run | #5 `48002471713`, event `schedule`, created **06:28:09Z** (cron 06:17Z + 11m09s scheduler lag), **success** in **55 s**, no cancellation, head `b00a8af` (main had moved; the file there still read `false`) |
| cancellation experiment | #6 `48003855092` (06:38:12Z) and #7 `48003892745` (06:38:29Z, **17 s later**), both `workflow_dispatch` on `main`: #6 `in_progress` while #7 sat `pending`; #6 completed **success** after 90 s, then #7 ran and completed **success** after 121 s. **Zero cancellations.** |

The experiment is the load-bearing one: `schedule` alone can only be cancelled by another run
entering the group while it is in flight, and concurrency membership is (workflow, group
string) - event type is not part of it. Two dispatches on `main` exercise the identical key
a push would. Under the old `true`, #7 would have killed #6 - the same shape that marked
`etf-agent` run 138 cancelled seven seconds after its job had succeeded.

## Residual, honestly

* **One pending run per group.** A third arrival while one run is in progress and another is
  pending cancels the *pending* one. At 55-121 s per run that needs two arrivals inside
  ~2 min. Two runs' worth of window, not zero.
* **Narrow trigger.** The `push` trigger is path-filtered to the gate's own five paths, so
  ordinary docs/data pushes never enter the group. Observed while this was measured: `main`
  moved at 06:25:42Z and 06:40:49Z with no `workflow-hygiene` run created.
* **Scheduler lag.** The 06:17Z cron started 11 min late. That is GitHub's scheduler, not
  this workflow, and does not interact with the group.

## Method note

Verify a workflow fix against **`origin/main` content**. A local `git diff` that shows the
change plus a `git log --all -S <change>` that finds no commit means the fix was never
landed - which is exactly what happened here.
