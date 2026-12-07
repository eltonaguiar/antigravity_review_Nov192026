# Free AI provider due diligence — 2026-12-07

Scope: find free providers that are **not already in the FreeLLMAPI fleet**, with
generous limits and free models, and verify what each one actually requires. This
continues the round-9 analysis and is read-only with respect to the fleet: no keys
were revealed, no rows were added or toggled, and no live credential was used.

Inputs re-checked, not trusted:

- `docs/provider_scan_latest.json` (81 hosts scanned 12:15Z today)
- `docs/providers_new_scan.json` (23 provider notes, 10:59Z)
- `docs/providers_verify.json` (19 verifier rows)
- vendor pages, official docs and three independent free-tier trackers dated
  2026-11-19 → 2026-12-07
- live `GET /v1/models` on 24 candidate endpoints (no key) — `diag/free_provider_probe_2026-12-07.json`
- the fleet itself, read-only (`freeapi.db`): platforms, keys and **custom base URLs**

## 1. Inventory baseline

| Fact | Value |
|---|---|
| Platforms with a key | **100** (144 keys) |
| Platforms with model rows | **76** |
| Catalogue-only platforms (models, no key) | **6** — aclide, freeinference, radeon (AMD), volcengine, waterfall, xfyun |
| Distinct `base_url` hosts | 48 |
| Custom keys / hosts | 51 keys on **47 hosts** |

The last row matters more than the other four: a provider that is "not a platform"
can still be fully wired in through `platform='custom'` + `base_url`. Any uniqueness
check that only compares platform names will produce false positives — and the
12:15Z scan does exactly that (`already_held` is platform-name only).

**Six of the 13 hosts the scan flagged as "signup needed" already have custom keys:**
apertis (317 model rows), voidai (93), tokeness (73), atessa (11), glm5.app (16),
yingsuan (3). Also already keyed: SambaNova (4 rows, 0 enabled), DeepInfra (135 rows,
0 enabled), Alibaba Model Studio intl / dashscope (94 rows, all enabled), Nous (402),
Hyperbolic (36), Vercel AI Gateway (376), Together (0 rows, key enabled).

## 2. Claims that did not survive re-checking

| Claim in the scan/verifier | Measured 2026-12-07 | Consequence |
|---|---|---|
| "Nebius: free key without payment" | Official billing doc: **billing account mandatory, requires a bank card**; US$1 trial, 30 days | Not free-without-payment; auto-charge risk |
| "Hetzner: free while experimental" | Free experiment **ends 2026-12-08** (tomorrow); free Qwen models are not in the paid product | Time-limited; cannot be a fleet supplement |
| "GitHub Models: unknown" | **Retired 2026-07-30**; playground, catalogue, inference API and BYOK all gone | Dead |
| "Together: unknown" | **No free trial**; US$15 minimum first purchase | Paid only |
| "Chutes: free tier ended" (verify) | Correct: **no free tier since 2026-03-15**, despite a public `/v1/models` answering 200 | A 200 catalogue is not free quota |
| "AI21: $10 trial" | Jamba, Maestro and File Library APIs **retired 2026-08-09**; `GET /studio/v1/models` → `{"data":[]}` | Dead |
| "Upstage: $10 trial" | Sign-up credit no longer published; Solar Pro 4 free window ended 2026-08-11; institutional grant only | Not usable self-serve |
| "AMD Token Factory / FreeInference / Volcengine" as new | All three are **already platforms** (radeon 2 enabled, freeinference 1 enabled, volcengine 12 disabled) | Already covered |

## 3. Verdict

### Add — unique, no card, real free allowance

| Provider | Free allowance | Requirements | Endpoint / models | Risks |
|---|---|---|---|---|
| **Dahl Inference** | **100,000,000 tokens once per account** (largest grant found); extra keys do not add tokens | Username + fingerprint, **no email, no card**. Signup is **browser-only** (Cloudflare check); key starts at **0** and tokens must be allocated in `/account` | `https://inference.dahl.global/v1`, OpenAI-compatible; public `/v1/models` 200; MiniMax M2.7, DeepSeek V4 Flash, GLM-5.3 Flash, Qwen 3.8 Flash | Grant **burns after 7 days without a request**; ToS bans automated account creation; inference runs on Gonka GPU providers, so prompts leave the vendor |
| **CrowLLM** | Free plan: **170 ids in the public listing on 2026-12-07** (round-10 note said 43 zero-priced), **10 req/min**, no trial timer, no card | Account via GitHub / Google / Discord; key from dashboard | `https://crowllm.com/v1`, OpenAI-compatible; public catalogue | Aggregator, not a vendor; low request ceiling, no burst headroom; tracker still calls it "provisional" |
| **Sarvam AI** | **₹100 credits, never expire**; 50 req/min (60 for Sarvam-105B) | Verified signup, no card documented; commercial use allowed | `https://api.sarvam.ai/v1`, OpenAI-compatible; public `/v1/models` 200; sarvam-105b 128K + Indic STT/TTS; public listing showed 2 ids on 2026-12-07 | Small absolute value (~US$1.2); trains on content unless opted out; INR-denominated |

