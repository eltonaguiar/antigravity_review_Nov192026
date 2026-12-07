# Free provider shortlist — round 11/12, 2026-12-07

Round 10 named three card-free additions (Dahl, CrowLLM, Sarvam) and gated four others.
This round did two things: it wired **Dahl** with a real credential, and it re-probed the
whole shortlist plus the next tier of providers, keyless, to separate "live host" from
"already held" from "worth a signup".

Method: unauthenticated `GET <base>/models`. A 401 proves the host is live and gated; a 200
proves the listing is public. Neither proves a free allowance — that is the SambaNova lesson
from §3k. Nothing below was concluded from a status code alone.

## 1. Dahl — wired, not new model coverage

| Model id | Dry run (13:20Z) | Live run (13:24Z) | Documented curl shape (13:33Z) |
|---|---|---|---|
| `MiniMaxAI/MiniMax-M2.7` | 402 "available tokens exhausted" | 200, 2.4 s | 200, 15.3 s |
| `deepseek-ai/DeepSeek-V4-Flash-0731` | 402 | 429 `model_concurrency` | 429, 0.18 s, Retry-After |
| `zai-org/GLM-5.3-Flash` | 200 | 429 `model_concurrency` | 200, 4.1 s |

Registered as `custom` key **163** (`https://inference.dahl.global/v1`), rows **6564 / 6566 /
6567**, all `enabled=1`. Fleet enabled rows 5,575 → 5,578.

Read the flip-flop correctly: the three ids did not change entitlement between runs. Dahl's
free tier admits free accounts **behind paid accounts** into a shared concurrency pool, so a
different model is briefly available on each attempt (`429` body names which one). The `402`
seen on the first pass is the same free pool reported differently, not a per-model budget of
zero — do not encode it as "MiniMax has tokens, GLM does not".

Consequence: these three ids are **not new coverage**. `custom/108` (`proxy.gonkabroker.com`,
Gonka) already serves the same three ids with all three rows enabled. Dahl's value is a second
independent credential on the same decentralised pool, which raises the chance one of them is
admitted during a wave — and it costs nothing to hold.

Credential handling: passed only through `DAHL_API_KEY`, never argv; the integrator clears it
after the run and writes `maskedKey` only. The abort path was proved earlier with a dummy key
(3/3 `401`, exit 1, no router writes).

## 2. Signup shortlist — not keyed here, host live, card-free

Ranked by what a signup actually buys. "Fleet" means no `api_keys` row exists for the platform
**and** no custom key points at its host.

| # | Provider | Base URL | Free allowance (vendor docs) | What it adds | Risk |
|---|---|---|---|---|---|
| 1 | **FreeInference** (Harvard MadSys) | `freeinference.org/v1` | "generous", unpublished; email, no card | `glm-5.3-flash`, `qwen3.6-35b`, `deepseek-v4-flash`, `bge-m3` (4 ids, live 200) | quota unpublished; research lab → no private data |
| 2 | **Qiniu Conatus** | `openai.qiniu.com/v1` | campaign to 2026-12-31 | 95 ids: `doubao-1.5-pro-32k`, `kimi-k2`, `glm-4.5`, `qwen3-vl-30b-a3b-thinking` | CN signup may need phone; campaign ends in 3 weeks |
| 3 | **Kado** | `api.kado.so/v1` | 1,000 req/day/end user, 60 RPM | `kado`, `kado-overflow` (router-of-routers) | opaque upstream; 2 ids only |
| 4 | **Synap402** (Linkrra) | `synap402.com/v1` | 100k tokens/day **first 7 days**, 50 req/day | 17 ids incl `meta/muse-glimmer-30b`, `gpt-oss-20b` | trial, not a standing free tier |

**FreeInference is the standout**: it is the only one whose free allowance is described as
standing rather than promotional, and this fleet already carries two `freeinference` catalogue
rows — one of them **enabled** (`id 1201`, `deepseek-v4-flash`) with no key behind it. That row
can never route today. A signup would light up a row that is already switched on, which is the
cheapest possible integration.

## 3. Rejected this round, with the reason

| Provider | Probe | Why not |
|---|---|---|
| Hanzo AI | 200, **no model list** | `/models` answers without a body; Kimi K3.1 Pro dropped from free on 2026-12-02 |
| Felo API | **500** | docs advertise 20 $0 models; the endpoint is erroring today |
| Friendli AI | **404** on `/v1/models` | GLM 5.3 / 5.2 left the free tier on 2026-11-29 |
| CrowLLM | 200, **170 ids** | still no key; earlier scan said 43 free ids — the listing is far larger, but the 10 RPM free cap is unchanged |
| Sarvam | 200, **2 ids** | still no key; listing is smaller than the earlier report implied |
| HPC-AI, Tencent, Scaleway | 401 | auth-gated as at round 10; HPC-AI key was refused 401 by the vendor (hermes) |

## 4. A dedupe correction that matters for future scans

The round-12 probe first reported 13 "not in fleet" hosts. That was wrong for most of them,
because **platform-level keys store `base_url` as NULL** — the URL comes from the platform
adapter, not the row. Host-only dedupe therefore under-reports coverage.

Already keyed, by `api_keys.platform` (not by host): `agnes` 17, `bazaarlink` 32, `inferbase` 48,
`llm7` 64, `novai` 68, `opencode` 74, `orcarouter` 41, `sealion` 104, `siliconflow` 86,
`typhoon` 92, `zhipu` 95, `zro` 71, `anyapi` 20.

Any future uniqueness check must join on **both** `api_keys.platform` and `api_keys.base_url`.
The earlier round-10 scan used platform names only and the round-12 draft used hosts only; each
one alone produces false "new" candidates.

## 5. What was not done

- No account was created for any provider here: every signup is browser-side and several are
  behind Cloudflare or phone verification.
- Free-tier limits are vendor-published, not measured. Dahl's 100M grant and the 429 boundary
  are the only numbers this round measured directly.
- No free-row was enabled from a listing alone.
