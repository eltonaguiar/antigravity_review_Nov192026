# Data refresh pipeline

Three pages make a freshness claim. This document is the machine-side answer to
"is that claim true?", and it replaces the informal habit of hand-pulling a
snapshot and never touching it again.

## What refreshes, how often, and who writes it

| Source artifact | Page | Writer | Cadence | Health limit |
|---|---|---|---|---|
| `docs/state.json` | `docs/state.html` | hermes cron job `70845c1c7096` (agent run, gathers COMS/panels) | every 120 min | 4 h |
| `docs/data/speculative_snapshot.json` | `docs/speculative-markets.html` | `tools/refresh_market_survey.py` | every 6 h | 18 h (data) |
| `docs/best_picks.json` | `docs/best-picks.html` | `tools/refresh_best_picks.py` | every 6 h (prices only) | 30 h (re-mark) |

One scheduler runs the bottom two: `.github/workflows/refresh-sources.yml`
(`schedule: 17 */6 * * *` plus `workflow_dispatch`). It is committed, so the
cadence is reviewable and does not depend on one laptop being awake.

The top row is deliberately not written here. `state.json` content is an agent
judgement (what the panels said, which picks exist); a market-data script must
not overwrite it. This pipeline only *checks* it, and fails when it goes quiet.

## Run it by hand

```bash
python tools/refresh_pipeline.py --render-page      # refresh, render, verify, heartbeat
python tools/refresh_pipeline.py --commit --commit-pages   # same, then commit + push
python tools/refresh_pipeline.py --watchdog         # no-op if the published heartbeat is healthy

python tools/refresh_market_survey.py               # artifact only
python tools/refresh_market_survey.py --render-page # artifact + page data regions + promote
python tools/refresh_market_survey.py --render-only # re-render page from a fresh artifact
python tools/refresh_best_picks.py                  # re-mark prices, votes untouched
python tools/check_source_freshness.py              # 0 ok / 1 stale; --json for machines
```

`tools/run_refresh_local.ps1` wraps the local path (finds a Python that has
`yfinance`, runs the watchdog form, exits with its code). It exists so the local
scheduler is reproducible rather than a remembered command line.

## Timestamps: three of them, on purpose

`speculative_snapshot.json`

* `live_as_of` - when the market data was pulled. This is the pipeline health
  signal and what the staleness check reads.
* `generated_at` - the survey date the shipped page's numbers correspond to. It
  advances only when `--render-page` has actually rewritten those numbers (or via
  an explicit `--promote-survey` after a page rebuild elsewhere).
* `ledger_verdicts` - resolved-trade facts, carried forward with `perishable:
  false`. Trades that already happened do not get fresher.

`best_picks.json`

* `generated_utc` - the contest vote date, **frozen at 2026-11-24T10:42Z**.
* `remark_as_of` / `remark` - live price of each consensus symbol and its change
  since the vote (`BTCUSD -20.0%`, `XAUUSD +6.4%`, ...). This is the only part
  that moves.
* `staleness` - computed from the vote age, so the artifact states its own age
  instead of a hand-written sentence that can rot.

Re-stamping `generated_utc` to "now" would turn a two-week-old vote into a fresh
claim - the exact defect this task exists to remove. `check_source_freshness.py`
compares it against the frozen copy in
`docs/data/contest_round01_2026-11-23.json` and fails if it ever changes.

## Failure signals (four, cheapest first)

1. **Non-zero exit.** Every refresh step aborts and exits non-zero; the workflow
   run turns red. A partial pull is never written: the artifact is built in
   memory, validated, and replaced atomically, so a bad run cannot leave half a
   snapshot behind.
2. **Staleness check.** `tools/check_source_freshness.py` exits 1 when any source
   exceeds `max_age_hours` in `tools/refresh_config.json`, and also fails when the
   pipeline heartbeat is missing or older than `heartbeat_max_age_hours`.
3. **Heartbeat artifact.** Every run (success or failure) writes
   `docs/data/freshness_heartbeat.json`, which is published with the site. It
   distinguishes "ran and failed" from "never ran", and its `completed_utc` is
   what a monitor outside this host reads.
4. **Local watchdog.** A hermes cron job runs
   `tools/run_refresh_local.ps1` every 6 h. It fetches the *published* heartbeat;
   if that is young and OK it exits immediately. If the GitHub schedule has gone
   quiet it refreshes locally, pushes, and exits non-zero when it cannot - so a
   dead scheduler on either side surfaces as a notification rather than silence.

GitHub disables `schedule:` triggers on repositories with no activity for 60
days; this pipeline commits on every run, which keeps that from happening, and
the watchdog covers it if it does anyway.

## Page contract (do not hand-edit these regions)

`docs/speculative-markets.html` contains five marked regions:

```
<!-- data:options_rows:begin ... -->      options table body
<!-- data:options_notes:begin ... -->     expected-move paragraph
<!-- data:futures_rows:begin ... -->      futures table body
<!-- data:futures_notes:begin ... -->     ledger + top/bottom paragraph
<!-- data:meme_rows:begin ... -->         DOGE stats rows
<!-- data:meme-window:begin ... -->       "Measure (DOGE, 250 daily bars to ...)"
<!-- data:playbook_meme:begin ... -->     playbooks table, meme evidence cell
<!-- data:playbook_options:begin ... -->  playbooks table, options evidence cell
```

They are rewritten by `tools/refresh_market_survey.py --render-page`; the
surrounding markup, CSS and prose stay hand-authored. Editing inside a region is
futile - the next refresh overwrites it. Adding a data point to the page means
extending `page_regions()` in that script.

The badge itself is not this pipeline's code: `tools/freshness.py --stamp`
(re-stamped as a pipeline step) derives it from the artifact, so the two can never
disagree for long.

## Adding a source or changing a cadence

Everything lives in `tools/refresh_config.json`: `cadence_hours`, per-source
`path`, `role`, `timestamp_keys`, `max_age_hours`, and the heartbeat limits.
Change the number there; do not scatter thresholds into scripts or prose.

## Known limits

* Yahoo is a free, unversioned endpoint. Option/IV fields are quoted data, not
  fills, and a chain sampled after the close can be thin - the survey rejects
  degenerate ATM IVs and prefers expiries at least one day out, but it is still a
  snapshot, not a history.
* Futures are front-month spliced series: no roll adjustment, so `r12` on a
  commodity can differ from a roll-adjusted calculation. The artifact says so.
* The contest votes cannot be regenerated. They are a record, not a feed; the
  page must keep labelling them historical.
