# Ten simultaneous working calls — measured, and the recipe, 2026-12-07

**Answer: yes, 10/10 is achievable, in 5.2 s for agent-sized work.** The constraint was never
concurrency; it was that a batch was being aimed at routes whose free key pools were already
paused, with no per-call failover.

Harness: `diag/ten_parallel_2026-12-07.py`, `diag/ten_parallel_load_2026-12-07.py`,
`diag/ten_parallel_runner_2026-12-07.py`. Raw: `diag/ten_parallel_*.json`.

## 0. Two things that make a naive test lie

1. **Response cache.** The router has a `response_cache`. Twenty identical prompts can all
   "succeed" off one upstream call. Every call here carries a unique nonce, so no result can be
   a cache hit.
2. **Auth surface.** `POST /v1/chat/completions` rejects the desktop-session token with
   `401 Invalid API key`. The client key is `settings.unified_api_key` in `freeapi.db`; the
   scripts read it from the DB and never print it. `POST /api/models/{id}/test` is the other
   usable surface, but it only does short prompts.

## 1. Establish a working set first (sequential, 16 candidates)

12 of 16 candidates served a 16-token reply. Four did not:

| Candidate | Failure |
|---|---|
| bazaarlink `qwen/qwen3.7-flash:free` | 429 |
| electronhub `gpt-4o-mini` | 502 |
| siliconflow `MiniMaxAI/MiniMax-M3.1-Flash` | 429 after 45 s |
| unorouter `glm-5.3:free` | 502 after 31 s |

An enabled row in the DB is not a working route. This step is mandatory.

## 2. Ten at once — the baseline question

| Test | Result |
|---|---|
| **10 simultaneous, one call per distinct model** | **10/10, wall 4.3 s**, latencies 1.1–4.3 s |
| **10 simultaneous, all on ONE model** (groq `openai/gpt-oss-120b`) | **10/10, wall 3.0 s** |

Concurrency is not the bottleneck. Ten parallel calls to one healthy free model passed.

## 3. Under real load — where it breaks

| Phase | Result | Failure |
|---|---|---|
| A1 repeat 10-way | 10/10, 24.7 s | — |
| A2 repeat 10-way | 10/10, 15.2 s | — |
| A3 repeat 10-way | **8/10**, 5.4 s | codestral 502 upstream; septor 429 "36 keys are paused" |
| B 10-way, 200-token outputs | **8/10**, 23.6 s | same two routes |
| C 10-way, ~8k-token prompts (7,213–7,526 tokens read back) | **9/10**, 6.9 s | septor 429 |
| D 20-way over 12 models | **17/20**, 31.2 s | codestral 502/429 ×2, septor 429 |

Two facts fall out:

- The failures are **route health**, not the batch: the router itself reports *"36–44 keys are
  paused by provider free limits, and the first comes back in under a minute."* A 429 here is a
  platform-wide pool pause.
- **Agent-sized context is fine at 10-way**: 9/10 with 7.2k-token prompts, 6.9 s. The one
  failure was the already-paused route.

## 4. The recipe that gives 10/10 — stable pool + per-call failover

Rule 1: use only models that just answered. Rule 2: when a job's route fails, re-issue **that
job** on another model from the pool (3 attempts). The batch then returns ten working answers
even when two routes are stale.

| Mode | Result | Wall |
|---|---|---|
| burst, 16-token replies | **10/10** | 28.3 s (one slow queue) |
| burst, 200-token outputs | **10/10** | 8.5 s |
| **burst, ~7.2k-token prompts** | **10/10** | **5.2 s** |
| **stagger, 10 s apart** (your fallback) | **10/10** | 90.9 s |

Staggering works but is unnecessary: the same 10/10 costs 5.2 s in burst versus 90.9 s
staggered. Failover, not phasing, is what removes the failures. Use stagger only if a provider
is known to punish bursts.

## 5. Tool calls: the stricter bar, also 10/10

Agentic work needs `tool_calls`, not text. A naive pool gives **7/10**:

- one route 502 upstream;
- two routes returned **HTTP 200 with no `tool_calls`** despite `tool_choice=required`.

So `models.supports_tools` is not trustworthy per call. Re-probing each candidate with a real
tool request produced an 11-model tool-verified pool:

`openai/gpt-oss-120b`, `gemini-2.5-flash-lite`, `nvidia/nemotron-3.5-lightning:free`,
`agnes-2.5-flash`, `command-r7b-12-2024`, `sensenova/sensenova-6.8-flash-lite`,
`@cf/mistralai/mistral-small-3.1-24b-instruct`, `nvidia/nemotron-3.5-lightning-30b-a3b`,
`qwen/qwen3.7-flash:free`, `glm-5.3:free`, `openrouter/free`.

With failover over that pool: **10/10 tool calls, 14.1 s, 3 failovers**, every one
`get_weather {"city":"Paris"}`.

## 6. Why earlier 6-at-once batches died

The failure mode reported earlier ("6 at once saturate per-model free quotas") is consistent
with everything here: a batch of children sharing a small set of model ids consumes one paused
pool repeatedly. The fix is not fewer children; it is (a) more distinct model ids in the pool,
(b) per-call failover, and (c) re-measuring the pool before the batch. Ten works.

## 7. How to run it

```
python diag/ten_parallel_runner_2026-12-07.py --mode burst --n 10                     # 16-token
python diag/ten_parallel_runner_2026-12-07.py --mode burst --n 10 --max-tokens 200   # real output
python diag/ten_parallel_runner_2026-12-07.py --mode burst --n 10 --ctx 12           # ~7.2k prompts
python diag/ten_parallel_runner_2026-12-07.py --mode stagger --n 10 --phase 10       # phased
```

Exit code is 0 only when the batch is a full 10/10. JSON written per mode under `diag/`.

## 8. Limits of this evidence

- Context tested to ~7.5k prompt tokens at 10-way, not 60k. The 60k test exists only for a
  single anonymous Kilo call.
- Free quotas drift minute to minute; the pool must be re-measured before a batch, and a
  `429 ... keys are paused` means wait rather than add workers.
- 20-way degraded to 17/20, so 10 is the demonstrated depth, not a ceiling guarantee.
- These are `/v1/chat/completions` calls through the local router. Nothing here proves the same
  depth for streaming or for tool-result round-trips.
