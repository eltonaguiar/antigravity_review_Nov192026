# GitHub Actions audit — implementation plan (captured for 12-hour review)

Captured 2026-12-06 from an external model's proposal. Status: NOT IMPLEMENTED.
Purpose: scheduled review in 12 hours, to decide which phases to adopt for this repo family
(`antigravity_review_Nov192026`, `findtorontoevents_antigravity.ca`) and what to drop.

Review questions for the 12h check:
1. Does the plan's cost model hold for our actual workflow count and run volume?
2. Which rules duplicate what `GHA_ACTIVE_QA_METHODOLOGY.md` / `gha_active_qa.py` already do?
3. Phase 0 claims value with zero API calls (actionlint + YAML rules) — is actionlint available here?
4. Do we run under GITHUB_TOKEN (1000/hr) or a PAT/App (5000/hr)? That decides the budget design.
5. Which 5 rules would have caught our real incidents (cancel-in-progress storms, silent skips, disabled schedules)?

---

No repo inspection on my side yet — no tools have been run in this conversation, so paths and counts below are generic. Two things I'd need to tune it: number of workflows, and whether runs are on GitHub-hosted or self-hosted runners (self-hosted changes the queue-aging thresholds and adds a runner-health dimension).

actions-audit — full implementation plan
1. Stack
Python 3.12. httpx (HTTP/2, connection pooling, redirect-following for log blobs), PyYAML (YAML parse), croniter (cron slot expansion), pydantic (schema validation of GitHub payloads — non-negotiable, these payloads change), typer (CLI), stdlib sqlite3 in WAL mode. Node is a fine alternative if the surrounding tooling is JS, but Python's croniter saves you writing a cron expander.
Why not gh CLI: it wraps REST, one call per concept, and gives you no control over cost accounting. Use it only for interactive spot checks.

2. Layout
code
actions-audit/
  pyproject.toml
  aud/
    __init__.py
    cli.py                  # typer entrypoints
    config.py               # repo list, thresholds, tokens
    store.py                # sqlite schema, migrations, upserts
    budget.py               # token bucket + GraphQL point accounting
    gh/
      rest.py               # REST client, ETag, 429/403 handling
      graphql.py            # tiered queries, cost echo
      logs.py               # per-job log fetch, blob cache
      browser.py            # emergency passive capture only
    static/
      actionlint.py         # subprocess + JSON parse
      workflow_yaml.py      # triggers, matrix expansion, pins
    collect/
      inventory.py          # workflows + state history snapshots
      runs.py               # tier A sweep, tier B deep dive
      ingest_webhook.py     # workflow_run / workflow_job handler
    detect/
      engine.py             # rule registry, dispatch
      rules_run.py
      rules_job.py
      rules_schedule.py
      rules_log.py
      rules_static.py
    parse/
      logfmt.py             # strip timestamps, step split, annotations
    report/
      md.py  json.py  junit.py
    fixtures/               # synthetic runs for the self-test
  tests/
3. Storage schema
sql
CREATE TABLE workflows (
  repo TEXT, name TEXT, path TEXT,
  state TEXT,              -- active | disabled_manually | disabled_inactivity | disabled_fork
  created_at TEXT, updated_at TEXT,
  PRIMARY KEY (repo, name)
);
CREATE TABLE workflow_state_history (       -- for schedule slots that predate a disable
  repo TEXT, name TEXT, state TEXT, observed_at TEXT
);

CREATE TABLE runs (
  id INTEGER PRIMARY KEY, repo TEXT, name TEXT, number INTEGER,
  attempt INTEGER DEFAULT 1, status TEXT, conclusion TEXT,
  event TEXT, branch TEXT, sha TEXT,
  created_at TEXT, run_started_at TEXT, updated_at TEXT,
  url TEXT, is_retest INTEGER DEFAULT 0,     -- set when attempt > 1
  UNIQUE (repo, id)
);

CREATE TABLE jobs (
  id INTEGER PRIMARY KEY, run_id INTEGER,
  name TEXT, status TEXT, conclusion TEXT,
  started_at TEXT, completed_at TEXT,
  runner_name TEXT, runner_group TEXT,
  labels TEXT,                               -- JSON array
  is_matrix_leg INTEGER DEFAULT 0
);

CREATE TABLE steps (
  id INTEGER PRIMARY KEY, job_id INTEGER,
  number INTEGER, name TEXT, status TEXT, conclusion TEXT,
  UNIQUE (job_id, number)
);

CREATE TABLE annotations (
  id INTEGER PRIMARY KEY, run_id INTEGER, job_id INTEGER,
  level TEXT, message TEXT, title TEXT,
  path TEXT, start_line INTEGER,
  source TEXT                                 -- api | log
);

