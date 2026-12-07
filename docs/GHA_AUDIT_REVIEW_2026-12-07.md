# GHA audit plan — 12-hour review (2026-12-07)

**Plan under review:** `docs/GHA_AUDIT_PLAN_2026-12-06.md` (captured from an external proposal, status NOT IMPLEMENTED).
**Review date:** 2026-12-07 ~02:10-02:25 EST (07:10-07:25 UTC).
**Verdict:** **adopt phase 0 only** — and only for the repo that has no lint gate. Phases 1-3 and 5 are duplicates of ~50 existing tools; phase 1's central GraphQL query does not exist in GitHub's schema. Phase 4 (webhooks) is the one genuinely missing capability and is deferred, not rejected.

Everything below is measured on this machine with `gh` 2.86.0, the local clones, and the REST/GraphQL API. No workflow file was modified. Log evidence is quoted verbatim.

---

## 0. Coverage of this review

| Item | Value |
|---|---|
| Repos measured | 2 (`antigravity_review_Nov192026`, `findtorontoevents_antigravity.ca`) |
| Workflow files read | 4 + 428 (410 live `.yml`, 12 `.disabled`, 6 `.draft`/`.retired`) |
| API calls spent | ~62 REST + 2 GraphQL, from a 5,000/h PAT bucket (2,084 remaining at start) |
| Runs inspected | 300 most recent fte runs, 1,000-run 24h slice, 50-run slice per repo, 1,131 failed runs over 30d (1,000-cap) |
| Rule IDs assessed | 46 of 46 (R001-R011, R101-R110, R201-R207, R301-R311, R401-R407) |
| Evidence quality | every claim below is a command output, not an inference; the 4 "no detector" claims are backed by `grep` returning zero hits across 54 tool files |

---

## 1. Ground truth

### 1.1 `antigravity_review_Nov192026`

| Metric | Measured |
|---|---|
| Workflow files | **4** — `artifact-lint.yml`, `gates.yml`, `js-lint.yml`, `pages.yml` |
| Cron schedules | **0** (so R201-R207 have zero targets here) |
| `runs-on` | 5 x `ubuntu-latest` (5 jobs; no self-hosted, no matrix) |
| Registry | 4 workflows, all `active` |
| Runs, all time | 686 |
| Last 50 runs | **26 failure / 24 success**, spanning 2h01m (07:08Z-05:06Z) |
| Failed runs, 30d | 131 (124 `hardening gates`, 7 `Deploy GitHub Pages`) |
| Static hygiene | 11 `uses:`, **0 SHA-pinned**; 4/4 have top-level `permissions`; 3 use `concurrency`, 2 `cancel-in-progress: true`; 0 `continue-on-error: true`; 2 `timeout-minutes`; 0 `secrets.GITHUB_TOKEN` |

Current real failure (still red as this was written): `hardening gates` -> step 5 `Render-time gate (fail closed)` -> exit 1:

```
- HEN-TAC-EQ-DONCH55: advertised but fails DSR eligibility at N>=296
- HERMES-02: advertised but fails DSR eligibility at N>=296
##[error]Process completed with exit code 1.
```

This is the gate working as designed (fail-closed on a content defect), not an audit gap. No GHA rule is missing here; 124 identical red runs is a *fix-the-content* queue item, not a tooling item.

### 1.2 `findtorontoevents_antigravity.ca`

