# Key wiring audit — five operator-supplied credentials, 2026-12-07

Five keys were supplied. Two were already in the fleet, one was already in as an embeddings key,
and two cannot serve. **No duplicate key rows were created**, and no key material was printed,
logged or committed.

Method: reveal the stored credential through the router, hash it in memory, compare to the
supplied string (SHA-256, nothing printed but the verdict), then test the provider directly and
through `POST /api/models/{id}/test`.

## 1. Result table

| # | Provider | Supplied key | Fleet state | Verdict |
|---|---|---|---|---|
| 1 | **CometAPI** `api.cometapi.com/v1` | `sk-yGIp…7vaC` | key **166**, `custom`, `inference_verified` | **already wired — identical** |
| 2 | **Sarvam** `api.sarvam.ai/v1` | `sk_u304…YgwV` | key **167**, `custom`, `inference_verified` | **already wired — identical** |
| 3 | **Voyage AI** `api.voyageai.com/v1` | `pa-nJ4…JGx` | key **168**, `custom`, `voyage-embeddings` | **already wired — identical** |
| 4 | **Upstage** `api.upstage.ai/v1` | `up_Pcj…cTh` | absent | **rejected: 403 suspended** |
| 5 | **Jina** `api.jina.ai/v1` | `jina_ca…HEMGrN` | absent | **rejected: 402 balance** |

## 2. The three that were already in — proven live, not assumed

Hash comparison (stored vs supplied) returned **IDENTICAL** for all three, so Hermes had wired the
same credentials earlier today; adding them again would have produced three duplicate key rows on
the same endpoints.

| Check | Result |
|---|---|
| `POST /api/models/6843/test` (`sarvam-105b`, key 167) | **success:true, 2,695 ms** |
| `POST /api/models/6845/test` (`deepseek-v3`, key 166) | **success:true, 1,832 ms** |
| `POST /api/models/6847/test` (`gpt-4o-mini`, key 166) | **success:true, 3,788 ms** |
| Voyage provider-direct `voyage-3` / `voyage-3.5` | **200, dim 1024**, 173 / 153 ms |
| App `POST /v1/embeddings {"model":"voyage-3"}` | **200, dim 1024, served `voyage-3`**, 145 ms |

Voyage is embeddings-only by design: there is no chat endpoint, and it is stored in
`embedding_models` (rows 111–114: voyage-3, voyage-3-large, voyage-code-3, voyage-3.5), not in
`models`. The router's own embeddings path answers in 145 ms.

## 3. The two that cannot serve — reproduced independently

Both keys **authenticate**. Both fail on entitlement, which is a different thing from a bad key
and the reason neither was added:

**Upstage — valid key, suspended account.**
`GET /v1/models` returns 200 with a real catalogue (`solar-pro4`, `solar-pro4-260806`,
`solar-mini4`, …), so the credential is live. Every chat completion then returns:

```
403 API key suspended due to insufficient credit.
Register your payment method at https://console.upstage.ai/billing to continue.
```

Reproduced on `solar-pro2`, `solar-mini` and `solar-pro` within one minute.

**Jina — valid key, empty balance.** 402 on all three surfaces tested:

| Surface | Result |
|---|---|
| `POST /v1/embeddings` (`jina-embeddings-v3`) | **402 Insufficient account balance** |
| `POST /v1/rerank` (`jina-reranker-v2-base-multilingual`) | **402** |
| `GET r.jina.ai/<url>` (reader) | **402 InsufficientBalanceError (40203)** |

This matches Hermes' rejection of the same two keys in
`notes/2026-12-07/hermes-three-keys-wired-eight-platforms-recovered` (Upstage 403, Jina 402 on
four endpoints). Two independent measurements, same conclusion — the keys are real, the wallets
are empty.

## 4. Why they were not added anyway

A key that 403s or 402s on every call is a guaranteed-failing hop. Adding rows for it makes the
router retry a dead route, inflates failure counts, and (on this fleet's evidence) makes a
later audit read "enabled but never served" instead of "no balance". The operator can add them
in one step after topping up: `POST /api/keys/custom` with the base URL and ids from
`/v1/models`, then **one** row enabled and tested.

Upstage, when funded, is worth having: `/v1/models` already lists `solar-pro4` and
`solar-mini4`, and the vendor documents OpenAI-compatible chat. Jina, when funded, is
embeddings + rerank only — useful for retrieval, not for chat.

## 5. One vendor-shaped observation worth carrying forward

CometAPI sat at **zero model rows** after Hermes wired the key (discovery did not produce rows in
150 s), so the four chat rows it serves were seeded by hand with `endpoint_scope`. That is the
same shape as Together: a healthy `custom` key with no routable model is invisible to every
listing-based check. Worth adding to the #2344 appendix as its own gap — *custom key discovery
is not reliable, and a key without rows looks identical to a key that does not work*.

## 6. Side result: the 10-way parity test on Hermes' own surface

Unrelated to the keys but pending from the dispatch thread:

| Test | Result |
|---|---|
| **10 simultaneous `auto:reliable`** (Hermes' `pool-auto`) | **10/10 in 5.8 s**; served `agnes-3.0-flash` and `qwen/qwen3.8-27b` |

That is the same 10/10 Hermes measured on its `multi_dispatch_v2` run, reproduced on the option
its children now use, with no pins and no per-worker model choice. The recipe stands: one request
per worker, distinct routes, failover as a chain.
