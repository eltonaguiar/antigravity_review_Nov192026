# Free provider round 13 — the no-account axis, 2026-12-07

Round 12 answered "is the host live and is the catalogue public". This round answers the
question that actually decides whether the operator has to do anything: **does the provider
serve a completion with no account at all?**

Method: unauthenticated `GET <base>/models`, then ONE real 16-token completion carrying the
dummy bearer `sk-free-probe` — a value that is not and cannot be a credential. A 200 chat is
a route that could be wired today; a 401/402/403 chat means signup (or payment) is mandatory
regardless of how open the catalogue looks. Nothing was written to the fleet: no key was
revealed, no row added or toggled. Scripts and raw evidence:

- `diag/free_provider_round13_keyless_2026-12-07.py` → `.json` (shortlist, 12 candidates + 3 controls)
- `diag/free_provider_round13_leads_2026-12-07.py` → `.json` (SenseNova, Kilo, 2 controls)

This complements hermes' authenticated-browser pass (`docs/free_provider_browser_pass.json`,
commit `d65a7a1`): that pass reads vendor pricing pages for *signup* targets; this one measures
whether a signup is avoidable at all.

## 1. The shortlist: 12 of 12 need a key for chat

| Provider | `/models` | ids | chat with dummy bearer | verdict |
|---|---|---|---|---|
| FreeInference (Harvard) | 200 | 4 | **401**, 98 ms | signup required |
| Kado | 200 | 2 | **401**, 884 ms | signup required |
| Synap402 (Linkrra) | 200 | 20 | **401**, 454 ms | signup required |
| Qiniu Conatus | 200 | 95 | **401**, 343 ms | signup required |
| OpenTyphoon | 200 | 7 | **401**, 357 ms | signup required |
| BazaarLink | 200 | 141 | **401**, 586 ms | signup required |
| CrowLLM | 200 | 172 | **401**, 161 ms | signup required |
| Sarvam AI | 200 | 2 | **403**, 755 ms | signup required |
| Hanzo AI | 200 | **0** | n/a — empty catalogue | reject |
| Felo API | **500** | — | n/a | reject (endpoint erroring) |
| Friendli AI | **404** | — | n/a | reject (GLM left free tier) |
| LLM7.io (control, keyed) | 200 | 90 | 401 | control behaves as expected |
| Ollama cloud (control, keyed) | 200 | 27 | 401 | control behaves as expected |
| **Pollinations (control)** | single-model endpoint | — | **200**, 328 ms | **keyless** |

**The round-11 claim survives contact but shrinks.** FreeInference is still the best *signup*
target — standing free allowance, no card, four live ids, and the fleet already carries an
enabled catalogue row (1201) that cannot route until a key exists. But it is not the
"cheapest possible integration" in the sense of "no action needed": its chat endpoint demands
a credential at 98 ms, so 1201 stays inert until someone signs up. The same is true of every
other name on the list.

## 2. Two routes that need no account at all

### 2a. Kilo anonymous gateway — `https://ai-gateway.kilo.ai/api/v1`

This is a **different host** from the fleet's kilo key 6 (`https://api.kilo.ai/api/gateway/v1`),
so it is a second route, not a duplicate credential. Documented as allowing anonymous use on
default free models at 200 req/hour per IP.

| Test | Result |
|---|---|
| plain chat, **no Authorization header at all** | **200** × 4 — 1,110 / 475 / 545 / 466 ms |
| tool call, `tool_choice=required` | **200**, 721 ms — `get_weather {"city":"Paris"}`, `finish_reason=tool_calls` |
| second model `kilo-auto/free`, same tool | **200**, 832 ms — same correct call |
| billing fields | `usage.cost = 0`, `is_byok = false`; no `cost` charged to any account |
| `GET /models` anonymously | 200 with **0 ids** — the catalogue is auth-gated even though chat is not |

