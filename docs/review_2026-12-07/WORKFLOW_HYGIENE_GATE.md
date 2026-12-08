# Workflow hygiene gate - what it checks, what it gates, what it cannot see

`tools/check_workflow_hygiene.py` inspects the GitHub Actions workflows of
**eltonaguiar/findtorontoevents_antigravity.ca** for six defect classes that each
survived there for weeks because nothing ever looked for them. `gates.yml` cannot
run this check: its gates read this repository, and every defect below lives in
another one.

Measured 2026-12-07T23:48Z (`docs/review_2026-12-07/workflow_hygiene_report.json`,
artifact of that run):

| class | findings | what it means |
| --- | --- | --- |
| H1 undefined-secret | **140** pairs / **89** distinct names (83 names in active workflows) | `secrets.X` where X is not defined and has no `||` fallback -> the value is silently `""` |
| H2 dead-workflow-run | **4** | `on.workflow_run.workflows:` names a workflow that does not exist -> the trigger can never fire |
| H3 nonce-cache-key | **4** | cache key contains `github.run_id` -> the exact key can never match; a new entry every run |
| H4 asymmetric-concurrency | **1** | one literal group, two workflows, opposite `cancel-in-progress` -> one kills the other |
| H5 dead-path-filter | **2** | `paths:` names a root entry that does not exist -> the workflow never triggers there |
| H6 duplicate-concurrency | **2** | a second `concurrency:` block in the same file -> two sources of truth, and the job-level one cannot switch off run-level cancellation |
| | **153** | `exit 1` while any finding is present |

Scope of the run: **415 workflow files scanned of 425 listed**, 89 defined secrets,
424 distinct workflow names. The 10 unread are 7 file records the API keeps after
the file was deleted from `main` (`db-secret-scan.yml`, `mermaid-test-deploy.yml`,
`ops-*.yml` x5) and 3 platform pseudo-workflows under `dynamic/` that were never
files.

## The six classes, with the finding that justifies each

**H1** - `2hour_challenge.yml` maps `PAPER_BROKER_API_KEY: ${{ secrets.PAPER_BROKER_API_KEY }}`.
That secret is not defined in the repo, there is no `|| 'fallback'`, so the step
runs with an empty string and fails later, somewhere else, for an unrelated-looking
reason. The check asks for a repo secret list; it never prints a value.

**H2** - `deploy-competition-to-site.yml` waits on `workflow_run: workflows:
["Forward Test Daily", "Fast Trading Variants  Master Scheduler"]`. Neither name
exists among the 424 workflow names, so that job has not run in a long time. Same
two names again in `torontoevent-deploy-competition.yml`.

**H3** - `alpha-engine-live.yml` uses
`pead-cache-${{ hashFiles('alpha_engine/data/tradingagents_watchlist.json') }}-${{ github.run_id }}`.
This is the finding that corrected the earlier audit: a test that only asked "does
the key hash its inputs?" passes this key, because it does hash its inputs and then
appends a per-run nonce, so it never hits. `mirror-site.yml` (`site-mirror-${{ github.run_id }}`)
and `mutation-analysis-report.yml` (twice, same key in the same job) are the other
three.

**H4** - `deploy-bestiejob-page.yml` and `deploy-riseoftheclaw.yml` both declare
`concurrency: group: github-pages`, with `cancel-in-progress` `false` and `true`.
Whichever starts second decides whether the other is cancelled, so a deploy can be
silently killed by an unrelated workflow.

**H5** - `ci-tests.yml` filters `push` and `pull_request` on `conftest.py`, which is
not at the repo root. Nothing has ever triggered the workflow on that path.

**H6** - `asterdex-paper-trading.yml` declares a workflow-level block
(`group: ${{ github.workflow }}-${{ github.ref }}`, `cancel-in-progress: true` at
line 24) *and* a job-level block (`group: asterdex-paper-trading-<event>`,
`cancel-in-progress: ${{ github.event_name == 'push' }}` at line 40). The job block
does not inherit the workflow flag and cannot turn run-level cancellation off, so
while line 26 said `true` a new run still cancelled the in-flight one - and the
report that flipped "39 writers to false" read the first match, i.e. the workflow
line, and moved on. `deploy-fte-events-json.yml` had the second pair: its job block
was not redundant at all (it joined the `fte-ftp-deploy` lock that
`deploy-fte-index.yml` and `deploy-fte-integrations.yml` share), so the fix moves
that literal group up to the workflow level rather than deleting it. H6 is counted
on the raw text, because a duplicate *top-level* `concurrency:` key is silently
collapsed by every YAML parser.

