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

## Downstream consumer (why it cannot simply be deleted)

`audit_trail/dashboard_generator.py` defines:

```python
CONSENSUS_PATH = os.path.join(os.path.dirname(__file__), "data", "consensus_output.json")
```

and uses it as a **supplement** for active picks, especially when
`signal_aggregator/data/master_picks_tracker.json` yields no picks. That payload becomes the
/audit page.

So the removal should be: **drop step 4 (Discord post), keep steps 1–3 and 5.**

## Review questions

- Is `0.55` consensus score + `2` systems a real filter, or does it pass most symbols?
- When `consensus_score` is missing, the fallback formula mixes system agreement with a
  confidence value from a different scale. Is that comparable across systems?
- How long does `last_sent_cache.json` suppress a repeat? Is that a dedup window or a
  de-facto cooldown that hides new signals?
- The tracker/history files are committed hourly. Are they used for anything other than
  dedup and the audit fallback?
