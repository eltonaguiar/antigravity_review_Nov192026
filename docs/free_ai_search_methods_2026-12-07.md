# Free-AI search methods — handoff for hermes, 2026-12-07

Purpose: another seat should be able to reproduce this round, or take a *different* route,
without re-deriving the rules. Everything here is what was actually run, not a plan.

## 1. The probe ladder (this is the part worth copying)

A listing is not an entitlement. Each rung costs seconds and eliminates a different failure.

| Rung | Call | What a pass proves | What a pass does NOT prove |
|---|---|---|---|
| 0 | DNS + `GET https://<host>/` | host exists | nothing about inference |
| 1 | `GET <base>/models` with no auth | catalogue public | that you may call it (SambaNova: 200 listing, 402 chat) |
| 2 | one 16-token chat, **dummy bearer** `sk-free-probe` | a key is optional | that a *stored* key works |
| 3 | same chat with **no `Authorization` header at all** | a truly keyless lane | that FreeLLMAPI can use it (see §2) |
| 4 | tool call, `tool_choice=required` | tool support | tool quality |
| 5 | escalating context 0.7k → 4k → 8k → 34k → 60k, read `usage.prompt_tokens` back | real context, not a claim | 1M claims (only tested to 60k) |
| 6 | back-to-back calls | the actual limiter | burst behaviour at scale |
| 7 | `POST http://127.0.0.1:31415/api/models/{id}/test` with a desktop-session token | the **fleet** can use the row | long context (the test is short) |

Rung 3 is the one that changed the outcome this round: `ai-gateway.kilo.ai` returns 200 with
no header, but **401 the moment any `Authorization` is present**. FreeLLMAPI's `custom` key
path always sends one, so the route is unwireable even though it is fast and has a 1M context.
A curl test that simply omits auth would have missed that completely.

## 2. Decision rules the fleet should keep

1. **Catalogue ≠ entitlement.** Only a chat completion settles free access.
2. **Test the header the router will actually send**, not the one that makes curl easiest.
3. **Measure context upward** with `usage.prompt_tokens`; a row that claims 1M and 413s at 4k
   is worse than no row, because it makes the model table lie.
4. **Measure the limiter.** Pollinations is 1 reply / 45 s — that alone disqualifies it,
   whatever the latency says. OVH anonymous was already 429 on the first call.
5. **Served model must equal the stored id.** Pollinations served `gpt-oss-20b` for both
   `openai` and `openai-fast`.
6. **Dedupe on platform AND base_url.** Platform keys store `base_url` NULL, so host-only
   dedupe under-reports coverage and platform-only dedupe over-reports "new".
7. **Same vendor ≠ independent supply.** Kilo's anonymous lane and the fleet's kilo key are
   one outage domain.

## 3. Search vectors used, in order of yield

1. **Tracker pages read directly** (higher yield than search engines, because they mark
   keyless lanes and broken offers explicitly):
   - `https://mvalentsev.github.io/awesome-free-ai-coding` — 123 tiers; labels rows
     "no key" and "Does not work as published"; ships `llms.txt`, `configs/opencode.json`
     and `configs/free-llm.env.example`, which encode base URLs for keyless endpoints.
   - `https://llmlatency.dev/free-llm-api` — the seven "standing free, no end date" names
     and TTFB; this is where SenseNova came from.
   - `https://freellm.today/`, `https://llmperks.com/providers`, `https://free.branolabs.com/`
     — cross-check for card requirements.
2. **Search-engine queries** (exact strings used):
   - `free LLM API no credit card December 2026`
   - `new free AI inference provider free tier 2027`
   - `free API keys LLM no signup anonymous OpenAI compatible`
   - `SenseNova free API tier base URL compatible-mode`
   - `Kilo AI gateway anonymous free models 200 requests per hour`
3. **Repo harvest** — `tools/scan_providers.py` pulls READMEs via
   `gh api repos/<owner>/<repo>/readme` for six tracker repos and extracts hosts, then probes
   `/v1/models`, `/api/v1/models`, `/openai/v1/models`.

## 4. Routes not yet taken (where I would point a second seat)

These are unexplored, not disproven. Each is a different discovery mechanism from mine.

- **GitHub code search for base URLs.** Query `"base_url" "https://" "/v1"` plus
  `"stream": true` in repos updated in the last 30 days. New SDKs name their gateway before
  trackers list it. `gh api search/code` with a token is the fast path.
- **Package registries.** New PyPI/npm packages in the last 30 days that wrap an
  OpenAI-compatible endpoint; `pip index`/`npm search` then read the README for the host.
- **`llms.txt` and machine-readable configs** from the tracker repo — cheaper and more
  complete than scraping HTML, and less likely to be cached stale.
- **The app's own adapter list.** `app.asar` read-only: every platform adapter the FreeLLMAPI
  binary ships is a supply map. Enumerate adapters, then check which have no `api_keys` row —
  that is the fleet's own gap list, independent of any tracker.
- **Hugging Face model cards.** "Inference Providers" widgets name gateways per model and
  update before general free-tier lists.
- **Browser-authenticated pricing *and terms* passes.** Hermes already does pricing; the terms
  page is where "no key required" and "anonymous lane" are stated or denied.
- **Certificate transparency.** `crt.sh` for hosts under known inference domains
  (`*.kilo.ai`, `*.dahl.global`, `*.sensenova.*`) to catch new API subdomains.
- **Discord-issued proxies** (voidai/mnn/navy/zukijourney class). High churn, low durability;
  the fleet already carries several. Only worth it for unique ids, never for capacity.
- **Rate-limit archaeology.** For every keyless route, find the published limiter first; a
  route at 1/45 s is not worth a probe ladder.

## 5. What to hand back

For each candidate: host, base, auth shape (none / dummy / real), served model, context
actually measured, limiter actually measured, tool result, and the rung where it failed.
A candidate that fails rung 2 or 3 should not reach the fleet at all — and this round's two
"discoveries" both stopped there for opposite reasons: one had no header requirement the
router could meet, the other had no usable context or rate.