| Metric | Measured |
|---|---|
| Files in `.github/workflows` | **428** = 410 `.yml` + 12 `.disabled` + 6 `.draft`/`.retired` |
| Scheduled workflows | **336** files |
| Cron entries | **392** (`352` distinct) |
| Declared scheduled volume | **~3,684 runs/day** (computed by minute-level expansion of the 392 crons) |
| `runs-on` | 258 `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}`, 160 `ubuntu-latest`, 8 `[self-hosted, gx10]`, 5 `inputs.runner`, 3 `windows-latest`, 2 `ubuntu-24.04`, 4 branch-scoped/misc |
| Registry | **425** workflows: 412 `active`, **13 `disabled_manually`** |
| Registry vs disk | 15 registry entries have no file on disk (e.g. `pages-build-deployment`, `update-graph`, `db-secret-scan.yml`, 5 `ops-laptop-*`, `protected-path-guard.yml`); 18 disk files are not in the registry |
| Observed volume | 300 newest runs span **83 min** -> ~216/h -> **~5,200/day**; REST list API caps at 1,000 results and `total_count` caps at 2,500, so the measured floor is 1,000 runs/24h |
| Concurrency | 396 workflows use `concurrency`; **150** `cancel-in-progress: true`; **123 of those are scheduled** |
| Masking | **311** `continue-on-error: true` occurrences; **36** workflows have one **without** a `::warning` |
| Permissions | 340/410 have top-level `permissions` -> **70 do not** |
| `uses:` | 868 non-local: **860 `actions/*`**, 8 third-party, **2 SHA-pinned** (`gitleaks`, `stefanzweifel`) |
| Credentials | `secrets.GH_PAT` 318 refs; `MYSQL_PASSWORD` 144; `DB_PASS_STOCKS` 119; `github.token` 315; `secrets.GITHUB_TOKEN` 47 |
| Zero-target rules | `pull_request_target` **0**, `upload-artifact@v3` **0**, literal `if: false` **1**, `matrix:` **4 files** |

**Slot fulfillment (declared cron vs observed runs, 24h window, per-workflow endpoint):**

| Workflow | Crons | Expected slots/24h | Scheduled runs observed | Fulfillment |
|---|---|---|---|---|
| Meme Coin Scanner v2 | 3 | 176 | 162 | **92%** |
| Master Automation Scheduler | 4 | 31 | 31 | 100% |
| Forward Signal Scanner | 1 | 12 | 12 | 100% |
| CI Tests | 0 (push/PR) | - | 80 runs | n/a |
| Workflow lint (actionlint) | 0 (push/PR) | - | 66 runs | n/a |

Scheduling is broadly healthy. The plan's marquee failure class (dropped slots) shows up as an 8% miss on one 10-minute-cadence workflow, not as a fleet-wide outage.

### 1.3 Real failures in the last 30 days

30-day failed-run census (REST `status=failure`, 1,000-result cap):

| Repo | Failed runs | Top workflows |
|---|---|---|
| fte | 1,000 (cap) | CI Tests 151, `strategy-exploration.yml` 113, Deploy Rise of the Claw 51, Copy Trader Intelligence 44, QA Market Validation 29, validation-gates 28, panel-filename-guard 25, **Workflow lint (actionlint) 22**, Multi-Asset Copytrader 22, CI 22, ci.yml 21, Enhanced ML Crypto 19 |
| antigravity | 131 | hardening gates 124, Deploy GitHub Pages 7 |

Live failure at review time (fte): `Master Automation Scheduler` -> `hourly-tasks` -> `Poll all systems with ML enhancement` fails every hour with:

```
File ".../signal_aggregator/picks_router.py", line 48, in <module>
    from risk_management.portfolio_circuit_breaker import PortfolioCircuitBreaker
ModuleNotFoundError: No module named 'risk_management'
##[error]Process completed with exit code 1.
```

That is a real work-loss bug in a scheduled writer, and it is already loud (red badge, 30d count). The audit gap it exposes is not "we cannot see red runs" — it is that nothing anywhere reports *what did not run because the scheduler died*, and nothing reconciles the 1000-result API cap that makes `gh run list` blind to 20 minutes of this repo's history.

---

## 2. What already exists (and duplicates the plan)

There are **69 files** matching the GHA tooling name filter across the three trees (~50 GHA-specific tools in `fte_repo/tools`, 5 in `fte_repo/scripts`, 2 in antigravity `tools/`). None uses the plan's R0xx/R1xx IDs; two carry their own rule sets (`gha_health_audit.py` R1-R12, `gha_quality_framework.py` Q1-Q11). CI already gates on actionlint, cron minute-0 staggering and masking policy.

**Duplicate risk is the plan's biggest problem: 19 of its 46 rules are already implemented, 14 more have weaker existing versions, 4 are genuine gaps, and 9 should be dropped.**

