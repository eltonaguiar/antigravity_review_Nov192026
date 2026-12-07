# Why user-added model rows look absent from `/v1/models`

Date: 2026-12-07 · app v0.16.67 · read-only inspection of `resources/app.asar` (`build/server.mjs`)

## Short answer

They are not absent. `/v1/models` advertises **canonical group ids**, not `models.model_id`.
A row added through `POST /api/models` appears under a slug derived from its display name, so
looking for its `model_id` in the listing makes it look missing. In this fleet, **30 of 30** rows
added during the 2026-12-07 refresh were present in the listing; the earlier "29 of 30 absent"
claim was a string comparison against the wrong identifier and is withdrawn.

## What the endpoint actually does

`proxyRouter.get("/models")` returns `buildCatalogEntries()`, which calls `buildModelListing()`.
That function has two branches and v0.16.67 hardcodes the first:

```js
function isUnifyEnabled() { return true; }   // build/server.mjs:120567
```

So the per-row branch is unreachable in this build, and the listing is built from
`getModelGroups()`, i.e. rows grouped by display name:

| Step | Function | Rule |
|---|---|---|
| group label | `stripProviderSuffix(display_name)` | drop trailing `(Provider)` repeatedly, then a trailing `free` |
| group key | `normalizeGroupKey(...)` | lowercase, collapse space/underscore/hyphen to one space |
| advertised id | `slugifyGroupLabel(group_label)` | lowercase, strip everything except `a-z 0-9 . space -`, spaces to `-` |

`assignCanonicalIds` then de-duplicates collisions with `-2`, `-3`, … in group-key sort order.

Examples measured in this fleet:

| `model_id` (row) | `display_name` | advertised id |
|---|---|---|
| `~recursive/flint-latest:free` (#6555) | `~recursive/flint latest (free)` | `recursiveflint-latest` |
| `allam-2-7b:free` (#6533) | `allam 2 7b (free)` | `allam-2-7b` |
| `free/gemini-3.5-flash-lite` (#6534) | `gemini 3.5 flash lite (free)` | `gemini-3.5-flash-lite` |
| `srv_monk1…:recursive/flint-latest:free` | `srv_monk1…:recursive/flint latest (free)` | `srvmonk1pkz433a519ff2berecursiveflint-latestfree` |

## Evidence

`diag/why_user_rows_absent_from_v1_models_2026-12-07.py` → `…json`:

- `/v1/models` returned **3,499** entries.
- **30 / 30** rows added in round 8 are present under their canonical id; **0 absent**.
- No two added rows collided on the same advertised id.
- Chat by the **advertised** id: **2 / 3** returned `200` + choices (`allam-2-7b` 200, `gemini-3.5-flash-lite` 200). The third, `hunyuan-mt-7b`, returned **502** "Use the translation endpoint for this model" — a model-specific rule, not a listing fault.
- `GET /v1/models/<raw model_id>` returns **404** `model_not_found`; the retrieve handler matches only canonical ids.

## What this means for clients

- Read `/v1/models`, then call with the id you were handed. That always resolves.
- Calling `POST /v1/chat/completions` with the raw `model_id` **also works** — dispatch matches
  `platform:model_id` members as well as canonical ids (`resolveRequestedIdToTieredMembers`), which is
  why the round-8 smoke tests routed correctly by exact id.
- `GET /v1/models/<raw model_id>` does **not** work. Retrieve resolves canonical ids only.
- Grouping is by display name, so an added row whose display name matches an existing catalogue row
  joins that group; the canonical id then dispatches across every member, not just the row you added.

## Fix or document?

Documented, not patched. The behaviour is the shipped unify design (`isUnifyEnabled()` is a constant),
it affects catalogue rows and user rows identically, and changing it would mean either a catalogue-side
change (stable ids per row) or an app-bundle change — the latter is out of scope by standing rule. The
actionable part was the *claim*, which was wrong; the ledger and the round-8 COMS note now say that all
30 added rows are listed.
