# Local patches, written so the vendor can adopt them

Each section states: what we built, whether the problem is ours alone or general, the vendor-side equivalent,
a minimal implementation sketch, and an acceptance test. Nothing here contains a credential.

Repo: eltonaguiar/antigravity_review_Nov192026, branch main.

---

## P1. Model lifecycle: staleness + tombstone on 404, not only 410

**Ours:** `tools/model_health.py`
**General?** General. Any user whose provider retires a model that answers 404 rather than 410 accumulates
enabled-but-dead ids. Our numbers: 563 enabled models with attempt history, 308 stale (no success in 7 days or
never), 74 with a >=3-failure tail.

**What we compute (works on the shipped schema, no migration):**

```sql
-- last success and failure tail per enabled model
WITH hist AS (
  SELECT a.model_id, a.platform, a.outcome, r.created_at
  FROM request_attempts a JOIN requests r ON r.id = a.request_id
)
SELECT model_id, platform,
       max(CASE WHEN outcome='ok' THEN created_at END) AS last_ok,
       count(*) FILTER (WHERE outcome='ok')            AS oks,
       count(*)                                        AS attempts
FROM hist GROUP BY model_id, platform;
```

Consecutive failures are counted by walking the last N rows per `(model, platform)` newest-first and stopping at
the first `ok`. Outcomes counted as fatal: `model_not_found`, `upstream_error`, `forbidden`, `out_of_credits`
(`rate_limited` is configurable).

**Vendor-side equivalent:** run the per-key discovery you already have on a schedule, and widen tombstoning.

Sketch:

```sql
-- migration
ALTER TABLE models ADD COLUMN last_success_at   TEXT;
ALTER TABLE models ADD COLUMN consecutive_failures INTEGER NOT NULL DEFAULT 0;
ALTER TABLE models ADD COLUMN disabled_reason   TEXT;
ALTER TABLE models ADD COLUMN disabled_until    INTEGER;   -- ms; NULL = never auto-reenable
```

```text
on attempt outcome:
  ok                  -> consecutive_failures = 0, last_success_at = now
  model_not_found     -> consecutive_failures += 1
  other failure       -> consecutive_failures += 1 (only if the body blames the model, not the key)
if consecutive_failures >= N (default 3):
  enabled = 0, disabled_reason = 'auto: not_found x N', disabled_until = now + recheck_ttl (default 24h)

on discovery/probe success for a model:
  enabled = 1 if the user had it checked, clear disabled_reason, reset consecutive_failures
```

