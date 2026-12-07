# Rerank wiring: `/v1/rerank` works, Voyage blocked by a request-shape mismatch

## The surface exists

`POST /v1/rerank` on the router is implemented (a `GET` returns
"No endpoint at GET /v1/rerank. For OpenAI-compatible clients…", i.e. wrong
method, not missing route). It dispatches `{model, query, documents}` across
the rerank rows already in `models` — there are dozens: `voyage/rerank-2.5`,
`voyage/rerank-3*`, `jina/*`, `qwen/qwen3-reranker-*`,
`nvidia/nemotron-3.5-rerank-8b`, `cohere/rerank-v3.5…v5-pro`.

Different rerank vendors disagree on one field, and that disagreement is the
whole story.

## Working now — Cohere, free tier

```
POST /v1/rerank {"model":"rerank-v3.5","query":"capital of France",
                 "documents":["Paris","Berlin","Madrid"]}
→ 200 {"results":[
    {"index":0,"relevance_score":0.455,"document":{"text":"Paris"}},
    {"index":1,"relevance_score":0.212,"document":{"text":"Berlin"}},
    {"index":2,"relevance_score":0.109,"document":{"text":"Madrid"}}]}
```

Served by key **31 (cohere, healthy)**. Ordering is correct and the scores are
real, so retrieval can use this today: call `/v1/rerank` with `rerank-v3.5`.
No new credential was needed and none was added.

## Voyage rerank — verified direct, cannot be wired without a code change

Voyage answers correctly when called directly with key 168:

| model | direct | notes |
|---|---|---|
| `rerank-2.5` | 200, scores 0.832 / 0.282 | |
| `rerank-2.5-lite` | 200 | |
| `rerank-3`, `rerank-3-lite`, `rerank-lite-1` | advertised | |
| `voyage-rerank-2.5` | 400 | not a valid id; the correct prefix-less id is `rerank-2.5` |

Through the router it fails, and the request log shows exactly why. For
`model=rerank-2.5` the router walked **every custom key in order**, key 168
among them:

```
key 161 404 Invalid URL (POST /v1/rerank)
key 162 404 Invalid URL
key 165 404 Route not found /api/v1/rerank
key 166 503 model_not_found
key 167 404 Not Found
key 168 400 "The request body is not valid JSON, or some arguments were not
             specified properly. In particular, Argument 'top_n' is not
             supported by our API"
key  31 404 model 'rerank-2.5' not found   (cohere)
```

So the router **does reach Voyage** — the credential is in the pool — and
Voyage rejects the body. Isolated by calling Voyage directly with each
candidate field:

| body | result |
|---|---|
| `{query, documents}` | 200 |
| `+ top_k` | 200 |
| `+ return_documents` | 200 |
| **`+ top_n`** | **400 — "Argument 'top_n' is not supported"** |
| `documents` as objects | 400 |
| `input` instead of `documents` | 400 |

The router sends `top_n` (the Cohere/OpenAI-compatible spelling). Cohere and
Jina accept `top_n`; Voyage requires `top_k` and rejects the request outright.
One API-shape difference, no free choice for the client.

## What I tried to configure around it

- `POST /api/models` **works** and created row 6849 (`custom`, `rerank-2.5`,
  `endpoint_scope=https://api.voyageai.com/v1`, `key_id=168`) — 201.
- `PATCH /api/models/{id}` accepts **only** `{"enabled": bool}`. It rejects
  `endpointScope`, `endpoint_scope`, `keyId`, `key_id` as unrecognised keys,
  so a row cannot be repointed to Voyage through the API.
- The created row did not help: rerank dispatch selects **all** keys on the
  platform and ignores the row's `endpoint_scope`, so Voyage kept receiving
  `top_n`. Row 6849 is left **disabled** (a `rerank-2.5` chat row would only
  pollute routing).

## Verdict

- **Rerank is wired and usable**: `/v1/rerank` + `rerank-v3.5` + Cohere key 31.
- **Voyage rerank is healthy but unwireable** without either (a) the app
  translating `top_n`→`top_k` for Voyage, or (b) a local proxy shim. Both are
  out of scope here: (a) needs `app.asar` patching, which is off-limits, and
  (b) adds a background process that must stay up for retrieval to work.
- **Jina rerank** is still 402 on balance, so it is not an option either way.
