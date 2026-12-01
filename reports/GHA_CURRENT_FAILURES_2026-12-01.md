# GHA current failures and Pages — 2026-12-01 09:58Z

Scope: `eltonaguiar/findtorontoevents_antigravity.ca`, latest run per workflow,
plus `eltonaguiar/antigravity_review_Nov192026` Pages.

## Pages (antigravity_review) — handled

| Check | Result |
|---|---|
| `pages.yml` latest run | `46615734844` success, 2026-12-01T09:22:02Z, `8aa1d1f` |
| `https://eltonaguiar.github.io/antigravity_review_Nov192026/state.html` | HTTP 200, 9,541 bytes |
| Live state timestamp | `2026-12-01T09:20:43Z` |

The `pages-build-deployment` failure at 07:39Z on `gh-pages` is not the
workflow-driven Pages deployment; the later `pages.yml` deploy is green and the
live page is current. No Pages fix is required.

## Active failures (latest run is a failure)

| Workflow | Run | Latest failure | Root cause from log | Action |
|---|---:|---|---|---|
| DB Freshness Guardian | `46616273352` | 09:55Z | **Genuine staleness**: `resolver_outputs` 4,670.9 min (last 2026-11-28 04:04); `backtests` 291,471.6 min (last 2026-05-13 00:03) | Backfill/refresh those tables or narrow the gate; do not suppress the check |
| forward observations ingest | `46621702247` | 09:58Z | Endpoint ping passes; cohort read **HTTP 412 denied by modsecurity** | Endpoint/WAF repair or supported paging; PR #1252 only fixed masking |
| Refresh Movies Databases | `46598167388` | 07:25Z | `torontoevent.net` returns **HTTP 500** from `/MOVIESHOWS3/log/api_status.php` after 3 attempts | Server-side MOVIESHOWS3/runtime repair; not a client retry issue |
| DB Sync to torontoevent.net | `46596667900` | 07:13Z | **MySQL 1044 Access denied** for user on `*_news`, `*_sportsbet` | Grant privileges or remove those DBs from the mirror job |
| Gate Config Emit | `46581152456` | 05:11Z | `push failed after 5 attempts` while another writer held the branch | Add/rebase-on-push or a single-writer concurrency lock |
| Sign-Coherence Gate | `46578166289` | 04:46Z | `Sign-flip count regressed: 1 > 0 baseline` | Identify the new `source_system` in the committed JSON and fix the wrong-sign `pnl_pct` |

## In flight, not failures yet

- `ALPHA ENGINE FAST` — `46619635785` pending at 09:45Z
- `CI Tests` — `46621703714` in progress at 09:57Z

## Historical failures now superseded

| Workflow | Old failure | Latest run |
|---|---|---|
| Deploy Rise of the Claw Dashboard | 07:55Z | `46621141127` success, 09:54Z |
| Daily Runs | 2026-11-30 00:40Z | `46548770749` success, 2026-12-01 00:52Z |
| Validation Gates (P0.0h) | branch `coverage-and-verdict-tooling-2026-11-24` | latest `46598532993` success on PR branch |
| realtime-challenge / DNA / Pine / Kalshi / ALPHA FAST page-5 cancels | 2026-11-24 | latest success or in progress; historical concurrency only |

## Rules

- A red badge is not the diagnosis; the log line is.
- A temporary `continue-on-error` is not a fix for a genuine RED gate.
- Pages must be verified at the live URL with the expected timestamp, not just by a workflow conclusion.
