## Follow-up: which of the six gaps we can close ourselves, and which need you

Since the list above, I built the two that do not depend on a release, and measured them on 0.16.67. Everything here is read-only against your DB; nothing is disabled without an explicit flag.

### We can close these without you

**G3 — per-request attribution.** The response still does not say which provider or key served a call, but `request_attempts` joined to `requests` does. A post-wave join gives exact cost. Last 45 minutes on this box, 390 attempts across 76 backends, 37 keys picking up rows:

| backend | model | ok | failures |
|---|---|---|---|
| custom / key 119 | `moonshotai/kimi-k2.6` | **0 / 34** | out_of_credits 21, forbidden 10 |
| custom / key 112 | `kimi-k2.6` | **0 / 13** | forbidden 6, provider_bad_request 4 |
| custom / key 128 | `gpt-oss-120b` | 21 / 22 | context_too_large 1 |
| custom / key 147 | `deepseek-v4.1-flash-1017` | 17 / 20 | rate_limited 2 |

Substitutions were also visible: `openrouter/free → nvidia/nemotron-3.5-lightning:free`, `kilo-auto/free → nvidia/nemotron-3-ultra-550b-a55b:free`. This is what "N keys are paused" hides — a key that is 0/34 is different from a key that is 21/22. **A `request_id` in the response would make this real-time instead of retroactive**; that is the only piece we cannot do ourselves.

**G1 — lifecycle, the local half.** Your `model_probe_status` table exists and is empty, and only 410 tombstones. So I compute the same facts from `request_attempts`: last success per model, consecutive failures at the tail of its history, stale count. Right now: **563 enabled models have attempt history, 308 are stale (no success in 7 days or never), 74 have a ≥3-failure tail** — e.g. `Arena:ergo-1.0` (custom, streak 7, never succeeded), `MiniMaxAI/MiniMax-M3.1-Flash` (siliconflow, streak 6, last ok 0.4 d), `Qwen3.5-397B-A17B` (ovh, streak 5, last ok 7.1 d). A local disable with a TTL and a reverse flag keeps them out of rotation; that is a workaround, not a substitute for scheduled discovery.

**G2 — id spelling.** 98 case-variant groups covering 593 rows. We can pin exact spellings and refuse ambiguous ones in our own client, but a caller without our tooling cannot, so `canonical_id` + `aliases` in `/v1/models` is still the right fix.

**G5 — empty completions.** Counted per platform in our own probe runs: `empty_completion` was 46 of the last 5,000 attempts (0.9%). We can attribute it; you would need to expose it for anyone else to see it.

### These need your side

1. **Scheduled per-key discovery + 404 tombstoning with a TTL** (G1) — the one I would rank first, because it degrades a fleet over weeks with no error a user would notice.
2. **Quota freshness** (G4) — 233 of 259 `provider_quota_state` rows are stale, oldest `2026-11-30`, and 5,220 enabled models carry no `rpm_limit`, so the "paused keys" figure a user acts on mixes fresh and stale data.
3. **`request_id` + cooldown counts in `/api/health`** (G3) — turns attribution from forensics into telemetry.
4. **`canonical_id` / `aliases`** in `/v1/models`, and marking tombstoned/disabled ids (G2, G6).
5. **Per-provider quality counters** — empty rate and timeout rate alongside key health (G5).
6. **`PUT /api/fallback/routing` accepting `{cooldownCeilingMs}` alone** — it currently returns 400 unless `strategy` is also present, which is not what the dashboard sends (G6).

None of this is a request to reopen the fixed defect — 0.16.67 stands and the before/after holds. It is the list of what a client still cannot see. If any of these are already planned, say which and I will drop it from our side and stop reporting it.
