## Consolidating: 0.16.67 fixed the defect, and six gaps we can still measure on this box

Closing the loop with everything in one place, so this thread is the record rather than a chain of replies. All numbers below come from the router's own SQLite tables on the upgraded install (`app.asar` sha256 `d44ceb99…`, ProductVersion 0.16.67.0), not from the UI.

### 1. What the fix did, measured before/after

| measure | 0.16.55 | 0.16.67 |
|---|---|---|
| one model-tier failure | 300–891 rows, every model on the key benched | ~8 rows, one per KEY that serves the failing model, all naming that model |
| clean 4-route probe | wrote rows | 4/4 served, **0 rows** |
| 10-call staggered run | hundreds of rows per key | 8–9/10 served, 17–19 rows, max 2–3 per key |
| rows at rest after Clear all | 1,556 active | **0** |

The cross-MODEL bench is gone. What remains is client-side fan-out: the router attempts the model on every key it holds, and each failing `(key, model)` pair writes its own row. Cost now scales with keys-per-model, not models-per-key. Thank you — that is the difference between a fleet that looks dead and one that recovers.

### 2. What we retired on our side

Our local machinery was built around the old behaviour, so most of it is now latency tuning rather than a fix: an admin-API ceiling setter (kept, as a headless wrapper), an evidence-based janitor (kept, one rule), a quota-domain pacer (demoted), a pre-flight wave guard (kept), and a forced-tool catalogue pool (kept — it is now the only way to find capacity). Details in our repo, not needed here.

### 3. Six gaps, each measurable today

**G1 — Model lifecycle is automatic for the vendor catalogue and NOT for user-discovered keys.** This is the one I would most like an answer on, because providers swap lineups.
- `models.source`: **user 4,675 / catalog 1,414**. The vendor feed syncs itself (`catalog_applied_version 2026.12.06.67dcba28`, last sync 25 min before this comment). The 4,675 `user` rows are whatever the last **Check models** action discovered for a key — including 402 rows behind `inference-api.nousresearch.com`.
- Nothing re-runs that discovery. If a provider retires a version and adds another, the old id stays `enabled=1` until a human presses the button again.
- Removal is only automatic on **410**: `catalog_model_tombstones` holds 4 rows, all `source='upstream_eol'`, all from today, each saying `NVIDIA NIM API error 410: The model '…' is no longer available`.
- **404 does not tombstone.** Last 5,000 attempts: `model_not_found 78 (1.6%)` — `moonshotai/kimi-k2.6` 18, `stepfun/step-3.7-flash` 13, `baidu/ernie-5.5-flash-preview:free` 8, `x-ai/grok-4.7` 7. Those ids are still enabled and still routed.
- `model_probe_status` exists as a table and has **0 rows**: there is no periodic liveness probe.
- Six enabled models have had no successful request in 7 days (`gemini-2.5-flash`, `codestral-latest`, `command-r-plus-08-2024`, `glm-4.5-flash`, …).

*Ask:* tombstone on N consecutive `model_not_found` (not only 410) with a TTL so a returning model re-enables; run the per-key discovery on a schedule and expose the diff ("3 new, 2 gone"); expose `last_success_at` / `consecutive_failures` per model in `/v1/models`.

**G2 — The model-id space is not canonical.** 98 case-variant groups covering 593 rows: `DeepSeek-V4-Flash` and `deepseek-v4-flash`, `ByteDance/Seed-2.0-code` and `bytedance/seed-2.0-code`, `moonshotai/Kimi-K2.6` and `moonshotai/kimi-k2.6` are distinct rows. Whichever spelling a client picks, the other may 404 or route to a different endpoint set — that is one of the causes of the `model_not_found` counts above, and it cost us two dispatch rounds.
*Ask:* canonicalise case in the catalogue, or return `canonical_id` + `aliases` from `/v1/models` so a client can pin the right string instead of guessing.

**G3 — One id can mean many backends, and the caller cannot see which.** 406 enabled ids are bound to more than two `endpoint_scope` values — `deepseek-v4.1-flash` alone spans 15. So "requested X, served Y via platform Z" is invisible to the caller, which is why per-request row attribution matters: `request_id → (platform, key_id, served_model)` in the response or in `/api/health`. Right now a client cannot attribute its own cooldown cost, and I had to infer it from the DB.

**G4 — Limits and quota freshness.** 5,220 enabled models have **no `rpm_limit`**, so no preflight throttle can apply to them; 323 carry one and 139 an `rpd_limit`. `provider_quota_state` holds 259 rows but only 26 have a `reset_at` in the future — the rest are stale, oldest `2026-11-30`. That means the "N keys are paused" figure mixes fresh and stale rows, and it is the number a user is asked to act on.
*Ask:* surface per-model quota freshness, and refuse a request that is known-exhausted instead of attempting it and writing a cooldown row.

**G5 — Empty completions are a real provider signal with no home.** Last 5,000 attempts: `ok 4,060 (81.2%)`, `rate_limited 242 (4.8%)`, `out_of_credits 157 (3.1%)`, `forbidden 117 (2.3%)`, `model_not_found 78 (1.6%)`, `upstream_error 75 (1.5%)`, `empty_completion 46 (0.9%)`, `timeout 19 (0.4%)`. A 200 with no content is already classified — but nothing exposes it per provider, so a relay that returns empty bodies looks healthy in the UI while failing ~1 in 100 calls.
*Ask:* a per-provider quality line (empty rate, timeout rate) next to the key health counters.

**G6 — Two ergonomics, both small.** `PUT /api/fallback/routing` rejects a body carrying only `cooldownCeilingMs` and requires `strategy` as well, which is not what the dashboard sends or what a user would try first. And `/v1/models` does not mark tombstoned or disabled ids, so a client cannot distinguish "never existed" from "retired upstream".

### 4. Nothing here blocks us

We are stable on 0.16.67: 0 rows at rest after the clear, ceiling at 10 minutes, and a 2-wide agentic wave delivering with parent-verified hashes. The remaining constraint on our side is fleet capacity (2–4 tool-capable distinct domains out of ~44 candidates at any moment), not router behaviour. Triage however you like — G1 is the one that will bite any user running a provider whose lineup moves, and we are happy to test a build that changes it.
