# SenseNova signup checklist and validation plan — 2026-12-07

SenseNova (SenseTime) is the only unkeyed provider this round that publishes a **standing**
free tier rather than a promotional credit. It is not in the fleet: no `sensenova` platform,
and no host matching `sensenova` among the 53 custom keys.

## 1. What is published

| Fact | Value | Source |
|---|---|---|
| Base URL | `https://token.sensenova.cn/v1` (mainland) · `https://token.sensenova.ai/v1` (international) | vendor docs |
| Plan | Token Plan **Free · public beta, ¥0/month**; paid Lite/Pro "coming soon" | sensenova.cn/token-plan |
| Limits | **1,500 requests per model every 5 hours**, up to 20 API keys | token-plan page |
| Free models | `sensenova-6.8-flash-lite` (text+vision); `sensenova-u1.6-lite` / `u1-fast` (image) | docs |
| Gate | account + identity verification — **phone** on `.cn`, **email** on `.ai` | docs |
| Live check | both hosts `/models` and `/chat/completions` → `401 {"code":16,"Authorization Not Found"}` | this round |

## 2. Signup checklist

1. Decide the region: `.ai` if email verification is acceptable, `.cn` only if a mainland
   phone number is available. Do not use a number that is not yours.
2. Create the account at `platform.sensenova.ai` (intl) or `platform.sensenova.cn` (CN).
3. Complete verification. The free Token Plan is listed as active during the beta; there is no
   card step documented.
4. Console → API Keys → create one key beginning `sk-`. **Stop at one key.** The 20-key cap is
   an account-level allowance, not a way to multiply the 1,500-request window.
5. Record only the masked form (`sk-…last4`) and the creation time. Do not paste the key into
   chat, a commit, a log, or an argv. Hand it over through the same channel as the Dahl key.
6. Note the beta has **no published end date** and no published numerical token allowance —
   the limit is requests, per model, per 5-hour window.

## 3. Four tests to run the moment a key exists

These are the same four the fleet used for apertis and Dahl, in the same order. Rows stay
disabled until all four pass.

| # | Test | Pass condition | What it catches |
|---|---|---|---|
| 1 | `GET /v1/models` with the key | 200; capture the exact ids the key can see | catalogue drift; a beta key that lists nothing |
| 2 | One 16-token completion on `sensenova-6.8-flash-lite` | 200; response `model` matches the requested id; `usage` present | alias rows; provider-asserted id mismatch |
| 3 | One tool call, `tool_choice=required`, `get_weather {"city":"Paris"}` | 200; `finish_reason=tool_calls`; correct args | tool support — the fleet's main use |
| 4 | Escalating context 8k → 32k → 60k with a buried needle | 200 at each step; `usage.prompt_tokens` confirms it read the prompt; needle retrieved | context claims, which is where Pollinations failed |
| 5 (extra) | 3 rapid calls inside one 5-hour window | observe headers or 429 to learn the real rate shape | whether "1,500 per model per 5 hours" is per key or per account |

Only after 1–5: register with
`POST /api/keys/custom {"baseUrl":"https://token.sensenova.ai/v1","apiKey":"<key>","label":"sensenova","models":[{"model":"sensenova-6.8-flash-lite"}]}`,
then enable **one** row and verify with `POST /api/models/{id}/test`.

## 4. Known risks to carry into the ledger

- **Beta, not a contract.** The allowance can change or end without notice; treat it as
  overflow, not a standing route.
- **Per-model 5-hour window.** Bursty agent work will hit it; there is no published token
  count, so the failure mode will be a 429, not a balance readout.
- **CN hosting.** If the key is minted on `.cn`, latency and data-residency differ; the
  mainland console asks for a phone number.
- **No tool claim yet.** Nothing on the vendor's pages states tool calling for the free model;
  test 3 exists because of that, not despite it.

## 5. Why it still ranks first

Every other unkeyed name this round either needs a card (Cerebras trial, Nebius, Scaleway),
is a one-time credit (Synap402 seven days, HPC-AI $2), or has no standing tier at all
(Kado, Qiniu campaign to 2026-12-31, FreeInference unpublished). SenseNova publishes a zero
price and a real request window, and the endpoint is live and demanding a key — which is the
only thing a signup can fix.
