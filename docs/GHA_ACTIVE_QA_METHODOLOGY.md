# Active GitHub Actions QA methodology

**Purpose:** every workflow that is genuinely active gets a repeatable quality check — not just a red/green badge. The check covers run states, step outcomes, warnings, skips, silent fail-opens, deploy freshness, and symbol lookups against the wrong asset class or database.

**Scope:** `eltonaguiar/findtorontoevents_antigravity.ca`, `eltonaguiar/antigravity_review_Nov192026`, and `eltonaguiar/BESTIEJOB`.

## 1. Build the inventory from the repo, not the Actions registry

The registry keeps entries for files deleted from the default branch. Count files from the contents API:

```bash
R=eltonaguiar/findtorontoevents_antigravity.ca
gh api "repos/$R/contents/.github/workflows?ref=main" --jq '.[].name' | sort
```

For each file, read the triggers and decide whether it is genuinely active:

| Trigger | Active? | Check |
|---|---|---|
| `schedule` | yes | cron exists and a run is recent enough for that cadence |
| `workflow_dispatch` | yes | dispatchable; not a one-off dead file |
| `push` / `pull_request` | yes | recent runs on `main` or active PRs |
| `workflow_run` | conditional | only active when the parent workflow is active |
| `workflow_call` only | no standalone | runs as a job of its caller |
| disabled in GitHub | no | record `disabled`, do not call it green |

Record: `workflow file`, `name`, `triggers`, `latest run id`, `latest conclusion`, `last success`, `last failure`, `is open`, `expected cadence`, `age`.

## 2. Classify every run state separately

Do not collapse these into “failed”:

```
success | failure | cancelled | skipped | timed_out | action_required | stale | neutral
```

Rules:

- A job killed by `timeout-minutes` is usually recorded as **`cancelled`**, not `timed_out`. Treat a duration one or two seconds past a round cap as a timeout until the job steps prove otherwise.
- A `success` with a failed or skipped downstream step is not a clean run.
- A failure is **open** only when the same workflow has no later `success`. Otherwise label `SUPERSEDED` and cite the resolving run id.
- A skipped job is legitimate only when its `if:` condition is visibly false for that event, or when its parent `workflow_run` failed. Record the reason, not just the state.
- Never judge liveness from the absence of runs. A workflow with no run in its expected window is `NEVER_RAN` or `OVERDUE`, not green.

## 3. Read the step table before the log

```bash
gh api repos/$R/actions/runs/$RUN/jobs \
  --jq '.jobs[] | .name as $j | .steps[] | "\($j)\t\(.conclusion // .status)\t\(.number)\t\(.name)"'
```

A red deploy is often a producer failure upstream. Read the step table first; then fetch only the failed job log:

```bash
gh run view $RUN --log-failed > /tmp/$RUN.log
```

Take the last ~15 lines before `##[error]` and ignore checkout/cleanup chatter. A 404 inside a passing step is bystander noise.

## 4. Mandatory log checks

Flag and triage:

- `##[error]`, `::error::`, non-zero exit from a step, tracebacks, `ModuleNotFoundError`, `KeyError`, `ValueError`.
- `##[warning]`, `::warning::` — count them; a warning on every run is a defect in waiting.
- Explicit skips: `SKIP`, `skipped`, `No data`, `0 rows`, `0 symbols`, `nothing to do`, `not configured`, `missing secret`.
- Fail-open patterns: `continue-on-error: true`, `|| true`, `exit 0` on empty input, guards that `::warning::` then return success.
- Deploy: `No artifacts named "github-pages"`, `Found 0 artifact(s)`, `Found 2 artifact(s)`, upload/deploy step conclusions.
- Data quality: `NaN`, `Infinity`, `strict JSON`, `duplicate`, `stale`, `last import`, `schema mismatch`.
- Network/provider: `401`, `403`, `404`, `410`, `429`, `451`, `timeout`, `Connection refused`.

