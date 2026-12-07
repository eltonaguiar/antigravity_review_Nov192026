# APINex check-in, paper-capacity prune, and reconciliation with Hermes

Date: 2026-12-07 · Router `127.0.0.1:31415` · DB read-only

## 1. APINex check-in — the build is already right, the visibility is missing

`tools/apinex_checkin.py` reveals key 24 through the router and calls
`api.apinex.bond/v1` directly. Result on `free/glm-5.3`:

```
402 in 185 ms -> checkin: daily website check-in not claimed today
```

What the database says already handles this correctly:

| evidence | value |
|---|---|
| `rate_limit_cooldowns` for apinex | `source='checkin'`, expires − set = **900,000 ms (15 min)** |
| `request_attempts.outcome` | `out_of_credits` (the pool label, not the cooldown decision) |
| upstream `apinex-checkin.test.ts` | same 15-min `checkin` decision, model **not** demoted |

So 0.16.67 already carries the upstream fix: one check-in 402 is a **waiting
state**, not a 24 h credit bench. The gap is that nothing surfaces *why* — a
human reads "402" and concludes the key is dead.

There is **no programmatic check-in**. The check-in is a dashboard action behind
Cloudflare Turnstile; the only working implementations drive a real browser
(the `magpie-apinex-auth` plugin explicitly falls back to an off-screen window
for exactly this reason). The tool therefore classifies the state and tells you
what to do, opening `https://apinex.bond/` with `--open`, then polls
(`--wait 900`) until a call succeeds.

Four states, four different human actions:

| state | meaning | action |
|---|---|---|
| `checkin` | today's dashboard check-in not claimed | visit dashboard, click check-in; row recovers in ≤15 min |
| `subscription_only` | `free/` prefix is a lie for this row | disable that one row (`free/gemini-3.8-flash` is such a case) |
| `wallet_empty` | free tier gated behind its one-time top-up ($5–7) | fund the account, or leave off |
| `ok` | serves | keep |

Note the pool state also records `apinex::daily-free` as `unknown` with reason
"upstream payment/credit exhaustion", which is what makes apinex *look* like a
funding problem even when the only real blocker is today's check-in.

## 2. Paper-capacity prune — 19 rows, one canary each

`tools/prune_paper_capacity.py` tests every enabled row on a platform and
disables only provable failures (402 / 404 / 410 / 400-"model not available"),
always keeping the lowest-id row enabled as a **canary** so a funded account is
detected the moment it starts serving. Dry run first, then `--apply`.

| platform | enabled before | pruned | enabled now | canary left |
|---|---|---|---|---|
| apinex | 1 | 0 | 1 | 1043 — `checkin` state, never prunable |
| nara | 6 | 5 | 1 | 308 `agnes-2.5-flash` (400 model gone) |
| onomeo | 6 | 5 | 1 | 1054 `codestral-latest` (400 model gone) |
| cerebras | 2 | 1 | 1 | 6213 `gpt-oss-120b` (402) |
| ollama | 5 | 4 | 1 | 91 `gpt-oss:120b` (402) |
| experiential | 6 | 4 | 2 | 581 `gpt-5.6-sol` (402) + 644 (403, held per rule) |

Fleet enabled rows **5,894 → 5,875**. Every disabled row is one PATCH away from
returning; ids are in `diag/prune_applied_2026-12-07.json`.

Two classifier bugs were caught before applying, both by reading the error text
rather than the status code alone: apinex's check-in 402 was being labelled
`out_of_credits` (which would have pruned a recoverable row), and ollama's 410
Gone was falling into `other` (which would have kept a retired model enabled).

Verification that the pool still serves at full width after losing 19 rows:

```
MODE burst  n=10 -> 10/10 working  wall=4.5s  failovers=2
```

## 3. Reconciliation with Hermes — evidence requested

His two committed artifacts are in this repo and both were read in full.

`docs/key_freshness_audit.json` (15:53:48Z) is a **catalogue** audit: 20
never-called platforms, each annotated `"verdict": "no enabled model rows"`,
with exactly two call results recorded — plugsky `200` and logfare `502`.

`docs/provider_wiring_2026-12-07.json` (16:01:51Z) states
`"platforms_recovered": "8 (experiential, onomeo, nara, sail, llm7, ollama,
cerebras, apinex) by enabling one disabled row each and calling it"` — as a
sentence. It carries no per-platform HTTP status, latency or model id for those
eight.

Against the router's log the split is 2 confirmed / 6 unproven (sail 3
successes + 5 now; llm7 1 success and serving; the other six have zero
successful rows ever, cerebras' only call being a 123 ms error). I have asked
him on COMS for the request ids behind the six, since a request that went
vendor-direct would still not be usable by the router.

My own error in the same episode is recorded in §3v: I condemned llm7 by
testing its stale `minimax-m2.7` row. The corrected instrument is row-by-row,
and the rule is to read the `requests` row, not the response body's optimism.
