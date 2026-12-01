# GitHub Actions fleet protocol v2 — 2026-12-01

Scope: `eltonaguiar/findtorontoevents_antigravity.ca`, `eltonaguiar/BESTIEJOB`,
`eltonaguiar/antigravity_review_Nov192026`.

This is a **falsification and repair protocol**, not a green-badge checklist. A run is not healthy
because its conclusion is `success`; it is healthy only when its steps, logs, inputs, outputs and
downstream state are consistent.

## 1. Invariants

1. **A later success supersedes a failure only in the same workflow.** Quote the resolving run id.
   A green run on a different workflow or branch proves nothing.
2. **A skipped follower is not a broken follower.** `workflow_run` jobs with
   `if: github.event.workflow_run.conclusion == 'success'` skip when the parent failed or was
   cancelled. Report the parent, not the follower.
3. **A `success` card is not a clean run.** Scan passing logs for `##[error]`, `::error::`,
   `::warning::`, silent `0 rows`, empty artifacts and fail-open `|| true` branches.
4. **A timeout is usually recorded as `cancelled`.** A duration just past a round
   `timeout-minutes` value is a timeout candidate until the job's check-run annotation says
   `exceeded the maximum execution time`; the step table alone cannot distinguish a timeout from a
   concurrency/manual cancel. Record the `check_run_id`.
5. **No diagnosis from a stale local clone.** Read files and runs at `ref=main` through the API or
   a freshly fetched checkout.
6. **Never call a fix verified from a branch or an old SHA.** The latest run for that workflow on
   `main`, after the fix, must be `success`.
7. **Never auto-delete an unresolved failure.** Back up the logs and prove a later success first.
8. **Never bypass branch protection to make a push green.** Fix the push path; do not add force.

## 2. Current surface snapshot (2026-12-01)

### Open work