A green run is not clean if it contains an `::error::` line or a silent zero-row path. Either the annotation is wrong (use `::warning::` for a deliberate skip) or the job is misreporting success.

## 5. Symbol-lookup QA — the part that gets missed

For every symbol lookup failure, record the **symbol, asset class, provider/venue, database/table, status, and fallback**. A bare “0 rows” is not a diagnosis.

### 5.1 Is it the right database?

- `ejaguiar1_stocks` is the production stocks/forward DB; `ejaguiar1_backtests` is the archived backtest DB. A crypto query in the stocks DB, or a stocks query in the backtests DB, is a wiring bug even if it returns zero rather than an error.
- Check `source_db` and `source_table` in `bt_backtest_runs`; a run can exist but have no matching trade rows.
- Confirm the table exists before blaming the symbol:

```sql
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_name IN ('trading_picks','bt_backtest_trades','bt_backtest_runs');
```

### 5.2 Is it the right symbol convention?

| Class | Common valid forms | Common wrong forms |
|---|---|---|
| Crypto | `BTCUSDT`, `BTC-USD`, `BTCUSD`, `XBTUSD` | `BTC` alone, stock ticker `BTC`-like collisions, lower-case |
| Equity/ETF | `AAPL`, `SPY`, `BRK-B`, `^GSPC` | crypto form `AAPL-USD`, wrong exchange suffix |
| FX | `EURUSD=X`, `EURUSD`, `EUR/USD` | `EURUSD` treated as equity, `=X` stripped |
| Futures | `CL=F`, `GC=F`, `ES=F`, `ZN=F` | `CL`, `GC` treated as equity/commodity spot |
| Commodities | `GC=F`, `CL=F`, `USO`, `GLD` | spot ticker mixed with futures contract |

Check the normalizer, not just the data. If a lookup uses `symbol.upper()` without class/venue context, a crypto `SOL` and an equity `SOL` are indistinguishable. Require a `(class, venue, symbol)` tuple in the lookup key.

### 5.3 Why did it fail?

Classify the actual error before proposing a fix:

- `404 Quote not found for symbol: X` → delisted, renamed, or wrong symbol for that provider.
- `451` / “unavailable for legal reasons” → runner egress/IP geo-block; changing the ticker does not fix it.
- `-1121 Invalid symbol` (Binance) → venue does not list that pair; use the venue’s own symbol list.
- `0 rows` with HTTP 200 → filter, date range, wrong table, or a class mismatch; inspect the query and the actual distinct symbols.
- `NaN`/`inf` → price guard or missing bar; a NaN can pass `if price <= 0` because NaN comparisons are false. Poisoned z-scores can then sort arbitrarily.
- Timeout/429 → provider or runner pressure; retry with backoff, and record the retry count.

### 5.4 The gate

A symbol lookup is **QA-passed** only when all of these are recorded:

```
symbol, class, venue/provider, database.table, query/endpoint, HTTP/provider status,
row count, fallback used (yes/no), final action (used / skipped / failed)
```

If the fallback is “skip silently”, that is not a pass — it must emit a warning with the tuple above. If the job ends green with zero rows and no warning, the job is **false green**, regardless of its badge.

### 5.5 Resolvable is not tradable

A symbol can resolve and still be unusable. Add a tradability precondition, not just a lookup check:

- **Canonicalise once at the boundary.** `BTC_USDT` / `ETH_USDT` are real instruments in a form Binance does not serve; stripping `_`, `/`, `-` rescued 19 of 250 symbols in the 2026-12-01 audit. The normaliser must raise on an unresolvable symbol, never return an empty frame.
- **Require volume and non-degenerate change.** `MATICUSDT` still returned a price with 1 trade and $86 of 24h volume while `POLUSDT` traded 31,004 times at a different price. 77 picks referenced an untradeable pair. Minimum trades and quote volume over N days are mandatory.
- **Exclude stablecoins by asset class.** `RLUSDUSDT`, `RWUSDUSDT`, `BFUSDUSDT`, `EURUSDT` are pinned near 1.00; vol-target, Bollinger-width, momentum and ATR signals are degenerate while costs are still charged. 391 picks were in this bucket.
- **Report the classification:** liquid / not-on-venue / dead feed / thin / stablecoin. In the same audit, **56 of 250 (22.4%)** were not a tradeable market.

