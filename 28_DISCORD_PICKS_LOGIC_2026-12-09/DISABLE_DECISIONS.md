# Discord workflows — disable decisions (2026-12-09)

Every workflow here posts to Discord. The question is whether it does anything else.

| Workflow | Discord effect | Non-Discord effect (evidence) | Decision |
|---|---|---|---|
| `discord-bot.yml` | persistent bot, `!fc-pro` commands | none — runs `discord_bot.py` only | **DISABLED** (id 282050576) |
| `discord-heartbeat.yml` | 4-hourly heartbeat post | none — workflow has `permissions: contents: read`, no commit step | **SAFE TO DISABLE** |
| `discord-token-selftest.yml` | posts a test message | none — manual-only token check | **SAFE TO DISABLE** |
| `discord_status.yml` | would post status | none — webhook env is commented out; inert | **already inert** |
| `hourly-master-picks.yml` | sends hourly picks | **writes `signal_aggregator/data/consensus_output.json` + tracker/history and commits**; `audit_trail/dashboard_generator.py` reads it as an active-pick fallback | **DO NOT DISABLE — split** |
| `conviction-picks.yml` | sends conviction alerts | **writes `cross_aggregation/data/conviction_picks.json` + `conviction_sent.json` and commits**; `audit_trail/dashboard_generator.py` registers it as a JSON pick source | **DO NOT DISABLE — split** |

## Proposed split (the two data producers)

Remove only the Discord-send step; keep aggregation, selection, JSON writes and the commit.

- `hourly-master-picks`: delete the `Send top picks to Discord` step (and the three
  `DISCORD_*` env vars). Keep `Aggregate signals` and `Commit tracker and consensus data`.
- `conviction-picks`: run the scanner in a "no-post" mode, or guard the webhook calls behind
  an env flag that is unset. Keep the two JSON writes and the commit.

## Peer review

A second agent is independently auditing the side-effect claims above. **Nothing is disabled
until that review returns.** The two `DO NOT DISABLE` rows are the part most likely to be
wrong, so they are the first thing to verify.

## Why the picks logic is preserved here

The selection rules are the only durable output of these workflows. If the strategies are
useful they can be revived without Discord, and if they are not, the gates are documented
well enough to be argued with. See `HOURLY_MASTER_PICKS.md` and `CONVICTION_PICKS.md`.