| Repo | Open PRs | Open issues | Security state |
|---|---:|---:|---|
| antigravity_review_Nov192026 | 4 (#12, #11, #10, #5) | 0 | secret scanning on; no open alerts; Dependabot alerts disabled; code scanning absent |
| findtorontoevents_antigravity.ca | 7 (#1273, #1271, #1266, #1259, #1257, #1253, #1240) | 2 (#1254 secret rotation, #1146 Actions digest) | **secret scanning disabled**; Dependabot alerts disabled; code scanning absent |
| BESTIEJOB | 2 (#53 conflicting race fix, #55 mergeable dirty-worktree push fix) | 1 (#52 merge-conflict raw snapshots) | secret scanning on; no open alerts; Dependabot alerts disabled; code scanning absent |

`actions/permissions` is `allowed_actions: all` and `sha_pinning_required: false` on all three.
That is a quality/security gap: actions are not pinned to immutable SHAs and any action is allowed.

Branch protection is **not** fleet-wide: `findtorontoevents` has ruleset `16777099` (`protect main`)
with only `deletion` and `non_fast_forward`; `BESTIEJOB` and `antigravity_review` have no branch
protection. None of the three has required status checks or required PR review. A ruleset named
`protect main` with two rules is not equivalent to a protected main.

Snapshot rule: every row above is an **as_of** observation, not a permanent fact. Re-read the count
and state before acting if the snapshot is older than 4 hours; new PRs can appear during the audit.


### What the exported metrics actually mean

The two CSVs are a trailing-window view, not current state: `Has job failures` is a historical
percentage and can be 100% even when the latest run is green. Reconcile every row against the
latest `main` run before calling it open.

- Highest failure-rate workflows: `db-freshness-guardian` (100%, 40 runs), `db-sync-to-mirror`
  (100%, 3), `fetch-movies-v3` (100%, 3), `sign-coherence-gate` (100%, 3),
  `forward-observations-ingest` (83.3%, 18 but latest is green), `gate-config-emit` (75%, 4 but
  latest is green), `alpha-engine-fast` (35.7%, 28), `ci` (30%, 50 but latest is green),
  `alpha-engine-live` (25%, 8), `gha-summary-report` (25%, 4 but latest is green),
  `audit-dashboard` (20%, 5).
- Highest total runtime: `alpha-fast` 28.7 min × 28 = **13.4 h**; `run-bot` 5.85 h × 2 = **11.7 h**;
  `copy-trader-scan` 24.3 min × 27 = **10.9 h**; `alpha-engine` (live) 45.0 min × 9 = **6.8 h**;
  `generate-and-deploy` 69.0 min × 5 = **5.7 h**; `ci-tests` two matrix legs ≈ **10.8 h** combined.
- Long runtime with a 0% failure rate is a **cost/queue** issue, not a failure. `discord-bot` is
  the deliberate 5h50m long-runner; only flag it after its cap or after a no-progress log gap.
- Queue times are small in this export (maximum ~37 seconds for `ops-log-audit arm (1)`), so the
  87-minute Discord run is execution time, not queue starvation.

### Current Actions failures and states

- **BESTIEJOB Gap channels** (`46650867182`, failure): the commit step ended with
  `fatal: no rebase in progress`; its push loop called `git rebase --continue` after a fallback
  rebuild even when no rebase existed. Fixed in commit `a6d9dde966bbaa9a286330133ba931b0e249f150`.
  Verification run `46671762868` finished **success**; the fix is verified.
- **findtorontoevents DB Sync to Mirror** (`46596667900`, failure): the target MySQL user gets
  `ERROR 1044 Access denied` for `deals`, `events`, `memecoin`, `news`, and `sportsbet`. This is a
  credential/privilege defect, not a retry problem; fix the target grants or narrow the sync scope.
- **findtorontoevents Fetch Movies v3** (`46598167388`, failure): both live hosts return HTTP 500
  from `/MOVIESHOWS3/log/api_status.php`. Verify the endpoint deployment and upstream PHP; retrying
  the workflow cannot fix a 500.
- **findtorontoevents Sign-Coherence Gate** (`46578166289`, failure): one real bad pick from
  `genome`, `iso_dna_revival_AVAXUSDT_1289135247` — stored `+6.968%`, recomputed `-0.9611%`,
  status `WON`. Repair the source-system write, not the baseline; a baseline bump would hide it.
- **findtorontoevents DB Freshness Guardian** (`46666504070`, failure): a genuine RED, not a code
  failure. `bt_backtest_trades` is stale since 2026-05-13 (`minutes_stale=291147`); fixing the
  workflow badge without importing/repairing backtests would hide a real data gap.
- **findtorontoevents QA Market Validation** (`46666952268`, failure): genuine 15 flags / 9 critical.
  The run log reports blank TP/SL for EQUITY names and FOREX mismatches. Do not suppress the gate;
  repair the picks or get the data owner to accept a documented tolerance.
- **findtorontoevents VOLATILE ALT** (`46668479142`, failure): `safe_push.sh` treated GitHub's
  non-fast-forward "Cannot force-push to this branch" as a permanent pre-receive rejection.
  Fixed in commit `047338ef106cf473d1aa16d2de453982ac4fa15f`; verification run `46671787324` is
  `success`.
- **findtorontoevents Deploy Competition** (`46658727473`, skipped): event is `workflow_run`; the
  `deploy` job is gated on the parent conclusion being `success`. This is a correct skip, not a defect.
- **antigravity_review Pages** (`45650385342`, failure, 2026-11-25): GitHub returned HTTP 500 while
  creating the Pages deployment. This is a platform-transient failure; later Pages runs are green.
  Do not re-open it as a code defect without a current reproduction.
- **Discord Bot Persistent** (`46655433288`): 87+ minutes in progress versus a 5h50m job cap.
  It is a known long-runner, not a stall. Only flag it after its cap or after a no-progress log gap.
- **ALPHA ENGINE FAST** (`46665726633`): 30+ minutes in progress; monitor its last log timestamp and
  timeout budget before calling it stuck.

### Skipped jobs audit

Nine skipped jobs were found in the latest runs: secret scan, hour-learning, WSL direct runner,
daily summary, scrape-analysts, daily/weekly/four-hourly scheduler branches, and weekly retrain.
All are conditional branches in otherwise-successful runs. None is a skipped critical job. The
protocol still records the reason for each skip; a skip without a visible `if:` is a finding.

## 3. Priority ladder

### P0 — stop the bleeding (within 15 minutes)

P0 is **exclusive**, not “every red workflow”:

1. A **new regression**: the first failure of this workflow since its last success, discovered in the
   current sweep, especially if it writes to `main`, deploys, or blocks a required check.
2. A security exposure: secret-scanning alert, push-protection block, leaked credential, public
   variable containing key material, or a workflow/permission change that can write to `main`
   outside review.
3. A user-facing deploy that is not serving current `main` (Pages/FTP/live URL mismatch).
4. A queued run older than a normal queue window, or an `in_progress` run past its timeout cap.
5. A workflow whose failure blocks all main writers or all deploys.

A failure that is already known, owned, and older than the sweep is **not** re-paged every 15
minutes. It moves to P1 with an issue/owner, or to `DELIBERATELY_RED` when the gate is correctly
RED for a documented data defect that the workflow must not hide.

### P1 — remaining open failures, then chronic rate (within 1 hour)

Do **not** use the exported `Has job failures` percentage as the primary queue. It is a trailing
window and can show 100% for a workflow whose latest run is green. Build the current set first:
a failure/timed-out/action-required/cancelled-by-timeout run with no later success in the same
workflow, **after removing the P0 regressions and `DELIBERATELY_RED` gates**. Only that open set is
ranked by:

1. blast radius (does it push to main or deploy?),
2. days open / recurrence count,
3. total minutes and queue time,
4. workflow failure rate **as supporting context**, never as the primary sort.

The metrics export is still useful for cost and for finding candidates; reconcile every row against
the latest `main` run before calling it open. A 100% metrics row with a green latest run is history,
not P1. A permanently failing data gate such as `db-freshness-guardian` belongs here with a named
owner until the underlying data is repaired; it is not a new 15-minute incident.

### P2 — skipped, stalled and false-green

- **Skipped run/job:** read the workflow's `if:`. Distinguish event split, cron branch, missing
  optional secret, parent `workflow_run` failure and a gate that can never be true. A skipped
  critical step is a finding; a skipped notification is not.
- **Stalled:** measure from `run_started_at` / job `started_at`, not `created_at`; compare to the
  declared `timeout-minutes`; check the last log timestamp. A silent last line long before
  `completed_at` is a hang inside one step, not a slow job. Raising a timeout is not the fix.
- **False green:** a success whose log contains `::error::`, a non-zero command swallowed by
  `|| true`, a deliberate skip marked as an error, or a writer that produced 0 rows and exited 0.
  Sample green logs for the highest-risk writers and deployers every day.

### P3 — PR, issue, security and static quality

- Review every open PR: base branch, mergeability, check runs, diff scope, generated artifacts,
  secret changes, workflow permission changes, and whether it duplicates an already-landed fix.
  Treat `mergeable=UNKNOWN` as **not computed**, not as clean. A PR that is `CONFLICTING` or has no
  push for 72 hours gets a close/rebuild decision recorded.
- Review every open issue: reproduce, classify, assign an owner, and link to the exact workflow or
  data source.
- Security: Dependabot alerts, code scanning, secret scanning, push protection, branch protection,
  rulesets, Actions permissions, SHA pinning, runner inventory, repository variables, and secret
  names (never values).
- Static quality: `actionlint`, `shellcheck`, `yaml.safe_load` on every changed workflow, duplicate
  top-level keys, workflow file size (<500 KB), unpinned actions, and `continue-on-error`/`|| true`
  false-green paths.

**Verified exposure in this fleet (2026-12-01):**

- `findtorontoevents` has **secret scanning disabled**; Dependabot alerts are disabled on all three
  repos; no repository has a `.github/dependabot.yml` or code-scanning analysis.
- `findtorontoevents` has **22 workflows targeting self-hosted runners**; its `main` ruleset protects
  deletion/non-fast-forward only, not required checks or review. Branch protection is disabled.
- 891 `uses:` references were counted in `findtorontoevents`; **only one is pinned to a 40-hex SHA**.
  Mutable third-party actions include FTP deploy, auto-commit-to-main, repository-dispatch and mail
  actions with production credentials.
- Repository variables include a public, non-secret `LAPTOP_SSH_PUBKEY`; key material in a variable
  is exposed and must be moved to a secret or removed, then the inbound SSH path audited.
- `yaml.safe_load` alone does not catch duplicate top-level keys; use `actionlint` plus an explicit
  duplicate-key count. `actionlint` is not currently installed on this host.
- 340 `continue-on-error` entries and 212 `|| true` occurrences exist across the workflow tree; these
  are a false-green population, not automatically defects, but sample the deploy/writer ones.
- BESTIEJOB PR #53 is open and `CONFLICTING`; it describes the same push-race class as the fix that
  already landed. Reconcile it rather than merging blindly.


### P4 — history hygiene

Only after P0–P3: delete **superseded** failed/cancelled/skipped runs to reduce UI noise. Back up
each run's log archive and verify non-empty before deletion. Never delete a failure with no later
success. For a freshly fixed workflow, require **two consecutive green `main` runs** before deleting
its old failures, so a single lucky recovery is not mistaken for a repair. Deleting runs is
irreversible. Keep a manifest:
`repo, run_id, workflow, branch, conclusion, created_at, head_sha, url, resolving_run_id`.

## 4. API quota and browser budget

### Facts

- Personal token / OAuth: **5,000 REST requests/hour**.
- `GITHUB_TOKEN` inside Actions: **1,000 requests/hour per repository**.
- Unauthenticated: **60/hour**.
- Secondary limits: concurrent requests, per-endpoint bursts, and CPU limits.
- `GET /rate_limit` is free of the **primary** quota; it can still consume secondary budget. Read
  `x-ratelimit-remaining` / `x-ratelimit-reset` and `retry-after`.
- Workflow-run listing is capped at **1,000 results** for filtered searches; the run list endpoint
  paginates 100 at a time.
- `GET /actions/runs/{id}/logs` costs **1 call** and returns a zip of every job; `gh run view --log`
  costs about **3 calls**. Use the run-zip for bulk work.

### Budget policy

These are **stage budgets**, not a single total cap; advance to the next tier only when the prior
stage leaves work for it.

| Tier | Work | Cap per repo per cycle | Quota |
|---|---|---|---:|
| 0 | actionlint, shellcheck, YAML/duplicate-key, static quality, local git checks | unlimited | 0 |
| 1 | workflow inventory + run feed: 5 pages small repo, 30 pages findtoronto | 6 / 31 calls | 6 / 31 |
| 2 | jobs for latest/flagged runs, `per_page=100`, paginate | ≤20 runs / ≤40 pages | ≤40 |
| 3 | run-zip logs for open failures only | ≤10 runs | ≤10 |
| 4 | browser metrics/UI/log suite route | on demand | 0 |
| 5 | PR/issues/security/permissions | ≤10 calls | ≤10 |

Hard stop: keep **≥500 core requests** in reserve. Stop P3/P4 when remaining is below **750**
(reserve + 250), and use the browser for the remaining checks. At the start of a cycle run
`gh api rate_limit` and read `resources.core.remaining`; on a 403/429 honor `retry-after`, or sleep
to `x-ratelimit-reset`.

Never fan out subagents without a per-child budget. **Reserve 500 calls per child**, pass that
number in the child prompt, and aggregate the children's `rate_limit` deltas in the parent. Use a
personal OAuth/PAT for cross-repo fleet work (5,000/hr shared); use `GITHUB_TOKEN` only inside a
single repo's workflow (1,000/hr for that repo), not for a fleet sweep.

**Arithmetic check:** small-repo pass = `6 inventory/feed + 20 job + 10 log = 36` calls; findtoronto
= `31 + 20 + 10 = 61`. Three-repo total ≈ **133**, not 1,500. The risk is matrix jobs turning one
job call into multiple pages, not the run-feed page count.

### Browser fallback (zero API quota)

Use the **authenticated agent profile** (`C:\Users\zerou\chrome-agent-profile`, CDP 9240), never a
headless or fresh profile. Before relying on it, verify both:

```bash
test -d "C:/Users/zerou/chrome-agent-profile/Default" && echo profile-ok
curl -s http://127.0.0.1:9240/json/version | grep -q '"Browser"' && echo cdp-ok
# if either fails, run /worthlesspieceofshitbrowser once and re-check
```

If the profile or CDP is down, report `BROWSER_UNAVAILABLE` and stop P3/P4; do not silently burn REST
quota on a fallback.

1. Actions runs/filters:
   `https://github.com/<owner>/<repo>/actions?query=is%3Afailure+is%3Acancelled+is%3Askipped+is%3Aqueued+is%3Ain_progress+is%3Astale+is%3Atimed_out+is%3Aaction_required+is%3Awaiting`
2. Usage metrics:
   `https://github.com/<owner>/<repo>/actions/metrics/usage`
3. Failure-rate metrics:
   `https://github.com/<owner>/<repo>/actions/metrics/performance?sort=failureRate`
4. Run logs without REST: find the run page's check-suite link
   `/<owner>/<repo>/suites/<suite_id>/logs?attempt=1`; the browser download is byte-identical to the
   run-zip endpoint and costs zero API calls.
5. Security/secret-scanning and Dependabot UI when the REST endpoint is disabled or the token lacks
   `security_events`.
6. Export metrics tables to CSV/Excel when the UI offers it; store the export with a timestamp and
   reconcile against API run counts.

Browser rules: use a dedicated automation profile; never read a password from the page; never accept
a hidden login; never use a stale DOM selector for run rows (use IDs from the page HTML/DOM, not a
remembered class).

## 5. Collection schema

One row per finding:

```
repo
workflow_file, workflow_name
run_id, run_number, run_attempt
branch, head_sha
status, conclusion
created_at, run_started_at, completed_at, duration_minutes
job_name, job_id, check_run_id, runner_name, runner_labels
step_number, step_name, step_conclusion
priority: P0/P1/P2/P3/P4
class: failure | timeout | cancelled | skipped | stalled | false-green | security | quality
evidence: max 2 exact log/step lines
root_cause: mechanism, not restatement
fix_file / fix_command
verification_run_id
resolved_by_run_id
issue_url, pr_url, detected_at, first_seen_run_id, accepted_by
status: OPEN | SUPERSEDED | INTENTIONAL | BLOCKED | DELIBERATELY_RED
owner
```

## 6. The loop

### Phase A — free checks (no API)

```bash
# From a fresh checkout, not a stale clone
git fetch origin main
if [ -d tools ]; then python -m py_compile tools/*.py; fi
# Tool paths are repo-scoped, not fleet-wide.
if [ -f tools/gha_quality_framework.py ] && [ -f GHACTIONS_LIVE/gha_quality_baseline.json ]; then
  python tools/gha_quality_framework.py --check --baseline GHACTIONS_LIVE/gha_quality_baseline.json
else
  echo "SKIP: static quality framework absent in this repo"
fi
# Validate every changed workflow; use a pinned actionlint for duplicate keys/'on' handling.
python - <<'PY'
import yaml, glob
for f in glob.glob('.github/workflows/*.yml'):
    with open(f, encoding='utf-8') as fh:
        yaml.safe_load(fh)
print('yaml parse ok (does NOT prove duplicate keys)')
PY
```

`yaml.safe_load` alone is **not** a duplicate-key gate and mis-keys unquoted `on:` as boolean
`True`. Use a pinned `actionlint` in CI (see §8.7), a duplicate-key node walk, and normalize the
lookup for both `on` and `True`. A parse error or duplicate top-level key produces a zero-job run and
cannot be diagnosed from a job log.

### Phase B — workflow inventory and runs

The 500-run window is insufficient for a repo with ~400 active workflows. Inventory files first,
then size the run window to the fleet:

```bash
# Inventory: 421 entries = 400 active .yml + 21 inactive in the current tree.
gh api "repos/$R/contents/.github/workflows?ref=main" --jq '.[].name' | sort
# Run feed: 5 pages for small repos; 30 pages (3,000 newest runs) for findtoronto.
gh api "repos/$R/actions/runs?per_page=100&branch=main&page=1" > runs1.json
# pages 2..N as needed; N=5 small, N=30 for findtoronto
```

A workflow absent from the window is **OVERDUE/NEVER_RAN with the window quoted**, not green. If a
workflow has no sighting, query `actions/workflows/$id/runs?per_page=1&branch=main` for that one
workflow. Group by `workflow_id`; take the first (newest) sighting as latest. Record status,
conclusion, `created_at`, `run_started_at`, `head_sha`, event and `run_attempt`. Then fetch jobs only
for:

- every P0/P1 flagged run;
- every run whose conclusion is not `success`;
- a **sample of successful deploy/writer runs** for false-green checks.

```bash
# per_page=100; paginate if a run has >100 jobs (matrix runs can)
gh api "repos/$R/actions/runs/$RUN/jobs?per_page=100" --jq \
  '.jobs[] | [.name,.status,.conclusion,.started_at,.completed_at,.runner_name] | @tsv'
```

Each page is one request. The quota tier counts **pages**, not runs: a 20-run matrix job budget can
become 40+ calls if any run has more than 100 jobs. Cap the job pages per run and prefer the run-zip
when the job table is not needed.

### Phase C — logs

For each open run, fetch the **run zip once**:

```bash
# These repos are public, so the run-zip endpoint is readable without a token.
# For a private repo, authenticate with your own credential manager — never put a token in this doc.
curl -sL -o "logs/$R/$RUN.zip" \
  "https://api.github.com/repos/$R/actions/runs/$RUN/logs"
```

Parse step files, not a blind `grep` over the script echo. Quote the failing step and the emitted
value. Classify:

- `##[error]`, traceback, non-zero exit
- `##[warning]`, repeated warnings
- `SKIP`, `No data`, `0 rows`, `not configured`, `missing secret`
- deploy/artifact counts
- symbol/provider/database status classes
- stale/duplicate/NaN/Infinity/schema mismatch

A `410 Gone` log is expired, not a permissions failure; fall back to the run's annotations and the
workflow definition. A 404 inside a passing step is **not automatically noise**: it is bystander
noise only when the fetched resource is non-critical; otherwise it is a false-green candidate and
must be checked against the downstream row/artifact count.

### Phase D — repair

- One root cause per change; fix the producer or the gate, not the generated artifact.
- Never force-push to main; rebase and retry, with a deterministic rebuild.
- Guard `git rebase --continue` with `.git/rebase-merge` / `.git/rebase-apply` existence.
- Bound every retry loop with a wall-clock budget below the step timeout.
- Preflight secrets and permissions; a missing secret is not retryable.
- Run `actionlint`/YAML validation before pushing a workflow change.
- Prefer a branch + PR for behavior changes; direct API content updates only for low-risk ops/audit
  files, and record the commit.
- Every P0/P1 finding gets an owner, an escalation time, and a rollback/stop condition. If the fix
  touches a deploy or a main writer, record the last known-good SHA and the exact command to revert;
  do not leave a production change without a rollback row. After two sweep cycles without an owner
  response, escalate to the repo owner and mark the finding `BLOCKED: owner`.

### Phase E — verify

1. The resolving run is **not** a rerun: read its `run_attempt` and require `run_attempt == 1`.
   A `workflow_dispatch` on a fix branch is recorded as `VERIFIED_DISPATCH`; it is not a main proof.
2. `head_branch == main` and `head_sha == $(git rev-parse origin/main)` (or the fix commit is an
   ancestor of origin/main). A green PR-branch run does not satisfy this.
3. Latest run conclusion for the exact workflow is `success`.
4. Step table shows the previously failing step succeeded.
5. Logs contain no new `::error::` and the expected emitted counts/artifacts.
6. For deploy: deployed SHA equals current `main`, and the live URL contains a known marker.
7. For a gate: the gate's output is now clean or explicitly accepted; a red gate is not silenced.
8. For a workflow whose cadence is longer than the review cycle (e.g. quarterly), add
   `workflow_dispatch` before calling it verified, record `VERIFIED_DISPATCH`, and keep a follow-up
   row open until the next scheduled run confirms.

## 7. Root-cause playbooks

| Signature | Diagnosis | Fix |
|---|---|---|
| `! [rejected] ... fetch first` / `Cannot force-push` | concurrent main writers; stale checkout | `safe_push` with fetch/rebase and retry; never force |
| `fatal: no rebase in progress` | fallback called `rebase --continue` without an active rebase | guard `.git/rebase-merge` / `.git/rebase-apply` |
| job ends just past `timeout-minutes` | cap, not random failure | check `check_run_id` annotations for `exceeded the maximum execution time`; split or raise once |
| `No artifacts named "github-pages"` | generator died upstream or artifact race/permission | step table first; producer fix, or artifact poll |
| 1-second `skipped` follower | parent `workflow_run` failed/cancelled | fix parent; follower is a report |
| HTTP 500 on Pages deploy | platform transient | retry later; do not patch code |
| `missing secret` / empty host | secret absent or wrong env | `gh secret list` (names only), correct source |
| YAML duplicate key / parse error | zero-job failure, no logs | `yaml.safe_load` / count top-level keys |
| `0 rows` with exit 0 | false green | assert non-zero; emit `::warning::` if intentionally empty |
| DB freshness RED | genuine stale data | import/repair source; do not lower threshold silently |
| QA flags | genuine data quality or mis-specified tolerance | repair picks or document tolerance explicitly |
| queued forever | runner unavailable / concurrency group | check runners, labels, concurrency and queue age |

## 8. Security and quality gates to enable

1. Add `.github/dependabot.yml` with `github-actions` plus the actual language ecosystems; enable
   Dependabot alerts/security updates, then verify PRs open. Enabling alerts without a config is not
   coverage for 890 unpinned refs.
2. Enable secret scanning + push protection + validity checks where absent (`findtoronto` is
   currently disabled); record `security_and_analysis` verbatim and note the token/scope behind each
   count. Every `[Security]` issue must link to an alert id or say `manual, no alert`.
3. Add code scanning appropriate to the risk: CodeQL for application code **plus** a workflow-security
   linter (`actionlint` security rules / `zizmor` / `poutine`) for `.github/workflows`; CodeQL alone
   does not inspect 400 workflow YAML files.
4. Inventory and pin: group every `uses:` by `action@ref`, sort by privilege (FTP/push/mail/dispatch/
   github-script first), pin to a 40-hex SHA, then set `allowed_actions: selected` with a verified
   list and `sha_pinning_required: true` where the plan supports it.
5. Restrict Actions permissions to least privilege; do not default to `contents: write` for scanners.
6. Protect `main` with a ruleset that actually includes **required status checks** and **require PR
   review for workflow/script changes**, not only `deletion` + `non_fast_forward`. On a solo-owner
   repo, `required_approving_review_count: 1` cannot be satisfied by the owner; use required checks
   plus `require_last_push_approval` and a second reviewer/bot, and set
   `can_approve_pull_request_reviews=false` where the token can approve its own PR.
7. Add `gha-quality.yml` on `pull_request`, `merge_group` and `workflow_dispatch` running a pinned
   `actionlint` container/SHA, duplicate-key/YAML check, and `shellcheck`; add that job name to the
   ruleset's required checks. The local script is a mirror, not the required check.
8. Add runner inventory (name, OS, status, labels, which workflows target self-hosted) and repo
   variable inventory (names **and values**; variables are not secrets). Rule: no
   `pull_request`/`pull_request_target` workflow may run on self-hosted, and runner selection may not
   come from a mutable variable. Current exposure: 22 self-hosted workflows, one online/one offline
   ARM64 runner, 239 workflows using `vars.ACTIONS_RUNNER_LABEL`, and a public `LAPTOP_SSH_PUBKEY`
   variable.
9. Add a budgeted fleet audit job with a low-frequency schedule and browser fallback; do not put one
   API call per workflow in a frequent cron.

## 9. Cadence

| Cadence | Scope |
|---|---|
| Every 15 min | P0 incidents: new regression, security exposure, stale queue, deploy SHA mismatch |
| Hourly | P1 open failures and high-cost workflows; active P0 follow-up |
| Daily | skipped/stalled trends, false-green sample, PR/issue/security review, Pages/live marker |
| Weekly | P2/P3 structural debt, action pinning, permissions, purge superseded history with backup |
| Monthly | Full inventory, security posture, workflow file count vs registry, protocol review |

## 10. Definition of done

- [ ] Every workflow file on `main` is inventoried; registry/file mismatches explained.
- [ ] Every active workflow has a run inside its expected cadence, or is `OVERDUE`/`NEVER_RAN` with a reason.
- [ ] Every P0/P1 failure has a step table, a log excerpt, a root cause, an owner and a fix/verification run.
- [ ] Every skipped job has an explicit `if:` reason; no unexplained skip.
- [ ] Every long runner is measured against its cap and last-log time; no false "stalled" claim.
- [ ] Every green writer/deployer was sampled for `::error::`, zero-row and artifact issues.
- [ ] Every open PR/issue is triaged; every security gap is either fixed or explicitly accepted.
- [ ] Every fix is verified on a fresh `main` run; no stale-SHA rerun is called a fix.
- [ ] Every deletion has a non-empty backup and a later success; no unresolved failure deleted.
- [ ] Quota used is reported as before/after `rate_limit` values; reserve remains healthy.

## Sources

- GitHub REST workflow runs: https://docs.github.com/en/rest/actions/workflow-runs
- GitHub REST workflow jobs/logs: https://docs.github.com/en/rest/actions/workflow-jobs
- REST rate limits: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- Actions limits (1,000/hr GITHUB_TOKEN, run/re-run limits): https://docs.github.com/en/actions/reference/limits
- Workflow run logs: https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs
- Existing local methodology: `docs/GHA_ACTIVE_QA_METHODOLOGY.md` (review repo)
- Existing tools, with owner:
  - review repo: `tools/gha_active_qa.py`
  - findtoronto: `tools/gha_stale_and_skipped_audit.py`,
    `.github/scripts/workflow_health_check.py`, `scripts/actions_failure_guardian.py`,
    `.github/scripts/safe_push.sh`, `tools/gha_quality_framework.py`
- Missing paths are skipped with a message, not treated as passing; a tool absent from the current
  repo cannot be cited as executed.