So the gateway will serve free models, including tool calls, with no credential; only the
listing is hidden. The model ids must be known in advance (`nvidia/nemotron-3.5-lightning:free`,
`kilo-auto/free` both worked). No rate-limit headers were exposed; the 200/hour figure is the
vendor's documentation, not a measurement.

Caveat that matters for fleet design: this is the same vendor as key 6, so it is not
independent supply. A Kilo-side incident removes both the keyed and the anonymous route.

### 2b. Pollinations — `https://text.pollinations.ai/openai`

| Test | Result |
|---|---|
| plain chat, no auth, no referer | **200** × 3 — 328 / 385 / 221 ms |
| served model | `gpt-oss-20b` |
| content | `"OK"` (a real completion, not an echo of the prompt) |

The fleet already models this: `api_keys` id **59**, platform `pollinations`, label literally
`keyless`, `enabled = 0`; and 15 pollinations model rows, all `enabled = 0`, all `key_id NULL`.
Nothing about the provider needs to be added — it is a one-toggle test, and the direct probe
above is the evidence that a toggle would be against a live service.

## 3. New standing free tier: SenseNova (SenseTime)

Not in the fleet: no `sensenova` platform and no `sensenova` host among the 53 custom keys.

| Fact | Value |
|---|---|
| Base URL | `https://token.sensenova.cn/v1` (mainland) · `https://token.sensenova.ai/v1` (international) |
| Free plan | Token Plan **Free · public beta, ¥0/month**; paid tiers "coming soon" |
| Limits (vendor) | **1,500 requests per model every 5 hours**, up to **20 API keys** |
| Free models | `sensenova-6.8-flash-lite` (text+vision); `sensenova-u1.6-lite` / `u1-fast` on the image side |
| Gate | account + identity verification: **phone** on the .cn console, **email** on the .ai console |
| Live check | both hosts `/models` and `/chat/completions` → **401 `{"code":16,"Authorization Not Found"}`** — host live, key mandatory |

Two warnings before anyone wires it: the allowance is per model per 5-hour window, not a
monthly token pool, and the public beta has no published end date. It is a genuine standing
free tier by the vendor's own page, which is more than most of the round-12 names can say.

## 4. What changed in the shortlist

| # | Provider | Status after this round |
|---|---|---|
| 1 | **SenseNova** (SenseTime) | **new** — standing ¥0 beta, 1,500 req/model/5h, needs verification |
| 2 | FreeInference | unchanged signup target; chat 401 proves a key is mandatory |
| 3 | Qiniu Conatus | unchanged; campaign ends 2026-12-31 |
| 4 | Kado | unchanged; 1,000 req/day |
| 5 | Synap402 | unchanged; 7-day trial, lowest value |
| — | **Kilo anonymous** + **Pollinations** | **keyless routes** — no signup, already measurable |

## 5. Recommended actions (operator's call, nothing applied here)

1. **Pollinations — one toggle, zero credentials.** `PATCH /api/keys/59 {"enabled":true}` and
   enable **one** row (e.g. 109 `openai-fast`), then verify through the router. Do not enable
   all 15: the free service publishes no rate limit, so a single row is the controlled test.
2. **Kilo anonymous — a custom key with a placeholder token.** Register
   `https://ai-gateway.kilo.ai/api/v1` with `sk-no-key` and the two verified ids; the gateway
   ignores the header. Treat it as an overflow route, not independent supply.
3. **SenseNova — sign up if email verification is acceptable.** Then the standard four tests
   (listing, one completion, one tool call, ~60k context) before any row is enabled.

## 6. Bottom line

The durable no-card tier is already covered; new *signup* supply is thin and hermes has the
four best names. The unexploited axis was anonymity, and it produced two live routes the fleet
either already owns (Pollinations) or can reach in one POST (Kilo's anonymous gateway) — both
with real completions, the Kilo one with working tool calls and `cost: 0`. The honest limit of
this round: three calls per keyless route is a liveness proof, not a quota measurement, and
neither keyless service publishes a rate limit that could be checked.
