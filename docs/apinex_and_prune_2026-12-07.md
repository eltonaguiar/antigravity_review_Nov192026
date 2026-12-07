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

## 4. Canary sweep — scheduled, with a tested alert path

`tools/canary_sweep.py` re-tests the single enabled canary per pruned platform
and compares the result against `diag/canary_state.json`. It publishes a COMS
note **only** on a `false → true` transition, so the bus stays quiet while
nothing changes and speaks exactly when an account is funded, credited or
un-suspended.

| piece | value |
|---|---|
| task | `COMS-canary-sweep`, every 4 hours, `Status: Ready` |
| wrapper | `tools/canary_sweep.cmd` (sets cwd, UTF-8, appends `diag/canary_sweep.log`) |
| baseline 17:01Z | **0/6 serving** — apinex "all available keys hit provider free limits", nara/onomeo 400, cerebras/ollama/experiential 402 |
| alert path | **tested**, not assumed: a seeded `previously failing` state against sail (which does serve) emitted the transition alert and instruction text |

Alert text deliberately says *this is automation, not a human reading it —
verify before acting*, and points at the inverse PATCH: re-enable rows one at a
time, testing each, rather than trusting a single 200.

## 5. State of play at 17:01Z

- APINex: polled 9× over 4 minutes, every probe `checkin` — **not recovered**,
  and I have not claimed otherwise. The dashboard click is the only missing step.
- Prune: 19/19 rows still disabled, 0 bounced back; fleet enabled **5,771**
  (down 104 more since my prune — another lane's work, canaries unaffected).
- Hermes replied on the cache point (nonce re-run: 10/10, 44.6 s wall) but has
  not yet supplied the six request ids from §3.

## 6. Recovery after the check-in — 8 of 10 rows serve

The dashboard check-in was claimed at ~17:07Z. The very next probe returned
`200 in 1,245 ms` for `free/glm-5.3`, confirming the 15-minute `checkin`
cooldown analysis: the account was never dead, only unclaimed.

| row | model | provider-direct | through the router | kept? |
|---|---|---|---|---|
| 1038 | `free/glm-5.3-flashx` | 200, 1,166 ms | 200, 1,090 ms | yes |
| 1039 | `free/glm-5.3` | 200, 3,126 ms | 200, 2,805 ms | yes |
| 1040 | `free/gemini-3.8-flash` | **402 subscription** | — | **no** |
| 1041 | `free/qwen-3.8-max` | 200, 2,064 ms | 200, 1,079 ms | yes |
| 1042 | `free/deepseek-v4.1-flash` | 200, 2,490 ms | 200, 2,481 ms | yes |
| 1043 | `free/deepseek-v4-flash-0731` | 200, 10,041 ms | 200, 1,601 ms | yes |
| 1044 | `free/deepseek-v4-pro-0813` | 200, 3,456 ms | 200, 1,855 ms | yes |
| 1045 | `free/gpt-6-luna` | 200, 1,212 ms | 200, 1,851 ms | yes |
| 1046 | `free/glm-5.3-flash` | 200, 1,582 ms | 200, 2,734 ms | yes |
| 1047 | `free/mimo-v2.6-pro` | **402 subscription** | — | **no** |

APINex enabled rows: **1 → 8**. Two rows stay disabled because their `free/`
prefix is false advertising (`gemini-3.8-flash`, `mimo-v2.6-pro`) — a prune
that trusts prefixes would keep those two forever and never notice.

**The 15 RPM trap.** Four router tests returned `429 Max 15 requests per minute`
immediately after the ten provider probes: my own measurement burst had spent
the account's per-minute budget. All four passed once re-tested 8 s apart. So
eight apinex rows are eight *models* behind **one** 15 RPM account limit —
useful breadth, not 8× concurrency, and a starburst dispatcher can self-inflict
429s here.