## Gating policy: allowlist now, ratchet down

`tools/workflow_hygiene_baseline.json` lists every finding that exists today, and CI
runs

```
python tools/check_workflow_hygiene.py \
  --repo eltonaguiar/findtorontoevents_antigravity.ca \
  --baseline tools/workflow_hygiene_baseline.json --strict-baseline \
  --allow-missing-h1 --json "$REPORT"
```

* Finding **in the baseline** -> reported, not fatal. The job is green on its first
  run, which is the only way a new gate survives its first week.
* Finding **not in the baseline** -> fatal. This is the regression signal.
* Allowlisted entry that **no longer reproduces** -> fatal under `--strict-baseline`
  (push/PR runs only). So fixing a defect requires deleting its entry in the same
  commit, and re-introducing the defect afterwards fails instead of hiding behind a
  stale grandfather. The allowlist can only shrink.

On the scheduled daily drift run `--strict-baseline` is deliberately off: upstream
fixes its own workflows without touching this repository, and a job that goes red
because someone else fixed a bug is a job that gets muted. A stale entry there is
reported in the step summary instead.

### Why the 11 mechanical findings (H2-H5) are allowlisted rather than hard-gated

Hard-gating H2-H5 today would ship a job that is red on its first run, against
defects in a repository this one does not own and whose fixes this repository cannot
merge. A permanently red job has one observable outcome: someone disables it. What
the gate can do immediately is what the card was actually after - *no new instance
of any class can land again, and a fixed instance cannot come back*. That is exactly
what the diff plus `--strict-baseline` enforces, and it is measurably true: a
synthetic `zz-bad.yml` with a run_id cache key, a dead path filter and an undefined
secret fails the run with exactly those three new findings and nothing else, while
`*.md` in the same filter stays unflagged (case H in `tests/test_workflow_hygiene.py`).

H6's two findings are the exception: they are **not** allowlisted, because the fix
lands in the target repository at the same time as this rule
(`eltonaguiar/findtorontoevents_antigravity.ca` PR that flips the writer workflows and
collapses both duplicate blocks). Merge that PR first; until it lands this gate
reports `H6|asterdex-paper-trading.yml` and `H6|deploy-fte-events-json.yml` as NEW
and exits 1. Allowlisting them would have made the allowlist grow for a defect that
is fixed on the other side of a repository boundary - the one thing
`--strict-baseline` is supposed to make impossible.

Burning the 11 down is a separate, FTE-side change: remove the two dead
`workflow_run` targets, drop `run_id` from three cache keys (keep the `hashFiles`
part), give the two `github-pages` deploys the same `cancel-in-progress`, delete the
`conftest.py` path filter, then delete the matching entries from the baseline. The
gate then proves the fix and blocks the relapse.

## H1 granularity: per secret NAME, not per (workflow, secret) pair

Gated per name. 140 pairs collapse to 89 names because one missing secret is
typically referenced by several workflows (`MYSQL_PASSWORD` alone appears in a dozen).

* One undefined name is **one decision** - define it, or stop referencing it. A fix
  (creating the secret) resolves every pair at once, so the baseline entry should be
  one line, not twelve.
* Per-pair gating also fails every *new legitimate* use of a name that is already
  known-missing, which is noise that teaches people to re-baseline without reading.
* Per-pair is still emitted in the report (`counts`, `findings`) for anyone
  prioritising by blast radius.

The baseline file records the granularity it was built with, and a run whose
`--h1-granularity` disagrees exits 2 rather than silently reinterpreting 89 entries
as 140. That is pinned as case F.

## What this gate cannot see (read this before trusting a green run)

