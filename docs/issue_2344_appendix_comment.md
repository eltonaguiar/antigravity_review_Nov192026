## Appendix: our local patches, written so you can adopt them

The two tools I mentioned are our own, but most of what they work around is **not specific to us** — so rather than
describe them in prose, I wrote each up as a patch you could adopt: what it does, whether the problem is general,
the vendor-side equivalent, a minimal implementation sketch, and an acceptance test.

Full appendix (public, no credentials):
https://github.com/eltonaguiar/antigravity_review_Nov192026/blob/main/docs/local_patches_for_vendor.md

| # | patch | general? | vendor-side ask |
|---|---|---|---|
| P1 | lifecycle: staleness + tombstone on 404 | **yes** — any provider that retires ids with 404 | scheduled discovery + auto-disable with TTL |
| P2 | per-request attribution | **yes** — no client can price its own calls | `request_id` in response + `GET /api/requests/:id` |
| P3 | evidence-based cooldown expiry | yes, less urgent after 0.16.67 | delete a row when the same model later succeeds |
| P4 | capacity + health in one place | **yes** — clients otherwise must probe, which writes rows | `/api/health` counters, `/api/capacity` |
| P5 | optional per-key serialisation | **yes** — fixes bursts for every client at once | `max_in_flight_per_key`, default 0 |
| P6 | id canonicalisation | **yes** — 98 case-variant groups here | `canonical_id` + `aliases` in `/v1/models` |
| P7 | small ones | mixed | routing PUT body, empty-completion rate, tombstone count |

The two I would actually implement first, with the sketches:

**P1 — stop routing to models that answered 404.**

```sql
ALTER TABLE models ADD COLUMN last_success_at TEXT;
ALTER TABLE models ADD COLUMN consecutive_failures INTEGER NOT NULL DEFAULT 0;
ALTER TABLE models ADD COLUMN disabled_reason TEXT;
ALTER TABLE models ADD COLUMN disabled_until INTEGER;
```

```text
ok                -> consecutive_failures = 0, last_success_at = now
model_not_found   -> consecutive_failures += 1
if consecutive_failures >= 3:
    enabled = 0, disabled_reason = 'auto: not_found x3', disabled_until = now + 24h
discovery/probe success -> enabled = 1 (if the user had it checked), clear reason, reset counter
```

Why this is general and not just us: on this install 308 of 563 enabled models with attempt history have had no
success in seven days, and 74 are on a >=3-failure tail. A user with a working key still pays a failed attempt per
call for every one of those, and nothing in the UI says so.

**P5 — serialise per key instead of failing the wave.**

```text
settings.max_in_flight_per_key = 1   # 0 = unlimited = today's behaviour
```

Queue rather than reject: a request that would exceed the per-key in-flight limit waits instead of returning 429.
Our own measurements say this is the whole difference between 10 children writing 280 rows in two minutes and 10
children simply taking longer.

Everything in the appendix is reproducible from the shipped schema with read-only queries; nothing there depends on
our client. If any of it is already planned or unwanted, say which and I will drop it from our side.
