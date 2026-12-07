## Quota-state follow-up on 0.16.67 — three small findings, none blocking

Same box as the closing comment, same rig, everything below is measured against `freeapi.db` at 0.16.67. After the earlier round I re-read the fleet instead of trusting its summary: **144 key rows across 100 platforms**, 131 healthy+enabled, 5,393 enabled models. Then I re-probed the **51 keys whose `provider_quota_state` was entirely zero** through `POST /api/models/:id/test` (one 256-token completion each, model pinned to its own key).

The probe result first, because it changes how the zeros should be read: **16 of the 51 served immediately**. They were never out of quota — the state was stale. Of the rest, 15 are payment-gated (402), 8 are rate/quota limited (429), 1 is a dead credential (401), 2 are model-catalogue problems. None of that is a router failure; I'm reporting it only because the following three details are what made the fleet look exhausted.

**1. Payment-required backoff is clamped by the cooldown ceiling.**
`PAYMENT_REQUIRED_COOLDOWN_MS = DAY`, then `getPaymentRequiredCooldownMs()` returns `capCooldownMs(DAY)`, and `capCooldownMs` is `Math.min(durationMs, ceiling)`. With `routing_cooldown_ceiling_ms = 600000`, a 402 becomes a **10-minute** cooldown, not 24 hours.

Measured distribution of cooldown durations by `source`:

| source | rows | duration |
|---|---|---|
| credit | 24 | **10.0 min, all 24** |
| tier | 24 | 10.0 min, all 24 |
| heuristic | 13 | 1.5–2.0 min |
| authoritative | 10 | 2.7 / 58.9 / 894 / 1132 / 1148 / **1440** min |

So provider-reported resets keep their real horizon (up to 24 h), but the credit/tier classes are silently truncated to the ceiling. A key that needs a top-up is retried roughly 144 times a day, forever, and logs a fresh zero observation each time. If the ceiling is meant to bound *rate-limit* guesses, it may not be meant to bound *terminal* classes — or 402 could carry a distinct state rather than a cooldown.

**2. `reset_strategy = 'provider_reported'` with `reset_at` NULL.**
Of 66 rows with that strategy, **48 have no `reset_at`** (and 180 `unknown` rows have none either). Only 18 have both. The reset time the provider actually stated is being classified but not persisted, so nothing downstream can schedule recovery from it — the key just reads dead.

**3. The model test doesn't write its outcome back to quota state.**
`POST /api/models/:id/test` updates `api_keys` (status, `last_healthy_at` — 43 of my 51 probes changed a key status) but not `provider_quota_state`. Across all 51 probes, quota state was rewritten **once**, and that one was a timestamp refresh on a failure. A key that serves keeps its zero row until traffic happens to refresh it, so any "available capacity" view built on zeros stays wrong.

Minor: `requests.failure_attribution` is `key_scoped` for both 401 and 402 (all 79 rows), so the dashboard can't distinguish "replace this key" from "top this account up". Splitting those two would make point 1 self-explanatory in the UI.

None of this needs a reply and none of it is blocking — the fixes in #2344 for the fan-out are working (1–3 cooldown rows per key in every post-upgrade run). I'm happy to test a build if you want the credit/tier clamp changed.
