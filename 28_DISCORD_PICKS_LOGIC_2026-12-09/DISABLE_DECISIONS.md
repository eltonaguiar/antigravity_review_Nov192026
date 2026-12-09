# Discord workflows — disable decisions (2026-12-09)

Peer-reviewed by an independent agent against live `main` (2026-12-08), not just the local
shallow clone. The review corrected one claim and confirmed the rest.

| Workflow | Discord effect | Non-Discord effect (evidence) | Decision |
|---|---|---|---|
| `discord-bot.yml` | persistent bot, `!fc-pro` commands | none committed (`contents: read`); manual `!spam-picks` inserts into `at_raw_picks`, `!update` dispatches a workflow that already has its own cron | **DISABLED** (id 282050576) |
| `discord-heartbeat.yml` | 4-hourly heartbeat post | none — `contents: read`, script only reads JSON and POSTs | **DISABLED** (id 281985615) |
| `discord-token-selftest.yml` | test message | none — manual, `curl` to Discord only | **DISABLED** (id 374372005) |
| `discord_status.yml` | would post status | none — webhook env commented out; read-only script | **DISABLED** (id 281987091) |
| `hourly-master-picks.yml` | sends hourly picks | sole writer of `signal_aggregator/data/consensus_output.json` (consumed by `deploy_vetted_picks.py:70` via `deploy-vetted-picks.yml`, fallback `audit_push.py:29,50` via `cross-aggregator.yml`) and of `master_picks_tracker.json` (read by `dashboard_generator.py:3874`) | **KEEP — remove only the send step** |
| `conviction-picks.yml` | sends conviction alerts (already no-op: webhook env empty) | sole writer of `cross_aggregation/data/conviction_picks.json`, registered at `dashboard_generator.py:4043` | **KEEP — remove webhook env + `conviction_sent` commit entry** |

## Peer-review corrections

1. **`dashboard_generator.py` does not read `consensus_output.json`.** It reads
   `master_picks_tracker.json` (line 3874). The consensus file is consumed by the deploy
   pipeline (`deploy_vetted_picks.py`, `audit_push.py`).
2. **The tracker is dormant** — last changed `2026-03-03T15:56`, and rows older than 168 h are
   auto-expired. Freezing it today changes /audit by ~zero.
3. **`conviction-picks` Discord half is already a no-op** — `conviction_sent.json` is absent
   and `conviction_picks.py:515-520` returns before the POST when the webhook is empty.
4. **`master_picks_tracker.add_pick` is only called from the Discord send path**
   (`picks_router.py:741-745`, when POST = 204). Removing the send step stops tracker updates;
   no regression today, but a tracker-only step should replace it if that feed is wanted.

## Why the picks logic is preserved here

The selection rules are the only durable output of these workflows. If the strategies are
useful they can be revived without Discord; if not, the gates are documented well enough to be
argued with. See `HOURLY_MASTER_PICKS.md` and `CONVICTION_PICKS.md`.