1. **H1 needs admin on the target repo.** GitHub exposes the secret *list* to
   admins only. Without a token that can read it, the run reports
   `H1_undefined_secret: secret list not readable` and
   `coverage: partial: H1_undefined_secret unverified`, and emits **no** H1 findings
   (an empty secret set would otherwise make every reference "undefined" - that bug
   produced 774 fabricated findings on the first CI dry run). To close it, add a
   repository secret `WORKFLOW_HYGIENE_TOKEN` with admin on the target repo; the
   workflow picks it up automatically. Until then the 89 allowlisted names are a
   record of what was measured on 2026-12-07, not a statement about today.
2. **H4 compares top-level `concurrency:` only.** Job-level groups and
   `${{ }}`-templated groups are not compared - a template cannot be resolved
   statically without guessing. H6 closes the *duplicate* half of that gap (a file
   with two blocks is now a finding) but not the *asymmetry* half: two files whose
   only blocks are job-level can still disagree about `cancel-in-progress` on the
   same literal group without any class firing.
3. **H3 matches `actions/cache*` keys only.** `actions/cache/restore` +
   `actions/cache/save` pairs are not modelled, and `github.run_number` /
   `run_attempt` / `strategy.job-index` nonces are not flagged. `run_id` is the one
   that was actually shipped.
4. **Names are matched literally.** H2 looks the target up in the workflow-name set;
   a rename upstream shows up as a dead trigger until this repository's baseline
   entry is deleted, which `--strict-baseline` forces.
5. **Partial snapshots are refused, not averaged.** The run exits 2 if any workflow
   file fails to fetch for a reason other than 404, or if fewer than 90% of the
   listed files were read. The earlier "393 workflows" run was 32 files short of the
   then-current list because those fetches failed with a warning nobody saw - the
   exact silent-coverage-loss failure this gate exists to catch, and now a hard error.

## Reproducing locally

```bash
pip install pyyaml
# full run: needs a token with admin on the target repo for H1
GH_TOKEN=$(gh auth token) python tools/check_workflow_hygiene.py \
  --repo eltonaguiar/findtorontoevents_antigravity.ca \
  --baseline tools/workflow_hygiene_baseline.json --strict-baseline \
  --json docs/review_2026-12-07/workflow_hygiene_report.json
# degenerate run: H2-H5 only, H1 reported unverified
python tools/check_workflow_hygiene.py --repo eltonaguiar/findtorontoevents_antigravity.ca \
  --baseline tools/workflow_hygiene_baseline.json --allow-missing-h1
# acceptance cases: offline, no network, no token
python tests/test_workflow_hygiene.py
```

After a fix, regenerate the allowlist from a fresh complete run:

```bash
GH_TOKEN=$(gh auth token) python tools/check_workflow_hygiene.py \
  --repo eltonaguiar/findtorontoevents_antigravity.ca \
  --update-baseline tools/workflow_hygiene_baseline.json
```

CI: `.github/workflows/workflow-hygiene.yml` runs the acceptance cases, then the
gate, on pull requests and pushes that touch these files, and daily at 06:17 UTC.
It publishes the class table, the NEW findings and any unverified class to the job
summary, and uploads the report as `workflow-hygiene-report`.

### First run on a GitHub runner (the wiring's own evidence)

Run [47948184361](https://github.com/eltonaguiar/antigravity_review_Nov192026/actions/runs/47948184361)
on `d46342c`, `push`, conclusion **success**:

* acceptance cases: `A`-`H` PASS in 0.12s, no network;
* gate: `415 of 425 listed | defined secrets: n/a`, H2 4 / H3 4 / H4 1 / H5 2,
  `gate: 0 new, 11 allowlisted, 0 stale -> PASS`;
* artifact `workflow-hygiene-report` (3365 bytes): `total_findings 11`,
  `coverage: partial: H1_undefined_secret unverified`, `415 / 425`.

That is the documented degraded mode, on purpose: `github.token` can read the
target repo's workflows and tree (H2-H5 verified) but not its secret list, so H1
is reported unverified rather than assumed clean - and the job stays green so the
regression signal is not drowned by a missing credential. H1's 151-finding run is
the local one recorded in the report above.

`workflow_hygiene_report.json` in this directory is the 2026-12-07 snapshot that
motivated the wiring. The live copy is the workflow artifact - this file is not
refreshed on every run and should not be read as current.
