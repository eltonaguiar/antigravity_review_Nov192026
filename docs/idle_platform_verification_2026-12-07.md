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