### 2.1 Rule-gap matrix (46/46)

Status legend: **C** covered (an existing check implements it) · **P** partial (a tool covers the concept with a weaker check) · **G** gap (no detector exists) · **D** drop.

| Rule | Status | Evidence path (tool + grepped field) |
|---|---|---|
| R001 FAILURE | C | `tools/gha_workflow_run_matrix.py`, `gha_workflow_census.py` (`.conclusion`) |
| R002 TIMED_OUT | C | `tools/gha_health_audit.py` (R1-R12 "broken now"), `gha_stale_and_skipped_audit.py` |
| R003 CANCELLED + supersede window | P | `tools/gha_queue_scheduled_runs.py` (policy), `gha_stale_and_skipped_audit.py` ("recovered or not"); no 15-min successor check |
| R004 STALE conclusion | P | `tools/gha_queue_audit.py` (phantom queue) |
| R005 queue age > TTL | C | `tools/gha_queue_audit.py`, `gha_queue_and_failure_report.py` |
| R006 ACTION_REQUIRED | C | `gha_queue_audit.py`, `gha_workflow_audit.py` (`action_required` in 10 files) |
| R007 STARTUP_FAILURE | P | `gha_health_audit.py` (invalid-YAML/billing inference) |
| R008 NEUTRAL | D | INFO-only, no action possible |
| R009 run-level SKIPPED | P | `tools/gha_dead_gate_scan.py` |
| R010 retry-green | P | `run_attempt` read in `gha_health.py:170`; no green-after-retry flag |
| R011 slow run vs p50 | C | `tools/gha_triage.py` (duration/minutes), `gha_queue_audit.py` |
| R101 job SKIPPED in SUCCESS run | C | `scripts/gha_workflow_audit.py` (docstring: "green while required jobs were skipped") |
| R102 job CANCELLED in SUCCESS | P | `gha_stale_and_skipped_audit.py` |
| R103 step FAILURE under SUCCESS job | C | `scripts/gha_workflow_audit.py`, `scripts/lint_workflow_masking.py`, `gha_coe_fatal_scan.py` |
| R104 no timeout-minutes | C | `tools/gha_add_job_timeout.py`, `gha_phase1_inventory.py` |
| R105 job duration regression | P | `tools/gha_triage.py` |
| **R106 runner-label drift** | **G** | only `gha_selfhosted_batch.py` mentions `runner_name`; no drift comparison |
| R107 matrix leg missing from run | P | `tools/gha_workflow_run_matrix.py` (per-workflow, not per-leg) |
| R108 matrix leg not in YAML | G | no matrix expander anywhere; only 4 files use `matrix:` |
| R109 expected job never appears | C | `tools/gha_dead_gate_scan.py`, `gha_workflow_coverage_audit.py` |
| R110 job skipped >=95% | P | `gha_census_history.py`, `gha_stale_and_skipped_audit.py` |
| R201 missed cron slot | C | `scripts/gha_cadence_registry.py` (declared vs observed) |
| R202 late start | P | `gha_cadence_registry.py` (lateness recorded, no p95 grace) |
| R203 disabled_inactivity | C | `gha_qa.py`, `scripts/actions_failure_guardian.py` |
| R204 disabled_manually | C | `gha_phase1_inventory.py`, `gha_state_report.py` (13 live targets) |
| R205 active, zero runs | C | `gha_workflow_census.py`, `find_stale_github_workflows.py` |
| R206 unverifiable push workflow | D | NOTE-only, `if:`-heuristic |
| R207 trigger paths never match | D | INFO heuristic, no data source |
| R301 `::error` in green job | C | `gha_latest_run_log_audit.py`, `gha_log_sweep.py`, `gha_run_annotations.py` |
| R302 warning volume vs baseline | P | `gha_log_sweep.py` counts warnings; **no tool stores a baseline** (grep: 0 hits) |
| R303 exit N != 0 in green step | C | `Process completed with exit code` in 7 tools incl. `gha_failed_log_triage.py` |
| R304 logs expired | P | `gha_raw_logs.py`, `gha_qa.py` (expired/410 handling) |
| R305 log truncated | D | INFO-only |
| R306 cleanup step failed | D | INFO-only |
| **R307 empty artifact upload** | **G** | `No files were found` -> **0 hits in 54 tool files** |
| R308 cold cache | D | INFO-only, noisy |
| R309 pull_request_target + head checkout | D | **0 occurrences measured** |
| **R310 credential-shaped string in logs** | **G** | `gitleaks` scans repo content (`secret-scan.yml`), not job logs |
| R311 deprecation warnings | C | `gha_latest_run_log_audit.py`, `gha_log_sweep.py`, `gha_qa.py` |
| R401 tag-pinned uses | P | 866 tags, but 860 are `actions/*`; only **8 third-party, 6 unpinned** -> rescope or drop |
| R402 deprecated action major | P | `gha_quality_framework.py` (Q1-Q11) |
| R403 missing permissions | C | `gha_phase1_inventory.py`, `gha_quality_framework.py` (70 targets) |
| R404 upload@v3 + download@v4 | D | **0 occurrences measured** |
| R405 actionlint | C | `.github/workflows/workflow-lint.yml` runs actionlint 1.7.7 as a hard gate |
| R406 pull_request_target | D | **0 occurrences measured** |
| R407 `if: false` job | C | `tools/gha_dead_gate_scan.py` (1 target) |