CREATE TABLE expected_slots (                 -- computed, never from the API
  repo TEXT, name TEXT, cron TEXT, slot_ts TEXT,
  matched_run_id INTEGER, lateness_s INTEGER,
  PRIMARY KEY (repo, name, slot_ts)
);

CREATE TABLE logs (
  run_id INTEGER, job_id INTEGER, path TEXT,
  sha256 TEXT, bytes INTEGER, fetched_at TEXT,
  PRIMARY KEY (run_id, job_id)
);
CREATE TABLE log_lines (
  job_id INTEGER, step_number INTEGER, seq INTEGER, ts TEXT, text TEXT
);

CREATE TABLE findings (
  id INTEGER PRIMARY KEY,
  repo TEXT, run_id INTEGER, rule TEXT, severity TEXT,
  subject TEXT,                              -- job/step/workflow identifier
  evidence TEXT,                             -- JSON
  first_seen TEXT, last_seen TEXT, occurrences INTEGER,
  UNIQUE (repo, run_id, rule, subject)
);

CREATE TABLE watermark (
  repo TEXT, kind TEXT, cursor TEXT, last_run_created_at TEXT, updated_at TEXT
);
CREATE TABLE state_daily (repo TEXT, name TEXT, day TEXT, state TEXT, runs INTEGER);
Findings are upserted with first_seen/last_seen/occurrences so a re-run doesn't duplicate, and so you can distinguish a chronic condition from a new regression.

4. API budget manager
This is the piece that actually fixes your delayed analysis. budget.py is a persistent token bucket, backed by a row in watermark, so a restart doesn't reset your accounting.
Rules:

Read rateLimit { cost remaining resetAt } out of every GraphQL response and write remaining/resetAt to disk. The server is the source of truth; your local estimate is only for pre-flight decisions.
REST: treat 5000/hr as the authenticated ceiling. If you ever run the auditor as a workflow with GITHUB_TOKEN, the ceiling is 1000/hr per repository — that is almost certainly what is biting you, not 5000. Prefer a GitHub App installation token (scales with installations) or a PAT outside Actions.
On 403 with x-ratelimit-remaining: 0 → sleep to x-ratelimit-reset + 5s jitter.
On 403/429 secondary limit → exponential backoff 1s, 2s, 4s… capped at 60s, honour retry-after, and drop concurrency to 1 for 60s.
ETag + If-None-Match on the workflow list and any static endpoint; a 304 is free and workflow lists change rarely.
Never retry a 404 (deleted run) or 410 (expired logs) — mark unverifiable and move on.
Global concurrency semaphore, default 4, auto-throttled by the above.
Tiered GraphQL to control cost
GraphQL cost is proportional to returned node count, so a naive "runs → jobs → steps" query is ruinous: 100 runs × 100 jobs ≈ 10k nodes ≈ 100+ points per page. Split it.
Tier A — sweep, cheap. One page covers 100 runs with job names and conclusions but no steps:

graphql
query Sweep($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    workflow(name: $name) {
      runs(first: 100, after: $after, orderBy: {field: CREATED_AT, direction: DESC}) {
        pageInfo { hasNextPage endCursor }
        nodes {
          databaseId number attempt: runAttempt status conclusion event
          createdAt runStartedAt updatedAt headBranch headSha url
          checkSuite {
            checkRuns(first: 15) {
              nodes { databaseId name status conclusion startedAt completedAt
                      steps(first: 1) { totalCount } }
            }
          }
        }
      }
    }
  }
  rateLimit { cost remaining resetAt }
}
Tier B — deep dive, only for runs that Tier A flagged. Steps for every job of one run:

graphql
query Deep($owner: String!, $name: String!, $run: Int!, $attempt: Int = 1) {
  repository(owner: $owner, name: $name) {
    workflow(name: $name) {
      run(number: $run) {
        databaseId number runAttempt status conclusion event
        createdAt runStartedAt updatedAt headBranch headSha
        checkSuite {
          checkRuns(first: 100) {
            nodes {
              databaseId name status conclusion startedAt completedAt
              steps(first: 100) {
                nodes { number name status conclusion }
              }
            }
          }
        }
      }
    }
  }
  rateLimit { cost remaining resetAt }
}
Cost model to plan against, for 50 workflows × 200 recent runs:

Inventory: 2 calls.
Tier A: 100 pages × ~11 points ≈ 1,100 points.
Tier B: assume 10% flagged → 1,000 runs. Split into batches by run to stay under 500 nodes/query → ~1,000–2,000 queries ≈ 1,000–2,000 points. Spread across hours.
Logs: 1 REST call per job on flagged runs. This is your dominant REST cost; cache aggressively and only fetch jobs that Tier B marked interesting, not whole runs.
If that still doesn't fit, the answer is webhooks (§8), not scraping.
5. Static layer — zero API cost
bash
actionlint -format '{{json .}}' .github/workflows/*.yml
Parse with actionlint -oneline in CI and -format json locally. Then walk the same YAML with PyYAML for the structural checks. Note GitHub parses YAML 1.2-ish with its own quirks; on: is a boolean key in strict PyYAML, so use BaseLoader or quote-normalise before parsing.

Extract per workflow: on triggers (including cron and path filters), concurrency, top-level permissions, per job if, needs, runs-on, strategy.matrix, timeout-minutes, continue-on-error, and every uses.

Matrix expansion for expected-job diffing: cartesian product of matrix, then apply include (merge) and exclude (remove). GitHub renders leg names as job (a, b).

6. Collection
collect/inventory.py — upsert workflows, snapshot state into workflow_state_history and state_daily on every run. Only 1–2 calls per repo per day. A workflow's state is where disabled_inactivity (auto-disabled after 60 days of repo inactivity) and disabled_fork show up, and neither ever produces a failed run.
collect/runs.py — Tier A sweep paginated by after cursor, persisted in watermark, so an interrupted sweep resumes rather than restarting and re-spending. Filter server-side where possible to cut cost: runs(first: 100, filter: {created: {from: ...}}). Any run whose Tier A conclusion looks non-green, or whose job set differs from the static expectation, gets queued for Tier B.

collect/ingest_webhook.py — see §8.

7. Log retrieval and parsing
gh/logs.py:
Per job: GET /repos/{o}/{r}/actions/jobs/{job_id}/logs. Returns text/plain, 302 to a short-lived blob URL. httpx follows it. One request, no zip, no unzip, no Accept: application/vnd.github+json games. Check the sha256 cache row first.
Whole run: GET /repos/{o}/{r}/actions/runs/{run_id}/logs → zip, only when you need cross-job correlation or the per-job endpoint 404s.
Fallback for runs whose logs have expired (default retention 90 days; longer for public repos): mark R304 unverifiable. Never silently treat missing logs as clean.
parse/logfmt.py:
Strip the leading 2026-08-22T09:03:11.4567890Z timestamp, keep it as ts.
Split into steps on the job-log header lines; ##[group]/##[endgroup] give you nested grouping to fold for report readability.
Harvest workflow commands into annotations: ::error file=…,line=…::msg, ::warning::, ::notice::, ::debug::, plus legacy ##[error].
Authoritative masked-failure string: Process completed with exit code N. GitHub emits this even when the step's own conclusion is success. Capture N ≠ 0.
Perf-silent-failure strings: No files were found with the provided path (artifact upload that uploaded nothing), Cache not found for input keys / Cache restored from key (cold cache → slow green builds), Error: .. failed with: .. in third-party action trailers.
Secret safety: the R310 pattern scanner records only the rule, file and line and the length of the match, never the matched text. Logs get written to disk, so this matters. Add a blanket redaction pass over ghp_, ghs_, github_pat_, AKIA, -----BEGIN, and 32+ char base64 runs before anything is persisted.
8. Webhooks — the real fix for delayed analysis
Run a tiny receiver (Cloudflare Worker, Lambda + API Gateway, or a systemd service behind a reverse proxy) with two subscriptions:
workflow_run — fires on requested, in_progress, completed. Cheapest possible signal: one event tells you a run finished and with what conclusion.
workflow_job — fires per job with step-level detail on completed.
Handler: verify X-Hub-Signature-256 with the webhook secret (constant-time compare), 202 immediately, enqueue to the same store, dedupe on (repo, id, attempt, status). Polling then becomes a reconciliation sweep, not the primary path: once per day, Tier A only, to catch events you dropped. Ongoing cost drops to roughly zero and detection latency goes from your poll interval to seconds.
Delivery is at-most-once and can be delayed under GitHub incidents, which is why the daily reconciliation stays.

9. Rules
Severity: ERROR (broken build/release/security), WARN (needs attention), INFO (hygiene), NOTE (context, suppressed by default).
Run-level — rules_run.py
ID	Condition	Sev
R001	conclusion FAILURE	ERROR
R002	conclusion TIMED_OUT	ERROR
R003	conclusion CANCELLED and no superseding run (see below)	WARN
R004	conclusion STALE — queued, never assigned, runner never picked up	ERROR
R005	status QUEUED/WAITING/REQUESTED/PENDING and now - createdAt > queue_ttl (default 45m hosted, 3h self-hosted)	WARN
R006	status ACTION_REQUIRED — deployment/approval gate stuck	WARN
R007	conclusion STARTUP_FAILURE — invalid YAML, billing/spend limit, or missing permission	ERROR
R008	conclusion NEUTRAL (always worth a look, never a real pass)	INFO
R009	conclusion SKIPPED at run level (usually path filters matched nothing)	INFO
R010	attempt > 1 and final conclusion SUCCESS — green only after a retry	WARN
R011	duration > slow_run_multiplier × trailing p50 for that workflow	INFO
Superseded-cancel logic, because unfiltered cancels will make your failure rate meaningless:
code
for run in cancelled_runs:
  if run.event in {push, pull_request, merge_group}:
     successor = any r' where r'.workflow == run.workflow
                   and r'.head_branch == run.head_branch
                   and r'.created_at > run.created_at
                   and r'.created_at - run.created_at <= 15m
                   and r'.conclusion != 'CANCELLED'
     if successor: continue      # concurrency + cancel-in-progress, benign
  raise R003
Job and step level — rules_job.py
ID	Condition	Sev
R101	job SKIPPED inside a run with conclusion SUCCESS	WARN
R102	job CANCELLED inside a run with conclusion SUCCESS	WARN
R103	step conclusion == FAILURE while job conclusion == SUCCESS → continue-on-error masking	WARN
R104	job has no timeout-minutes in the YAML → can burn 360m	INFO
R105	job duration > slow_job_multiplier × trailing p50 for that job name	INFO
R106	job ran on a different runner label than its recent history	INFO
R107	matrix leg present in YAML expansion but absent from the run	ERROR
R108	matrix leg in the run but absent from YAML expansion (renamed matrix, silently dropped leg)	WARN
R109	expected job never appears in the last N runs (dead if)	WARN
R110	job SKIPPED in ≥ dead_if_threshold (default 95%) of last 30 runs	INFO
R103 is the highest-value rule here and it is a single field comparison — no regex, no log download:
code
if job.conclusion == 'SUCCESS':
    for step in job.steps:
        if step.conclusion in {'FAILURE', 'TIMED_OUT'}:
            raise R103(step, job)
Schedule and coverage — rules_schedule.py
ID	Condition	Sev
R201	expected cron slot with no matching run inside the grace window	ERROR
R202	matching run exists but started > schedule_late_tolerance after the slot	INFO
R203	workflow state == disabled_inactivity	WARN
R204	workflow state == disabled_manually	INFO
R205	workflow active with zero runs ever	WARN
R206	push/PR workflow with no push events in window → unverifiable, not stale	NOTE
R207	workflow active but its trigger paths never match recent commits	INFO
Grace window matters — GitHub drops scheduled runs under load rather than failing them, so a tight window will generate false positives during incidents:
code
grace = max(2 * p95_duration(workflow), 60m)
slot satisfied if exists run r:
    r.event == 'SCHEDULE' and slot <= r.created_at <= slot + grace
Also handle: cron has no timezone (always UTC — never localise), schedule runs can be delayed by tens of minutes legitimately, and a slot that falls while the workflow was disabled_* per workflow_state_history is not a miss. Emit R202 separately from R201 so "late" and "never ran" don't get conflated.

Log and annotation — rules_log.py
ID	Condition	Sev
R301	::error annotation present in a job whose conclusion is SUCCESS	WARN
R302	::warning volume for a workflow > warning_spike_multiplier × trailing baseline	INFO
R303	Process completed with exit code N, N ≠ 0, in a step whose conclusion is SUCCESS	WARN
R304	logs expired/unavailable → verdict unverifiable	INFO
R305	log truncated at retention or size limit	INFO
R306	post/cleanup step failed (often ignored by callers)	INFO
R307	No files were found with the provided path	WARN
R308	cold cache (Cache not found for input keys) on a workflow that normally hits	INFO
R309	pull_request_target + checkout of the PR head ref	ERROR
R310	credential-shaped string in logs	ERROR
R311	deprecation warnings (set-output, Node 16/20 actions, save-state)	INFO
Static — rules_static.py
ID	Condition	Sev
R401	uses: pinned to a tag/branch, not a full commit SHA (third-party only)	WARN
R402	deprecated action major version	INFO
R403	no top-level permissions: and no permissions: on the job	INFO
R404	actions/upload-artifact@v3 paired with download-artifact@v4 (incompatible)	ERROR
R405	actionlint finding, by its own severity	ERROR/WARN
R406	pull_request_target present at all (review the trigger)	INFO
R407	job if: is the literal false, or references a context that is always empty	WARN
10. Reporting
bash
aud audit --repo eltonaguiar/findtorontoevents_antigravity.ca --window 7d --min-severity warn
aud report --format md  --out audit-2026-08-22.md
aud report --format json --out findings.json
aud report --format junit --out findings.xml   # for CI gating
Markdown report, ordered:

Coverage header — how many workflows scanned, how many runs, how many with logs available, how many unverifiable. Always print this; an audit that doesn't state its own coverage is not an audit.
Silent failures — R101/R103/R301/R303 grouped by workflow, with job and step names.
Broken — R001/R002/R004/R007, grouped by workflow, with a link per run.
Missed schedules — R201 table: workflow, cron, expected slots, actual, missed slots.
Dormant/unverifiable — R203/R205/R206.
Flaky — R010 retry greens, R105/R011 duration regressions, R108 dead matrix legs.
Hygiene and security — R309/R310/R401/R404 first, they matter most.
Exit code: 0 if no ERROR, 1 if ERROR present, 2 on auditor failure. That makes it CI-gateable without parsing output.
11. Audit the auditor
Without this you cannot tell a clean repo from a broken auditor, which is the exact failure mode you're trying to eliminate.
tests/fixtures/ holds synthetic run/job/step/slot records, one per rule, and aud audit --self-test asserts every rule ID fires at least once and that no rule fires on the known-good fixture. Run it on every change and as the first step of the real audit. Additionally, once a month, open a PR against a throwaway branch containing a deliberately failing step and a cron that provably cannot have run, and assert both are reported.

12. Browser fallback — emergency only
If and only if the API budget is exhausted and you need a number now:
python
async with page.expect_response(
        lambda r: "/actions" in r.url and "json" in (r.headers.get("content-type") or "")) as info:
    await page.goto(actions_url, wait_until="domcontentloaded")
payload = await (await info.value).json()
Passively capturing the response the page already made costs zero additional requests. Fallback 2 is GitHub's own embedded payload, which is more stable than the DOM:

python
raw = await page.get_attribute('script[type="application/json"][data-target="react-app.embeddedData"]',
                               inner_html=True)  # use text_content()
data = json.loads(raw)
CSS selectors are the last resort — a[href*="/runs/"], [data-testid="results-list"] — and they break on GitHub's markup changes. Persist raw payloads hashed by URL+params so you never refetch. Hard limits: one page per 2s, single context, no parallelism, reuse the session. Re-authenticating a session cookie from outside the browser is the thing that gets accounts flagged; don't build a product on it.

For public repos, GH Archive is a genuinely free alternative to all of this: gharchive.day.* on BigQuery carries every public WorkflowRunEvent with status and conclusion. Use it for backfill and as a cross-check on your own numbers.

13. Phases
Phase	Scope	Effort	Done when
0	Schema, config, actionlint + YAML static rules, markdown report	0.5d	aud audit --static-only reports R401/R404/R405 on your repo
1	REST/GraphQL clients, budget manager, inventory, Tier A sweep with cursor watermark	1d	All runs for 7d in sqlite; rateLimit.remaining logged per page
2	Tier B deep dive, run/job/step/schedule rules, no logs	1d	R001–R110, R201–R207 firing; zero non-green run unreported
3	Log fetch + cache, logfmt parser, annotation rules	1d	R301/R303/R307 firing; second run is all cache hits
4	Webhook receiver, polling demoted to daily reconciliation	0.5d	Detection latency < 1 min; daily API cost near zero
5	Matrix expected-vs-actual, workflow state history, dormancy	0.5d	R107/R108/R203/R206 correct across a matrix-heavy workflow
6	Fixtures + self-test, junit output, CI gating, baseline snapshot	0.5d	--self-test covers every rule ID; auditor runs on a schedule
Build order matters: phase 0 gives you value before you spend a single API call, and phase 1's watermark means every later phase resumes instead of restarting.
14. Thresholds to put in config, not code
queue_ttl (45m hosted / 3h self-hosted), schedule_grace_multiplier (2.0), schedule_late_tolerance (30m), slow_run_multiplier (3.0), slow_job_multiplier (2.5), warning_spike_multiplier (3.0), dead_if_threshold (0.95), supersede_window (15m), log_retention_days (90, longer for public), rest_ceiling (5000, or 1000 when running under GITHUB_TOKEN), graphql_ceiling (5000).
Start with these, then calibrate against one quiet week of baseline before you turn on the WARN rules for gating — a duration rule tuned on no data will just be noise.

Say the word and I'll start on phase 0, or on phase 1 if you'd rather see real data from your repo first.