A lookup that returns a price is not proof of a tradable market. Resolvability, liquidity and non-degeneracy are three separate gates.


## 6. Findings schema

One row per finding:

| Field | Meaning |
|---|---|
| `repo` | owner/name |
| `workflow` | file and display name |
| `run_id` | the run that exposed it |
| `job` / `step` | exact failing or warning step |
| `state` | success/failure/cancelled/skipped/timed_out/action_required/stale |
| `class` | error / warning / skip / false-green / stale / deploy / symbol / database |
| `evidence` | log line or step table row, max 2 lines |
| `root_cause` | mechanism, not restatement |
| `fix` | concrete file/command |
| `status` | OPEN / SUPERSEDED / INTENTIONAL |
| `resolved_by` | later success run id, if any |

## 7. Acceptance gates

A repo is **QA-clean for the window** only when:

- [ ] Every workflow file on `main` is inventoried; registry/file count mismatch is explained.
- [ ] Every active workflow has a run inside its expected cadence, or is explicitly `OVERDUE`/`NEVER_RAN` with a reason.
- [ ] Every failure has a later success (SUPERSEDED) or an owner and fix (OPEN).
- [ ] Every `failure`/`cancelled`/`timed_out` has a step table; no diagnosis from the badge alone.
- [ ] Every `::error::` in a green run is either fixed or proven to be an intentional gate message.
- [ ] Every deliberate skip has a visible reason and uses `::warning::`, not `::error::`.
- [ ] Every symbol lookup failure has the six-field tuple and a classified cause (wrong DB, wrong convention, 404, 451, -1121, zero-row filter, NaN).
- [ ] Every Pages deploy has its deployed SHA compared with `main`, and the live URL fetched for a known marker.
- [ ] No count is reported from a stale local clone; use the API at the named ref.

## 8. Cadence

- **Per run:** a workflow that emits a symbol lookup must log the six-field tuple on failure.
- **Every 6 hours:** active-workflow sweep and open-failure diff for the three repos.
- **Daily:** Pages freshness, warnings and skip trends, and symbol-failure classes.
- **Before claiming “fixed”:** the latest run for that workflow on `main` is `success`, not a green run on a branch or an older SHA.

## 9. Quick commands

```bash
R=eltonaguiar/findtorontoevents_antigravity.ca

# inventory
gh api "repos/$R/contents/.github/workflows?ref=main" --jq '.[].name' | sort

# recent runs
gh api "repos/$R/actions/runs?per_page=100&branch=main" \
  --jq '.workflow_runs[] | [.id,.name,.conclusion,.created_at,.head_sha] | @tsv' | head -40

# step outcomes for one run
gh api "repos/$R/actions/runs/$RUN/jobs" \
  --jq '.jobs[] | .name as $j | .steps[] | "\($j)\t\(.conclusion // .status)\t\(.number)\t\(.name)"'

# failed log
gh run view $RUN --log-failed > /tmp/$RUN.log

# pages deployed sha vs main
gh api "repos/$R/deployments?environment=github-pages&per_page=1" --jq '.[0].sha'
gh api "repos/$R/commits/main" --jq '.sha'

# live marker
curl -sL "https://eltonaguiar.github.io/antigravity_review_Nov192026/state.html" | grep -o "H-201 cross-sectional momentum[^<]*"
```

**Rule:** a badge is a claim; the step table, log line, query result, and live URL are evidence. Report the evidence, not the badge.