> **Round-11 update (2026-12-07 13:40Z).** Dahl is no longer a proposal: key 163 was wired with
> three rows enabled (`MiniMax M2.7`, `DeepSeek V4 Flash`, `GLM-5.3 Flash`). The 402 seen on first
> contact is not a per-model budget — the three ids move between 402, 429 and 200 inside one shared
> free concurrency pool that admits paid accounts first. `custom/108` already serves the same three
> ids, so Dahl adds a second credential, not coverage. CrowLLM's public listing carries **170** ids,
> not 43; Sarvam's carries **2**. Next signup shortlist (no key yet, host live, card-free):
> FreeInference (Harvard MadSys, `freeinference.org/v1`), Qiniu Conatus (`openai.qiniu.com/v1`, 95
> ids, campaign to 2026-12-31), Kado (`api.kado.so/v1`), Synap402 (`synap402.com/v1`, 7-day trial).
> Everything else in the next tier is already keyed at platform level — note that platform keys
> store `base_url` NULL, so dedupe must join on platform name **and** base URL. Full detail:
> `docs/free_provider_shortlist_2026-12-07_round11.md`.

### Conditional — real but with a gate

| Provider | Free allowance | Gate |
|---|---|---|
| **Tencent TokenHub** | 1M tokens **per language model**, valid up to 1 year, many models (DeepSeek V4, GLM-5.x, Kimi K2.6, MiniMax M3, Hy4) | Tencent Cloud account + **real-name verification**, and **US$10–30 is frozen** from the balance on claim — a de facto payment gate. Base: `tokenhub.tencentmaas.com/v1`; legacy `api.hunyuan.cloud.tencent.com/v1` still 401s. Intl page says 90 days where the CN page says 1 year |
| **IBM watsonx.ai Lite** | **300K tokens/month, renewing**, 2 req/s, 20 CUH/month; Granite / Llama / Mistral | IBM Cloud account with **card for identity**, and the API is **not OpenAI-shaped** (`{region}.ml.cloud.ibm.com/ml/v1`, IAM token exchange) — needs an adapter |
| **Scaleway Generative APIs** | **1M tokens once** + 60 min Whisper; EU/Paris | Card + KYC for the published rate limits; one-time bucket, not a tier |
| **HPC-AI Model APIs** | US$2 signup (US$4 with invite `HPCAI-MAPI`), 5 req/min per model | Account; tiny credit |

### Do not add

- **Nebius** — card mandatory, US$1 / 30 days, auto-charge.
- **Hetzner** — free experiment ends 2026-12-08; paid product swaps the models.
- **AI21**, **GitHub Models**, **Together**, **Chutes**, **Upstage**, **Fireworks**,
  **Novita**, **Hyperbolic**, **DeepInfra** — retired, paid-only, trial-only, or no
  documented free allowance.
- **VoidAI / MNN / NavyAPI / zukijourney** — unofficial Discord-issued proxies. The
  fleet already carries several of this class (voidai 93 rows, mnn 72, navy 104); adding
  more increases ToS and availability risk without new model coverage.
- **AgentRouter / FlowBarAI / SuperApp / Tokeness-style gateways** — 401 gates with no
  published free terms. Not recommendable without reading their terms and testing an
  account.

## 4. Cheaper than a new signup

Before onboarding any vendor, look at credentials already in the fleet:

| Key | Host | Rows | Enabled | Note |
|---|---|---|---|---|
| custom/134 | api.sambanova.ai | 4 | **0** | **Probed 2026-12-07: 402 on all 4 models** — "A payment method is required". Keyed, but not on a free plan |
| custom/158 | api.sambanova.ai | 0 | key disabled | **Probed: 401 `invalid_api_key`** — dead credential, not a duplicate |
| custom/125 | api.deepinfra.com | 135 | **0** | DeepInfra key disabled; no documented free tier anyway |
| custom/118 | dashscope-intl | 94 | 94 | Alibaba Model Studio 1M-token/model quota already in use |
| custom/161 | api.together.xyz | 0 | key enabled | No free tier; nothing to route |

**Probe result (2026-12-07, provider-direct): closed.** All four rows returned
`402 payment_required` on `api.sambanova.ai`; the second credential (158) returns
`401 invalid_api_key`. `/v1/models` answers 200 without auth, so its model list is
public and proves nothing about a credential. Nothing here is enabled, and the
published "ongoing card-free 20 RPM" tier does not apply to these two keys.
Evidence: `diag/sambanova_134_probe_2026-12-07.json`.

## 5. Integration notes (if an addition is approved)

- All four recommended providers are OpenAI-compatible at `…/v1`, so the path is the
  same as the existing custom keys: create a `custom` key with the base URL, import the
  ids from the provider's `/v1/models`, then enable rows one at a time.
- Do not trust marketing model ids: Dahl rotates its catalogue and says to read
  `/v1/models`; CrowLLM's free shelf rotates as well.
- Dahl's grant is per account and burns on 7 days of inactivity — it is a bridge, not a
  permanent tier. Do not build a standing route on it without a keep-alive.
- Keep card-gated providers out unless the operator already holds the account; adding a
  card to reach US$1 of credit is a bad trade for a free-router fleet.

## 6. Bottom line

The fleet already covers almost every durable no-card free tier (Gemini, Groq,
OpenRouter, Cloudflare, NVIDIA, Z.ai, Cerebras, Cohere, ModelScope, Requesty,
SimpleLLM, Typhoon, Navy). Genuinely new supply is scarce and mostly one-time:

1. **Dahl** — 100M tokens, unique models, no card. Best single addition.
2. **CrowLLM** — ongoing 10 RPM across 43 free ids. Best breadth addition.
3. **Sarvam** — never-expiring ₹100 + Indic speech. Niche, cheap to hold.
4. **Tencent TokenHub** — 1M tokens/model/year if a real-named account already exists.
5. Otherwise, **probe a vendor's no-key `/v1/models` first** — but remember SambaNova's
   answers 200 publicly while chat is 402, so only a chat completion settles free access.
   `custom/134` was probed and is **not** a free pool (402 on all 4 rows).
