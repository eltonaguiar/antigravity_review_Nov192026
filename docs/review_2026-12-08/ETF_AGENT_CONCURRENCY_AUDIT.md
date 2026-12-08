# etf-agent concurrency audit: `cancel-in-progress: false`, not a wider group

Measured 2026-12-08 against `eltonaguiar/findtorontoevents_antigravity.ca`
(`etf-agent.yml`, 40 runs listed, last **30** used as the window: runs 118-148,
2026-11-04T14:36Z -> 2026-12-08T05:15Z). Artifact:
`docs/review_2026-12-08/etf_agent_concurrency_audit.json`.

**Verdict:** `cancel-in-progress: false`. A wider group is the wrong lever and
would introduce a write race. The flip is already on main (commit `69e17892`,
2026-12-08T05:15:17Z, card `t_cf66727b`); this audit re-derived the numbers from
the Actions API and verified the main file rather than trusting the card.

## The counting correction

The card's "2 cancels in 30, 1 failure, 124.8 min max **per
writer_cancel_evidence.json**" cites the wrong file. `writer_cancel_evidence.json`
contains **zero** etf-agent rows - it covers only `branch-large-file-dup-guard.yml`
(1,011 runs, 40 inspected). The 2/30 figure is quoted second-hand in
`writer_queue_capability_vs_materiality.json` as a peer's 690-run sample of 23
constant-group writers. Independent recount:

| metric | measured |
|---|---|
| window | runs 118-148, 30 runs, 2026-11-04 -> 2026-12-08 |
| events | 24 `schedule`, 6 `workflow_dispatch`, **0 `push`** |
| conclusions | **27 success, 2 cancelled, 1 failure** (cancel rate 6.7 %) |
| schedule duration | 1.0-2.5 min, median 1.2 min (n=24) |
| longest | run 137, 124.8 min - **queue time, not work** |

## Anatomy of the two cancels

**Run 137** (`45767575391`, dispatch on `verify/self-hosted-routing`, a branch that
has since been deleted) queued **116.7 min** waiting for a self-hosted runner that
this repository does not run: the job's labels were `self-hosted, wsl-desktop` and
its runner was `desktop-081g9oh-wsl-1`, while the repo's runners are
`gx10-arm64-linux{,-2,-3}`. The 124.8 min is 116.7 min of queue + 8.1 min of work.
It was cancelled when the next dispatch entered the constant group. A stale branch
copy pinned that label - main resolves `runs-on` to `ubuntu-latest` because
`ACTIONS_RUNNER_LABEL` is not a repository variable (checked today).

**Run 138** (`45783047929`, dispatch on **main**) is the material defect. Its only
job started 08:25:54 and **completed success at 08:26:47**, but run 139 (created
08:26:46) entered the same literal group `etf-agent` and the run was marked
**cancelled at 08:26:54 - seven seconds after its work succeeded**. A green run is
reported as neither green nor red.

The **failure** is not a concurrency artifact: run 136 failed in `Run ETF scanner`
on the same throwaway branch 27 min before the first cancel; `Commit results` was
skipped. No main-branch failure in the window.

## Why not widen the group

`group: etf-agent-${{ github.ref }}` would have separated run 137, but runs 138 and
139 were **both on main** - same ref, same group. Widening by ref does not stop the
post-completion cancel. Widening by anything unique per run (`run_id`, `sha`) drops
serialization entirely, and two concurrent writers would then both
`git add non_crypto_agent/data/etf_picks.json` / commit / push (main L173-L178):
a visible cancellation becomes a silent non-fast-forward or lost update on the file
the non-crypto agent's ETF row reads.

`false` keeps the serialization and removes the cancellation, for a weekday cron
that runs 1.2 min on `ubuntu-latest`.

## Post-fix state

| check | result |
|---|---|
| main reads | `group: etf-agent`, `cancel-in-progress: false`, plus the comment naming the commit step (read via contents API, not the local clone) |
| post-change run | 148 (`47992863380`), dispatch, created 21 s after the flip, **success** in 1.4 min |
| the run wrote | commit `fa6fde1c`, `non_crypto_agent/data/etf_picks.json`, +4/-119 |
| next observation | cron `22 14 * * 1-5` -> 2026-12-08T14:22Z |

## Residual hazard after `false`

A run that enters the group and never starts now **holds** the queue instead of
being replaced. On main that is bounded (ubuntu-latest, short job); note that
`timeout-minutes: 15` bounds execution, **not** queue time. The class to retire is
stale branch copies that pin labels or triggers main does not use - the same class
as the 10 `rescue/buffy` carriers in `writer_cancel_evidence.json` and card
`t_4a2ccabb`. The `verify/self-hosted-routing` branch is already gone. No queue
reaper is needed for this workflow (the reaper card `t_2072baf6` stays separate).

## Explicit non-actions

No edit to the other 21 constant-group writers (0 cancels in 30 each), no group
rename, no reaper, and no new manual dispatch just to "verify" - the sibling card's
run 148 is the verification, and another dispatch would only add a write.
