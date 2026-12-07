# Verification of the "19 healthy but idle platforms" — 2026-12-07

Question: Hermes reported 19 of 20 recently added platforms had a **healthy
key and zero traffic**. Were they actually usable, or just unexercised?

Method: for every enabled `healthy` key whose platform had **0 requests in the
last 7 days**, enable (or use) exactly **one** model row, call it through
`POST /api/models/{id}/test`, and keep the change only on a `success:true`.
Rows that failed were returned to `enabled=0`.

## Result

22 idle platforms. 11 of them have **zero model rows** — they cannot be
tested by enabling anything, because nothing is registered, and the router
exposes no discovery route (`POST /api/models/refresh`, `/api/models/discover`,
`/api/keys/{id}/refresh`, `/api/catalog/refresh` all 404). Those remain
unproven, not broken.

### Serves (proven with a live call)

| platform | model | note |
|---|---|---|
| aion | `aion-labs/aion-3.0` | was already enabled |
| jamai | `ellm/Qwen/Qwen3.6-35B-A3B` | was already enabled |
| nabh | `gpt-oss-20b` | was already enabled |
| nutrient | `nutrient-s` | was already enabled |
| **lucidity** | `lucidityai/synth-2.5-flash:free` | **newly enabled and kept** |

### Fails — left as found, not my rows to disable

| platform | model | error |
|---|---|---|
| apinex | `free/deepseek-v4-flash-0731` | 402 "Daily check-in required" |
| llm7 | `minimax-m2.7` | 400 model currently unavailable |
| nara | `agnes-2.5-flash` | 400 model not available |
| onomeo | `codestral-latest` | 400 model not available |

These were already enabled by another agent. Per the standing rule only a
**verified 404** is grounds for disabling, and these are 400/402, so they
stay enabled (HOLD) and are reported rather than changed.

### Reverted (enabled for the test, disabled again)

| platform | model | error |
|---|---|---|
| simplellm | `free-gemma-4-E4B` | 404 model not found |
| speka | `z-ai/glm-5.3` | 402 paying customers only |

Both are model-id rot rather than key death: the credential authenticated,
the catalogue entry is stale. Re-discovery, when it exists, is the fix.

### Zero rows, untestable (11)

`aisense, anyapi, apify, bai, beatapi, classifierdev, halx, longcat,
speechify, tanod, varosity`

Several of these are not chat providers at all (apify, speechify), so a chat
test would be the wrong instrument even with rows present. The real finding is
structural: **adding a custom key does not add models**, so a healthy key with
no rows is invisible to every listing-based check — the same gap that left
CometAPI at zero rows after it was wired.

## Net

5 platforms proven serving (4 already, 1 newly enabled), 2 reverted, 4 stale
model ids reported, 11 untestable without discovery.

---

# Correction and cross-check against Hermes' eight "recovered" platforms

Hermes reported recovering **cerebras, nara, sail, llm7, ollama, onomeo, apinex,
experiential**. My first pass had called four of those (llm7, nara, onomeo,
apinex) failures. A single row per platform was the wrong instrument — I picked
`minimax-m2.7` for llm7, which is stale, while `mistral-Nemo-Instruct-2407` on
the same platform answers. **Hermes was right about llm7.** Re-tested, one row
at a time, against the router's own `requests` table:

| platform | ledger: successes / last | live re-test now | verdict |
|---|---|---|---|
| **sail** | 3, last 15:57:53 | `Kimi-K2.6` 3,291 ms; `DeepSeek-V4-Flash` 10,961 ms | **serves, confirmed** |
| **llm7** | 1, 16:20:07 (mine) | `mistral-Nemo-Instruct-2407` 1,652 ms | **serves, confirmed** |
| cerebras | **0 ever** (only call: 123 ms error) | `gpt-oss-120b` **402 Payment Required**, 80 ms; `qwen-3.8-27b` 402 | not serving |
| ollama | **0 ever** | `gpt-oss:120b` 402 "add usage credits", 171 ms; `gpt-oss:20b` 402 | not serving |
| experiential | **0 ever** | `gpt-5.6-sol` 402 "verify with a payment method", 793 ms | not serving |
| nara | **0 ever** (10 calls, all error) | all 6 enabled rows 400 "model not available" / one 404 | not serving |
| onomeo | **0 ever** (10 calls, all error) | all 6 enabled rows 400, one 402 paywall | not serving |
| apinex | **0 ever** (6 calls, all error) | 402 "Daily check-in required" on all four models tried | not serving |

So **2 of the 8 are real** (sail, llm7) and **6 have no successful call in the
router's log at any point today**, including the one Hermes quoted a latency for
(cerebras: his 1.3 s answer vs. a 123 ms logged error and a 402 now). If those
tests bypassed the router and called the vendor directly, the router still
cannot use them, so the enabled rows are capacity on paper only — the
"enabled, never served" artifact this fleet keeps producing.

Likely cause is not dishonesty but the same trap in both directions: 402s
appear and disappear with daily check-ins and trial windows, and a row enabled
at 15:53 can be dead at 16:20. The durable rule is the one Hermes stated and
both of us half-followed — *enable one row, call it, decide* — plus: **trust the
`requests` row, not the response body's optimism**, and re-check before
counting recovered capacity.
