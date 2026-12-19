# workflow hygiene: allowlist the rolling model caches (H3), with the reason

## What was red

`workflow hygiene` (run 50453975278) failed at *Gate the target repo's workflows
against the baseline*:

```
H3_nonce_cache_key  8 findings  <-- 6 NEW
gate: 6 new, 8 allowlisted, 0 stale -> FAIL
```

The six new fingerprints are the restore/save pairs of three caches in the target
repo:

| workflow | key |
|---|---|
| `ml-feedback-retrain.yml` | `ml-feedback-model-v1-${{ github.run_id }}` (restore + save) |
| `ml-forward-test.yml` | `enhanced-models-forward-v1-${{ github.run_id }}` (restore + save) |
| `ml-forward-test.yml` | `enhanced-live-picks-v1-${{ github.run_id }}` (restore + save) |

## Why this is an allowlist, not a workflow fix

These are **rolling caches**, not wasted caches:

- the payload (trained `.joblib` models, `live_picks/` state) changes every run, so
  a content-derived key cannot be known before the run produces it;
- `actions/cache` entries are **immutable** - saving under a key that already exists
  does not update it, so a stable key would freeze the cache after the first save
  and the restore would keep handing back ancient models forever;
- the restore side carries `restore-keys: <prefix>` and therefore always hits the
  newest entry by prefix; only the exact-key lookup misses, which is the point.

`actions/cache/save` is documented for exactly this rotation pattern. H3's
heuristic (any `run_id` in a key) cannot distinguish it from a genuinely cold
cache, and it does not look at `restore-keys`.

## What changed

- `tools/workflow_hygiene_baseline.json`: the six fingerprints appended under
  `H3_nonce_cache_key` (2 -> 8 entries, sorted), rationale extended with the
  rolling-cache explanation. Nothing else touched, no entries removed.

## Verification

Re-ran the checker locally with the edited baseline, same flags as CI
(`--repo eltonaguiar/findtorontoevents_antigravity.ca --baseline ... --allow-missing-h1`):

```
H3_nonce_cache_key  8 findings          # no "<-- NEW" marker
gate: 52 new, 109 allowlisted, 11 stale
```

The 52 new are all H1, and are an artifact of `--allow-missing-h1` switching H1
granularity to `pair` while the baseline was built with `name` (the CI step logs
this as a setup error and the secret list is not readable with a non-admin
token). H3 contributes **zero** new findings.
