# hourly-master-picks — logic preserved for review

**Workflow:** `.github/workflows/hourly-master-picks.yml`
**Schedule:** `47 * * * *` (hourly at :47) + manual dispatch
**Timeout:** 15 min · **Concurrency:** queue, `cancel-in-progress: false` (a cancelled writer loses the commit)

## What it does, step by step

1. **Aggregate** — runs `signal_aggregator.aggregator_fixed.FixedSignalAggregator.aggregate_all_signals()`
   and exports the result to `signal_aggregator/data/consensus_output.json`.
2. **Select** — `scripts/send_top_picks_now.py` loads that file:
   - one pick per symbol (symbol-level consensus),
   - direction from the consensus record (`LONG` / `SHORT` / `NEUTRAL`),
   - agreeing systems and total systems,
   - `consensus_score` from the record, or recomputed as
     `(len(unique_systems) / total_systems) * confidence` when absent,
   - sorted by `(consensus_score, confidence)`.
3. **Gate before send** — environment in the workflow:
   - `MASTER_MIN_UNIQUE_SYSTEMS=2`
   - `MASTER_MIN_CONSENSUS_SCORE=0.55`
   - plus a pre-send **circuit breaker** that reads `master_picks_tracker.json`.
4. **Post** — sends the surviving picks to three Discord destinations
   (`DISCORD_MASTER_PICKS`, `DISCORD_FRESHPICKS`, `DISCORD_WEBHOOK_URL`).
5. **Commit** — `consensus_output.json`, `master_picks_tracker.json`,
   `master_picks_history.json`, `last_sent_cache.json` (dedup cache), with `[skip ci]`.

## Downstream consumers (corrected after peer review)

- `signal_aggregator/data/consensus_output.json` → `signal_aggregator/deploy_vetted_picks.py:70`
  (invoked by `.github/workflows/deploy-vetted-picks.yml`, every 4 h) and fallback at
  `signal_aggregator/audit_push.py:29,50` (invoked by `cross-aggregator.yml`).
- `signal_aggregator/data/master_picks_tracker.json` → `audit_trail/dashboard_generator.py:3874`,
  `audit_trail/universal_pick_resolver.py:279`, `genome/audit_ensemble_evolver.py:75`.

**Correction:** the dashboard does **not** read `consensus_output.json`. It reads the tracker.
The tracker has not changed since `2026-03-03T15:56`, and rows older than 168 h are auto-expired
(`quality_gates.py:1372`, `dashboard_generator.py:9784-9861`), so the /audit impact of freezing
it today is ~zero. The consensus file is still live-consumed by the deploy pipeline.

Note the subtlety: `master_picks_tracker.add_pick` is called from the Discord send path
(`picks_router.py:741-745`, only when the POST returns 204). Removing the send step therefore
stops tracker updates — no regression today, but add a tracker-only step if that feed should live on.

So the removal should be: **drop step 4 (Discord post), keep steps 1–3 and 5.**

## Review questions

- Is `0.55` consensus score + `2` systems a real filter, or does it pass most symbols?
- When `consensus_score` is missing, the fallback formula mixes system agreement with a
  confidence value from a different scale. Is that comparable across systems?
- How long does `last_sent_cache.json` suppress a repeat? Is that a dedup window or a
  de-facto cooldown that hides new signals?
- The tracker/history files are committed hourly. Are they used for anything other than
  dedup and the audit fallback?
