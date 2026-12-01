# GitHub Actions state + dormancy audit — 2026-12-01

Scope: authenticated Actions page filtered to `action_required`, `cancelled`, `failure`, `queued`, `skipped`, `stale`, `timed_out`, `waiting`, `neutral`; first two result pages (50 runs, 17 distinct workflow/state pairs) plus a 400-file dormancy crawl of `main`.

The filtered query reports **2,500+** matching runs. DB Freshness Guardian accounts for most of them; the distinct workflows below are the useful set.

## Dormancy: 400 files, 333 scheduled, 85 quiet

Only **two** schedule-backed workflows are stale enough to investigate:

| Workflow | Schedule | Last run | Age | State |
|---|---|---|---|---|
| AI Tournament Pipeline — Daily Picks + DB Ingest | daily `33 12 * * *` | 2026-06-04T13:12Z | 179.8 d | **disabled**; job also gated on `vars.AI_TOURNAMENT_PIPELINE_ENABLED == 'true'` |
| Real-Time Battle Test — Eliminate Losers, Optimize Winners | hourly `44 * * * *` | 2026-06-13T01:39Z | 171.3 d | **disabled**; header says the workflow was disabled on 2026-06-13 |

Neither is an active-but-silent job. Both were intentionally stopped; the YAML still carries the old schedule, which is why a naive “has a cron” scan flags them.

**Three workflows have never run.** All are active, but none is a scheduled job:

| Workflow | Type | Why never run |
|---|---|---|
| `_dynamic-runner-template.yml` | `workflow_call` reusable template | expected; called by other workflows |
| `gha-scan-job.yml` | `workflow_call` reusable scan | expected; called by other workflows |
| `resolver-step7-apply.yml` | `workflow_dispatch` only | manual APPLY workflow with a typed confirm gate; never applied |

The other 83 dormant files are manual, one-off, or monthly workflows whose last run is not beyond their cadence (e.g. `backup-verify.yml` monthly, last 120 h). No **active, scheduled** workflow was found with a stale last run.

## Non-success state matrix (first 50 matched runs)

| Workflow | State | Evidence / verdict |
|---|---|---|
| DB Freshness Guardian | failed | genuine staleness: `resolver_outputs` 2,208 min; `backtests` 289,008 min (~200 d) |
| forward observations ingest | failed | 6/6 recent runs fail, exit 1; no annotation detail in run page |
| Ops - sharded audit (self-hosted) | failed | arm(2) lost runner communication; arm(1) exceeded 25m; load-related |
| Gate Config Emit | failed | `push failed after 5 attempts`; push/auth path |
| Sign-Coherence Gate | failed | 1 sign-flip > 0 baseline; gate working as designed, data has one offender |
| Deploy Rise of the Claw Dashboard | cancelled + failed | higher-priority `github-pages` request; one run also had no `github-pages` artifact |
| pages build and deployment | failed | deployment rejected: another Pages deployment in progress |
| Discord Bot Persistent | cancelled | higher-priority `discord-bot` request; expected concurrency |
| Refresh Movies Databases | failed | exit 1; no annotation detail |
| DB Sync: findtorontoevents.ca ↔ torontoevent.net | failed | exit 1; no annotation detail |
| Deploy MOVIESHOWS2 + MOVIESHOWS3 | failed | bot protection blocked rating-schema verification; files uploaded and size-verified |
| ALPHA ENGINE - Live Autonomous Scanner | cancelled | long-running scan, cancellation |
| Claude's Test - Portfolio Manager | failed | `dashboard_payload.json` fetch failed |
| PR-branch checks (`#1242`, ledger rebuild, torontoevent deploy) | cancelled | cancelled PR-branch runs, not `main` health |

No `action_required`, `queued`, `skipped`, `stale`, `timed_out`, `waiting`, or `neutral` pair appeared in the captured 50 runs. Absence in two pages is not proof those states are gone repo-wide.

## Page 5 — historical cancellations, not current breakage

The repeated cancellations on page 5 are superseded or branch-local:

| Workflow | Page-5 example | Latest run | Verdict |
|---|---|---|---|
| realtime-challenge | #194 cancelled, 2026-11-24 | `46607451084` in progress; previous completed run success | historical concurrency cancel; not broken |
| DNA Strategy Pipeline | #1120 cancelled, 2026-11-24 | `46577268332` success, 2026-12-01 04:39Z | superseded; not broken |
| Pine Script Generator | #2331 cancelled, 2026-11-24 | `45908966530` success, 2026-11-26 | superseded; not broken |
| Kalshi snapshot | #26 cancelled, 2026-11-24 | `46593283741` success, 2026-12-01 06:48Z | superseded; not broken |
| ALPHA ENGINE FAST | #6685 cancelled, 2026-11-24 | `46606714344` pending; previous `46598456119` success | current run in flight; not broken |
| Validation Gates (P0.0h) | branch `coverage-and-verdict-tooling-2026-11-24` failed | latest `46598532993` success on `ingest-50webs-reland` | branch-local history; not `main` |
| Sign-Coherence Gate | #178 failed, 2026-11-24 | `46578166289` failure, 2026-12-01 04:46Z | **current failure**; 1 sign flip vs 0 baseline |

The page-5 lesson is the same as the dormancy lesson: a cancelled historical run is not an active defect. The active signal is the latest run of each workflow, plus the error annotation.


## Open PRs

| PR | State | Mergeability | Action |
|---|---|---|---|
| #1251 QA methodology + symbol audit | open, checks in progress | MERGEABLE / UNSTABLE | wait for test (3.11)/(3.12); do not merge yet |
| #1244 doc 23 tally correction | open | CLEAN | safe docs fix; merge after API quota resets |
| #1240 ingest guards + label repair | open, all checks success | CLEAN | substantial (33 files); review then merge |
| #1195 CI push hardening | open | CONFLICTING / DIRTY | needs rebase; exactly targets Gate Config `push failed` |
| #1181 pandas ABI fix | open, all checks success | CLEAN | safe dependency fix; merge |

## Open issues

- **#1146** — auto-updated GitHub Actions failure digest. It is a tracker, not a separate bug; the entries above are the current signal.
- **#1167** — monthly secret-rotation reminder. Not a code fix; requires operator rotation of DB/API secrets.

## Fix order

1. `forward observations ingest` — get the raw log; 6/6 failure is the clearest active breakage.
2. `DB Freshness Guardian` — the backtests table is 200 days stale; separate the permanently-red check from genuine resolver staleness before treating it as a code bug.
3. `Gate Config Emit` — apply the push-hardening change from #1195 after rebasing.
4. `Sign-Coherence Gate` — identify the one flipped source; do not lower the baseline.
5. `Ops sharded audit` — rerun after the host load from `agy`/scans is reduced; the runner lost communication under 129 load.
6. Merge #1244 and #1181 once REST quota resets; then review #1240.