**Acceptance:** kill a catalogue id locally (`DELETE` from the upstream's model list, keep the row), call it three
times, and confirm the fourth call does not route to it and a tombstone row exists with a reason and a TTL; then
restore the id and confirm it comes back after the TTL without human action.

---

## P2. Per-request attribution: `request_id` in the response

**Ours:** `tools/wave_attribution.py` (retroactive join of `request_attempts` to `requests`)
**General?** General. Without it, no client can compute which key it burned. Our 45-minute window, 390 attempts
across 76 backends:

| backend | model | ok | failures |
|---|---|---|---|
| custom / key 119 | moonshotai/kimi-k2.6 | 0 / 34 | out_of_credits 21, forbidden 10 |
| custom / key 112 | kimi-k2.6 | 0 / 13 | forbidden 6, provider_bad_request 4 |
| custom / key 128 | gpt-oss-120b | 21 / 22 | context_too_large 1 |

**Vendor-side equivalent:** add an id and an endpoint.

```text
response.headers["x-request-id"] = request_id        # and/or top-level "request_id" in the JSON body
GET /api/requests/:id -> {requested_model, served_model, platform, key_id, attempts:[{outcome,latency_ms}]}
```

`key_id` may be redacted to a stable hash if exposing it is undesirable — a stable pseudonym is enough to
attribute cost across calls.

**Acceptance:** two calls to the same model return different ids; `GET /api/requests/:id` returns the platform
and key that served, and the same id appears in `requests`/`request_attempts`.

---

## P3. Evidence-based cooldown expiry (instead of Clear all)

**Ours:** `tools/router_cooldown_hygiene.py`
**General?** General, but less urgent after 0.16.67. The problem it solves: a cooldown row written on bad
evidence stays until it expires, and the only repair is a manual "Clear all", which also removes honest rows.

**Rule we implemented:** delete a `credit`/`heuristic` row when the **same `(platform, model)`** has a success
`created_at > set_at_ms`. Nothing else. No age rule, no duration rule, no key-level rule — free tiers are metered
per model, so a sibling model succeeding proves nothing about this one.

```sql
SELECT rowid, platform, model_id, set_at_ms FROM rate_limit_cooldowns
WHERE source IN ('credit','heuristic') AND expires_at_ms > :now;
-- delete rowid when EXISTS(
--   SELECT 1 FROM requests WHERE platform=? AND model_id=? AND status='success' AND created_at > datetime(set_at_ms/1000,'unixepoch')
-- )
```

**Vendor-side equivalent:** run the same predicate as a periodic janitor, or simply stop writing a cooldown when
the failure body names a model and the model is individually probed as healthy afterwards.

**Acceptance:** bench a model with a synthetic credit row, make it succeed, confirm the row is gone on the next
janitor pass and that a row with no later success survives.

---

## P4. Capacity and health in one place

**Ours:** `tools/route_pool.py` (forced tool-call probe across the catalogue) and `tools/wave_guard.py`
**General?** General — every client wants "how wide can I go right now", and today the only way to answer it is to
probe, which writes the rows you are trying to avoid.

**Vendor-side equivalent:** expose the numbers you already hold.

```text
GET /api/health
  cooldowns: {active: n, by_source: {credit, heuristic, tier, authoritative}}
  keys:      {total: n, paused: n, paused_names: [...]}     # the count your 429 body already prints
  models:    {enabled: n, tool_capable: n, ctx_ge_64k: n, tombstoned: n}
  quota:     {rows: n, fresh: n, stale: n, oldest_reset: iso}
GET /api/capacity?tools=true&min_ctx=64000
  -> {domains: n, models: [{id, platform, ctx, supports_tools}], generated_at}
```

**Acceptance:** the capacity number matches an independent forced-tool probe within one model, and the paused
count matches the number in the 429 body.

---

## P5. Optional: per-key serialisation

**Ours:** none — we pace at the client (`tools/dispatch_pacer.py`, one child per quota domain, 5-10 s spacing)
**General?** General, and this is the one that would fix bursts for every client at once rather than each client
relearning it. Your own guidance is that relays allow one request at a time per account, and you confirmed the
router imposes no burst limit.

**Vendor-side equivalent:** a setting, not a behaviour change.

```text
settings.max_in_flight_per_key = 1     # default 0 = unlimited (today's behaviour)
```

Queue requests per key instead of failing them; a queued request that would exceed the ceiling is delayed, not
429'd. This turns "10 children at once wrote 280 rows" into "10 children took longer", which is the trade most
users would take.

**Acceptance:** with the setting at 1, a 10-call burst produces zero `rate_limited` outcomes and no new cooldown
rows, at the cost of serial latency.

---

## P6. Id canonicalisation

**Ours:** `tools/model_id_audit` output + pinned spellings in `config.yaml`
**General?** General. On this install: 98 case-variant groups covering 593 rows (`DeepSeek-V4-Flash` vs
`deepseek-v4-flash`, `ByteDance/Seed-2.0-code` vs `bytedance/seed-2.0-code`), and 406 enabled ids bound to more
than two `endpoint_scope` values.

**Vendor-side equivalent:** return the canonical form rather than only accepting it.

```text
GET /v1/models -> {data:[{id, canonical_id, aliases:[...], enabled, tombstoned_reason}]}
routing: match case-insensitively, always report the canonical id in the response
```

**Acceptance:** requesting any alias serves the same model and the response names the canonical id.

---

## P7. Small ones

| item | ours | theirs |
|---|---|---|
| routing PUT body | we send `strategy` alongside `cooldownCeilingMs` | accept either field alone |
| empty completions | counted per platform in our probe | expose rate per provider in health |
| tombstone visibility | read from `catalog_model_tombstones` in SQL | count in Router pressure |
| `/v1/models` retired ids | filtered locally | mark `tombstoned`/`disabled` |

---

## What is ours alone, and why the vendor need not care

- **Wave guard and pacer specifics** (domain dedupe across `platform:` and `key:<id>/<host>`, 5-10 s spacing,
  strike ordering). These encode our client's shape; other clients will pick their own. The general lesson is P5.
- **The Hermes option table** (`fr-*` tokens). Config, not software.
- **Our cooldown ceiling choice** (10 minutes). A policy, exposed by the vendor already.

---

## P8. Catalogue quality: `supports_tools=1` is not evidence (added after the "ran out of keys" check)

**General?** Yes, and it is the largest single distortion on this install.

Measured here: **4,653 of 4,657 enabled `custom` models advertise `supports_tools=1`**, yet a forced tool-call
probe across the catalogue returns real `tool_calls` for only **2–4 distinct domains at any moment** (19 of 44
probed candidates answered `NO_TOOL_CALL`, 6 × 502, 8 × 429). So the flag is a catalogue claim, not a capability,
and any client that plans capacity from it over-estimates by roughly three orders of magnitude.

The supply side compounds it: **99 of 100 platforms hold exactly one key**; 144 keys total, ~45 of them on the
single `custom` platform. For the models we actually route to, 45–48 keys exist and about 25 of them are at
`remaining_value <= 0` at any time — so "we have a huge provider list" is breadth of platforms without redundancy
of keys, and a single banned key removes a whole platform.

**Sketch:** demote the flag to a hint and let the probe be the truth.

```text
models.supports_tools          -- claim, as today
models.tools_verified_at       -- last probe that returned a real tool_call
models.tools_verified_ok       -- 0/1
GET /v1/models?tools=verified  -- filter on the verified column, not the claim
```

Probe each model once per day per provider (cheap: one 2-token call) and set `tools_verified_ok` from the actual
response shape. Advertising a verified flag, even if only 10% of rows ever carry it, would let a client plan
capacity without probing first — which is the behaviour that writes the cooldown rows everyone is trying to avoid.

**Acceptance:** `?tools=verified` returns only models that answered a tool call in the last 24 h, and a fresh
install with no probes returns an empty list rather than 4,653 optimistic rows.

---

## P9. Quota rows must carry their confidence, or they read as fact

**General?** Yes — and it is the reason two independent readers of this DB disagreed about how much supply is
left, so it is worth fixing before anyone builds capacity planning on it.

On this install `provider_quota_state` holds 259 rows. Restricting to `remaining_value <= 0` gives 169 rows, and
their provenance is overwhelmingly inference, not measurement:

| source | confidence | rows at zero |
|---|---|---|
| `error_body` | 0.55 | **165** |
| `header` | 1.0 | 2 |
| `header` (tokens) | 1.0 | 1 |
| `quota_api` | 1.0 | 1 |

So "57 keys at zero" means "57 keys returned something that looked like a free-limit error at some point", not
"57 keys have no budget". By observation age the 169 split as 92 within an hour, 39 within a day, 38 older than a
day — the recency is good, the meaning is weak.

**Sketch:** keep the row, expose the provenance.

```text
GET /api/health
  quota: {rows: 259,
          measured:   {n: 4,   note: "header or quota_api"},
          inferred:   {n: 165, note: "parsed from an error body"},
          stale_24h:  {n: 38}}
GET /api/models?quota=measured   # only rows a client can trust for planning
```

Rule of thumb worth encoding: an `error_body` row with confidence < 0.8 may suppress a RETRY on that key for the
reset window, but it must not be presented as a balance, and it must not be counted in any "keys exhausted"
headline. The two have different consequences: one delays a request, the other tells an operator to buy keys.

**Acceptance:** `/api/health` reports measured and inferred separately, and a key with only `error_body` rows is
reported as "recently throttled", never as "exhausted".


## P8 — /loop wakes up teaching the agent to quit (guard-railed)

**File:** `hermes_cli/loops.py` (`WAKEUP_PROMPT_TEMPLATE`, `WAKEUP_PROMPT_WITH_UNTIL_TEMPLATE`)
**Backup:** `loops.py.bak-loopguard-20261207T172652`

**Defect:** every wakeup prompt ended with *"If the task is now complete, no longer applicable, or the
thing you were watching has finished, say so and end your reply with LOOP_COMPLETE on its own line —
that stops the loop."* Agents comply literally: the first iteration that *feels* quiet emits
`LOOP_COMPLETE` and the loop dies, even when the board, COMS, sibling artifacts and their own history
contain obvious unclaimed work. The permissive clause makes self-termination the path of least resistance.
Compounding it, `loops.max_ticks` defaulted to 100, so every loop also had a hard expiry.

**Fix (local):** the clause now forbids self-termination — `LOOP_COMPLETE` only on explicit operator
instruction or a verified stop condition — and directs a quiet iteration to run five checks instead
(kanban ready cards, own unfinished threads, COMS asks to this seat, sibling artifacts with TODO/FAIL/blocked
markers, the last five untested claims) before picking the highest-value item. `loops.max_ticks: 0`
(unlimited) and the five stored loop states were migrated to `max_ticks=0`.

**Why the vendor should fix it upstream:** this is a prompt-design defect, not a user error. A loop whose
prompt advertises its own kill switch will be killed early by any model that reads the instruction.