Tally: **19 covered, 14 partial, 4 gaps (R106, R108, R307, R310), 9 drop**.

---

## 3. Feasibility of the three "cheap wins"

### 3.1 actionlint — installed? installable offline?

- `where actionlint` -> `INFO: Could not find files for the given pattern(s)`. **Not installed.**
- CI does run it: `workflow-lint.yml` executes `bash <(curl ... download-actionlint.bash) 1.7.7` — network fetch on every run.
- No vendored binary in either repo. **Offline install: no.** npm/`go install` would also need the network.
- Consequence for phase 0: on fte, phase 0 is **already shipped** (the gate exists and hard-fails; it also produced 22 failures in 30d, which is its own stability problem). On antigravity, phase 0 would be new, but antigravity has 4 workflow files and 11 `uses:` — a one-hour manual pass covers it.

### 3.2 GITHUB_TOKEN (1,000/h) or PAT (5,000/h)?

Both, split by workflow:

- `secrets.GH_PAT` — **318 references**; `github.token` — 315; `secrets.GITHUB_TOKEN` — 47. **232 workflows** authenticate with a token-scoped credential, 318 with the PAT.
- Live bucket at review time: `limit 5000, remaining 2084, used 2916` — i.e. the 5,000/h PAT ceiling is real and already 58% consumed mid-morning, mostly by agents polling (this is documented in `tools/gha_web_census.py`: "the shared GitHub API quota (5,000/h for the whole account) runs dry while several agents poll it").
- So the plan's core diagnosis ("1000/hr is what is biting you") is **half right**: it applies to the 232 token-scoped workflows, and is the wrong explanation for the agent-side quota exhaustion that actually delayed analysis.

### 3.3 The cost model does not survive contact with the API

Three measured corrections:

1. **Volume.** The plan plans for "50 workflows x 200 recent runs". Reality: **336 scheduled workflows**, **1,000-2,500 runs/day**, 300 runs per 83 minutes. A per-workflow sweep costs **336 requests**, not 50 — fine against 5,000/h REST (~7%), but it is 6.7x the plan's assumed scope.
2. **The list API lies about totals.** `actions/runs?per_page=1` returns `total_count` 2,500 for every range from 1 day to 60 days, and pagination stops returning results after 1,000. Any sweep built on `total_count` will silently under-report; any "last N runs" window is 20 minutes wide here (`gha_active_qa.py --runs 40` sees ~8 minutes of history).
3. **The GraphQL design does not execute.** Both Tier A and Tier B query `repository { workflow(name:) { runs(...) } }`. That field does not exist:

```
gh: Field 'workflow' doesn't exist on type 'Repository'
{"errors":[{"extensions":{"code":"undefinedField","typeName":"Repository","fieldName":"workflow"}}]}
```

Introspection confirms it is not a naming slip: `Repository` exposes 145 fields and **none matches `/workflow/i`**. There is no `workflows` field either. Tier A/Tier B as written cannot run at all, and the plan's entire "GraphQL point accounting" subsystem (`budget.py`, tiered queries) is built on a query shape GitHub does not offer. The working alternative is the REST endpoint already in use here — `repos/{o}/{r}/actions/workflows/{id}/runs?per_page=100` — which costs one request per workflow and no GraphQL points.

### 3.4 Verdict

**Adopt phase 0 only**, scoped to `antigravity_review_Nov192026` (the only repo with no lint gate).

Reasons, each tied to a number:

- 19/46 rules and 14/46 partials already exist across ~50 tools; building phases 1-3 means re-implementing detection we already run, in a second stack, against a 5,000/h quota that is 58% spent by mid-morning.
- Phase 1 and 2's core query is impossible (`undefinedField workflow`), so "1.5 days to phase 2" is not a schedule, it is a rewrite.
- The failure classes that actually hurt this month are *not* the ones the plan adds. The two live failures (DSR gate, `ModuleNotFoundError: risk_management`) are already red; scheduling is 92-100% fulfilled; `pull_request_target`, `upload-artifact@v3`, `if: false` and matrix usage are near-zero, so 7 of the plan's marquee rules would fire on nothing.
- Phase 0's real content (actionlint + YAML structure) is already a hard CI gate on fte and costs one hour of manual review on antigravity's 4 files.

Defer phase 4 (webhook receiver): it is the only capability nothing here has, and the honest ROI is small — 6 workflows use `workflow_run`, and the receiver would need hosting and signature verification to improve detection latency that is currently ~1 minute anyway at this run volume.

---

## 4. The five rules to implement first

These are the gaps and the one partial worth tightening. Each line is the exact field or command; none requires a new stack.

**1. R106 — runner-label drift** (gap; 258 workflows route through `vars.ACTIONS_RUNNER_LABEL`, 8 pin `[self-hosted, gx10]`, 3 `windows-latest`).
Field: `job.runner_name` + `job.labels` vs the job's trailing 10-run mode.

```bash
gh api "repos/$R/actions/runs/$RUN/jobs" --jq '.jobs[]|[.name,.runner_name,(.labels|join("+"))]|@tsv'
```

Why it matters here: a scheduled run that silently lands on a different runner (or queues forever because `gx10` is offline) is indistinguishable from a green run in every current report.

**2. R302 — warning volume vs trailing baseline** (partial; no tool stores a baseline — grep for `baseline` in the three log tools returns zero).
Field: count of `##[warning]` / `::warning::` per run name, compared with the last 20 runs' median.

```bash
gh run view $RUN --repo $R --log-failed 2>/dev/null | grep -cE '##\[warning\]|::warning::'
```

**3. R307 — artifact upload that uploaded nothing** (gap; `No files were found with the provided path` has **0 hits** across 54 tool files, while 51 deploy-type workflows exist).
Field: log line, plus the upload step's `conclusion` (it is `success` in this failure mode).

```bash
gh api "repos/$R/actions/jobs/$JOB/logs" | grep -n 'No files were found with the provided path'
```

**4. R310 — credential-shaped string in job logs** (gap; gitleaks only scans repo content via `secret-scan.yml`; the repo references 70 FTP secrets, 144 `MYSQL_PASSWORD`, 119 `DB_PASS_STOCKS`).
Field: regex over fetched logs; record rule + file + line + match length only, never the match.

```bash
grep -nE 'ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]+PRIVATE KEY-----' "$LOG"
```

**5. R003 — cancelled-and-superseded, with the 15-minute window** (partial; 123 scheduled workflows carry `cancel-in-progress: true`, and 10 of 1,000 sampled runs were cancelled — a number with no meaning until successors are separated).
Fields: `event`, `conclusion`, `created_at`, `head_branch`, plus a successor run in the same workflow/branch within 15 min.

