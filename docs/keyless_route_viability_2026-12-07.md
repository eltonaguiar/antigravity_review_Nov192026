# Keyless route viability gate — 2026-12-07

Round 13 found two routes that answer without an account. The user's rule before wiring
anything: **check the context limit and prove it works for real work, not just a liveness
ping.** This document is that gate. Result: **neither route should be wired**, for two
different reasons — one is already covered, the other is not viable.

Harness: `diag/keyless_viability_2026-12-07.py` → `diag/keyless_viability_2026-12-07.json`,
plus a router-side test through `POST /api/models/{id}/test`.

## 1. Kilo anonymous gateway — already wired, and a custom key cannot reach it

| Test | Result |
|---|---|
| chat, **no** `Authorization` header | 200, 520 ms |
| chat with `Bearer sk-no-key` (what a custom key would send) | **401 `INVALID_TOKEN`** |
| chat with a real key on `ai-gateway.kilo.ai` | not attempted — the lane is anonymous by design |
| anonymous context, 8k / 34k / 60k tokens | **200 / 200 / 200** — 805 / 1,200 / 2,135 ms, `usage.prompt_tokens` 7,223 / 30,023 / 60,023 |
| router test, model 427 `nvidia/nemotron-3.5-lightning:free` | **`success:true`, 2,136 ms** |

Two conclusions:

1. **The lane rejects any credential.** `ai-gateway.kilo.ai` answers only when the
   `Authorization` header is absent. FreeLLMAPI's `custom` key path always sends the stored
   key, so registering `https://ai-gateway.kilo.ai/api/v1` with a placeholder token would
   produce a route that 401s on every call. It cannot be wired that way.
2. **It does not need wiring.** The fleet's existing `kilo` platform already reaches the
   anonymous lane: row **427** passes the router's own test, and the `requests` table holds
   **2,791** calls to `nvidia/nemotron-3.5-lightning:free`, 143 to
   `nvidia/nemotron-3-ultra-550b-a55b:free`, 72 to `kilo-auto/free`. The "new route" was
   already the fleet's busiest free model.

| enabled kilo row | context_window | tools | router test |
|---|---|---|---|
| 427 `nvidia/nemotron-3.5-lightning:free` | 1,048,576 | yes | **success, 2.1 s** |
| 3142 `recursive/flint-v1.1:free` | — | no | success, 11.1 s |
| 1204 `liquid/lfm-3-1.7b:free` | 262,144 | no | success, 12.8 s |
| 1028 `nvidia/nemotron-3.5-super-vl:free` | 1,000,000 | no | success, 24.0 s |
| 174 `nvidia/nemotron-3-ultra-550b-a55b:free` | 1,000,000 | yes | success, 25.9 s |
| 176 `kilo-auto/free` | 256,000 | yes | paused by free limits, retry < 1 min |
| 177 `openrouter/free` | 200,000 | yes | aborted at 45 s |

The free lane is real, has a 1M-token context on the best row, supports tools, and is
already load-bearing. **No change made.** The only useful action is monitoring: 427 is fast,
the rest are 5–25 s, and `openrouter/free` is a 45 s timeout rather than a route.

## 2. Pollinations — keyless, but not viable: ~4k context and 1 reply / 45 s

| Test | Result |
|---|---|
| chat, no auth | 200, 371–402 ms, served `gpt-oss-20b` |
| requested id vs served id | asked `openai-fast` and `openai`; **both served `gpt-oss-20b`** — the id is an alias |
| tool call | 200, 6.0 s, `get_weather {"city":"Paris"}` — works |
| context 677 tokens | 200, 4.4 s |
| context 4,055 / 6,755 / 8,780+ tokens | **413 `PAYLOAD_TOO_LARGE`** |
| back-to-back calls | **402 `FREE_LIMIT`: "1 reply every 45 seconds"** |

Two independent disqualifiers:

- **Payload cap below ~4k tokens.** 677 tokens pass, 4,055 is rejected 413. A finer boundary
  could not be measured because the 45-second limiter fires first on repeat calls. Even the
  optimistic reading is a context far below what an agent needs; the fleet's own Pollinations
  rows claim 1,000,000 and 1,048,576 context windows, which this service does not honour.
- **One reply every 45 seconds** per IP. That is 80 requests/hour at best, with no burst, and
  it is a shared anonymous pool.

**No change made.** Key 59 stays disabled and all 15 Pollinations rows stay disabled. Enabling
them would add rows whose catalogue says 1M context while the endpoint 413s at 4k, which is
worse than not having them: it would make the fleet's own model table lie.

## 3. Other keyless lanes named by trackers — all fail for a different reason

| Route | Test | Verdict |
|---|---|---|
| OVHcloud anonymous `oai.endpoints.kepler.ai.cloud.ovh.net` | chat 429 "API rate limit exceeded" on first call, and again on the tool call | shared anonymous pool already saturated; fleet holds an enabled `ovh` key with 20 rows anyway |
| BlockRun free `blockrun.ai/api/v1` | **402 x402** payment envelope, `eip155:8453`, 2000 units | not free — on-chain micropayment; fleet's `blockrun` key already exists |
| VLM Run anonymous `gateway.vlm.run` | **401** `model_not_entitled`, "requires an API key" | tracker itself marks it broken since 2026-11-05; confirmed |
| AI Horde anonymous (`0000000000`) | 200 but **87,278 ms** | correct answer, unusable latency; fleet already holds an `aihorde` key |
| LLM7.io | 401 for both dummy and `unused` bearer | requires a real key (fleet holds one) |
| OpenRouter catalogue | 200 public, chat needs a key | catalogue ≠ entitlement, as always |

## 4. What "viable" has to mean here

The bar this round applied, and the one later rounds should keep:

1. **A chat completion, not a catalogue.** 200 on `/models` proves nothing.
2. **The exact header the router will send.** This is what disqualified Kilo-as-a-key and is
   invisible to a curl test that omits auth.
3. **Context measured upward, not claimed.** Send increasing prompts and read
   `usage.prompt_tokens` back. Pollinations fails at ~4k while its own rows claim 1M.
4. **The limiter measured.** 1 reply / 45 s (Pollinations) or an already-saturated shared
   pool (OVH) is a disqualifier even when latency looks good.
5. **The served model equals the stored id.** Pollinations aliases both ids to `gpt-oss-20b`,
   so a row labelled `openai-fast` would be reporting a model it never calls.
6. **Router-side test.** `POST /api/models/{id}/test` is the fleet's own definition of
   "works"; it is what proved Kilo row 427 rather than my curl.

## 5. Bottom line

- **Kilo anonymous: already wired, already carrying 2,791 requests, 1M context, tools work.
  Nothing to add, and a `custom` key is architecturally unable to reach it.**
- **Pollinations: not viable — 413 above ~4k tokens and 1 reply / 45 s. Leave disabled.**
- **OVH, BlockRun, VLM Run, AI Horde anonymous: reject with the measured reason above.**
- **SenseNova remains the only unkeyed name worth a signup**; checklist and four-test plan in
  `docs/sensenova_signup_checklist_2026-12-07.md`.
