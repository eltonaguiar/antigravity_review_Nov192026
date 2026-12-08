# The registry fast path is now measurable

*2026-12-08. Card `t_988ae27b`. Machine-readable evidence:
`docs/review_2026-12-08/registry_fastpath_observability.json`.*

## ELI5

Two things repair the registry mirror: a doorbell (`repository_dispatch` from the
FTE repo, seconds) and a night watchman (`schedule`, every six hours).

Adding the doorbell made the house *less* safe to monitor, not more: when the
doorbell's battery dies, the watchman still fixes everything, so every light in
the house says "fine". Before the doorbell existed, a broken mirror turned a gate
red and somebody looked. After it, a broken doorbell looks exactly like a quiet
day.

So the job now says three things it never said:

1. **Which path did this sync** - per run, and as a rolling 7-day count of
   dispatch vs schedule vs manual, with the FTE registry changes in the same
   window. One number answers the real question: *did every registry change get
   a doorbell?*
2. **A page when the doorbell did not ring** - a sticky issue, opened when the
   registry moved and no dispatch followed, or when a dispatch run failed, and
   closed by itself when a dispatch works again. It runs on a clock (hourly), not
   only when a sync happens to happen.
3. **A loud failure if the two repos stop agreeing** - a `repository_dispatch`
   without `client_payload.source_commit` fails the run before the mirror is
   written. That field was printed, never checked; a rename on either side left
   everything green and the mirror repairing anyway.

## How to read the signals

| signal | where | what it means |
| --- | --- | --- |
| `verdict: dispatch_live` | run summary, `diag/registry_sync_provenance.json` | a dispatch-sourced sync exists in the window |
| `verdict: dispatch_absent` | same | the registry moved and nothing dispatch-sourced followed: green gates, dead fast path |
| `verdict: provenance_unavailable` | same | the API did not answer; unknown is not healthy, and it does not page (an outage must not page a human or close a page it cannot disprove) |
| `state: dispatch_failed` | `diag/registry_fastpath_watchdog.json` + the sticky issue | the newest completed dispatch run failed, the sender's newest run failed, or this run's own contract assertion failed |
| `[fast-path]` issue open | issues | the page. It closes itself on the next successful dispatch-sourced sync |
| `[security] fast-path credential rotation due` | FTE repo issues | `GH_PAT` is inside its warning window in `docs/secret_rotation_registry.json` |

## Measured, on the real workflows

| step | run | result |
| --- | --- | --- |
| deliberate broken dispatch (no `client_payload`) | [48073291570](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48073291570) | run failed at the contract assertion; issue #42 opened 24 s later |
| recovery dispatch (correct payload) | [48073808793](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48073808793) | green; provenance `dispatch_live`; artifact carries `source_commit`; issue #42 closed |
| hourly watchdog replayed at 06:00Z, before the sender existed | [48074385720](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48074385720) | `dispatch_absent` - registry moved 05:11, no dispatch after it, every gate green - issue #45 opened |
| hourly watchdog, live | [48074549495](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/48074549495) | green; issue #45 closed |
| daily rotation check (FTE repo) | [48074735297](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48074735297) | `GH_PAT` / owner `eltonaguiar` / expiry `2027-01-04` / 27 days left / ok |

## What the proof exposed (and what changed because of it)

The first broken-dispatch run still reported `dispatch_live`, because the
watchdog lives inside the very run it was judging and a run in flight reports
`conclusion: null`. The recovery run then failed for the mirror-image reason: the
newest *completed* dispatch was the broken one from a minute earlier, so the page
could not be cleared by the run that cleared the condition. And `--as-of`
filtered its window from the left only, so a replay could read a dispatch that
had not happened yet and call the fast path healthy 39 minutes before the sender
existed.

All three are fixed (commits `af22304`, `4af0220`, `4d11655`) and pinned by
tests, which is why the table above has four rows instead of one.

## Deliberately unchanged

- The 6-hourly net stays. It is the correct fallback; the defect was that it
  concealed the fast path, not that it exists.
- The sender does not retry 4xx harder. A revoked PAT does not fix itself and a
  retry storm hides the cause.