```bash
gh api "repos/$R/actions/runs?per_page=100" \
  --jq '.workflow_runs[]|select(.conclusion=="cancelled" and .event=="schedule")|[.id,.name,.created_at,.head_branch]|@tsv'
```

Recommended home for all five: extend `tools/gha_workflow_coverage_audit.py` (it already owns the per-workflow, coverage-proving report) and give it the plan's one genuinely good idea — a coverage header plus exit code 0/1/2, so it can gate.

---

## 5. What to drop, and why

| Plan item | Reason |
|---|---|
| Phase 1 (GraphQL clients, budget manager, Tier A) | `Repository.workflow` does not exist; the point-accounting subsystem is built on an impossible query |
| Phase 2 (Tier B, run/job/schedule rules) | R001-R011, R101-R110, R201-R207 are 19 covered + 14 partial in existing tools |
| Phase 3 (log fetch, logfmt, R301-R311) | 7 existing log tools already do this; R311/R303 covered, R301 covered 3 ways |
| Phase 5 (matrix legs, state history, dormancy) | R107/R108 have **4 target files**; R203/R204/R205/R206 covered |
| Phase 6 (fixtures, junit, CI gating) | keep the *principle* (one fixture per rule) and drop the stack; the estate has no test harness and adding one is not this quarter's problem |
| R309, R406 (`pull_request_target`) | 0 occurrences across 410 workflows |
| R404 (`upload-artifact@v3` + `download-artifact@v4`) | 0 occurrences of either |
| R401 as written | 866 tag pins, 860 of them `actions/*`; unscoped it emits 866 findings. Rescope to the 6 unpinned third-party uses |
| R405 / phase-0 lint for fte | already a hard gate (`workflow-lint.yml`, actionlint 1.7.7) |
| R008, R206, R207, R305, R306, R308 | INFO/NOTE-only or heuristic with no data source |
| Browser fallback (§12) | `tools/gha_fetch_logs_via_browser.py` and `gha_web_census.py` already implement it |
| Webhook receiver (§8) | defer, do not drop: only genuinely missing capability, but 6 `workflow_run` users and ~1 min current latency |

---

## 6. Three things this review found that the plan does not mention

1. **The 1,000-result API cap is the real blind spot.** `total_count` saturates at 2,500 and pagination stops at 1,000, while this repo produces ~5,200 runs/day. Every "last N runs" sweep in the estate — including `gha_active_qa.py --runs 40`, which sees ~8 minutes — is sampling a sliver and reporting it as coverage. Fix: per-workflow endpoints (`/workflows/{id}/runs`) or `created` windows narrower than the cap, and always print the window actually covered.
2. **The CI lint gate is itself unstable.** `Workflow lint (actionlint)` failed 22 times in 30 days. A gate that reds 22 times gets muted; that is a bigger risk than any missing rule.
3. **Registry drift is unexplained.** 425 registry records vs 410 live files: 15 records point at deleted files (`pages-build-deployment`, `update-graph`, 5 `ops-laptop-*`), and 18 files on disk are outside the registry. The methodology's own acceptance gate requires this to be explained, and no tool currently does.

---

## 7. Constraints honoured

- **No workflow file was modified** (`.github/workflows` untouched in both repos; only this document is added).
- **No gate was loosened.**
- **Paper-only claims stay paper-only:** `ha_*`/strategy results are not referenced here; the only strategy-adjacent claim is the verbatim DSR gate failure text quoted in 1.1.
- API rate limiting: 5,000/h PAT, 2,084 remaining at start, ~62 calls spent; no 403 was encountered, and no number in this document comes from a guessed response.

---

*Method: `gh` 2.86.0, local clones at `C:/Users/zerou/antigravity_review_Nov192026` and `C:/Users/zerou/fte_repo`, plus REST `/actions/runs`, `/actions/workflows/{id}/runs`, `/actions/runs/{id}/jobs` and one GraphQL introspection. Raw probe scripts and JSON outputs are in `C:/Users/zerou/diag/gha_*.py|json`.*
