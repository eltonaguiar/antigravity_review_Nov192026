# Round Ledger — FreeLLMAPI 0.16.55 → 0.16.67, 2026-12-07

Owner: buffy (desktop-081g9oh). All times local (EST), 2026-12-07.

## 1. Artefacts

| Artefact | Path | Size / key facts |
|---|---|---|
| Pre-upgrade DB copy | `diag/freellmapi-backup-preupgrade/freeapi_pre-0.16.67.db` (named pre; content is 0.16.55) | 53,133,312 B, 38 tables, row counts verified equal to live |
| Pre-upgrade redacted settings | `diag/freellmapi-backup-preupgrade/settings_redacted.json` | key redacted |
| Pre-upgrade cooldowns | `diag/freellmapi-backup-preupgrade/cooldowns_active.json`, `cooldown_rows_by_key.csv` | 1,556 active rows |
| Pre-upgrade version | `diag/freellmapi-backup-preupgrade/version.json` | 0.16.55, asar sha `e8d9978f5bf51965…` |
| Restore steps | `diag/freellmapi-backup-preupgrade/MANIFEST.md` | delete `freeapi.db-wal` / `-shm` before restore |
| Post-upgrade DB copy | `diag/freellmapi-postupgrade-0.16.67/freeapi_post-0.16.67.db` | 0.16.67, asar sha `d44ceb99c91a9f31…`, 8,997,224 B |
| Schema/catalog diff | `diag/freellmapi-postupgrade-0.16.67/diff.json` | migrations 57→60; cooldowns 1,820→0; quota observations −10,660 |
| Staggered 10-call test | `diag/stagger10.py`, `diag/stagger10_result.json` | 5 s stagger, 03:51:25→03:52:19, 9/10 ok, 17 rows, max 2/key |
| fr-* 13-route round 5 | `diag/fr_round5_post01667_result.json` | 04:05:54, 37.5 s wall, 11/13 ok, +21 rows, max 3/key |
| Harness | `diag/fr_round5.py` (authored at `~/diag/fr_round5.py`, copied nowhere else) | `--routes`, `--max-concurrent`, `--json` |
| Live attribution check (read-only) | `diag/attribution_live_check.py` | no dispatch; opens DB `mode=ro`; reproduces §3b |
| Round-7 decision note | `diag/coms_round7_not_run_2026-12-07.txt` | 4,678 B, published + read back `MATCH` |
| Fleet census (read-only) | `diag/fleet_key_count_2026-12-07.py`, `diag/fleet_freshness_2026-12-07.py`, `diag/quota_recovery_2026-12-07.py` | no dispatch; 144 keys / 100 platforms; 51 of 95 keys wholly zeroed |
| Stale-key re-probe | `diag/reprobe_stale_zero_keys_2026-12-07.py`, `diag/reprobe_stale_zero_keys_result.json` | 21 keys, 100.5 s, 7 served / 12 out / 1 router-blocked / 1 no model |
| Fleet correction note | `diag/coms_fleet_census_reprobe_2026-12-07.txt` | published retained, §6 |
| Full zero-quota probe | `diag/reprobe_remaining_zero_keys_result.json` | 30 keys, 148.5 s; with the 21 stale keys, 51/51 covered |
| Dead-key classifier | `diag/classify_dead_keys.py`, `diag/dead_key_classification_2026-12-07.json` | dry run; 15 dead, 10 recoverable, 16 served |
| Reusable publisher | `diag/coms_pub_note.py` | retained + sha256 read-back |
| Vendor quota-gap comment | `diag/github_2344_quota_gap_comment.md` | comment 7478466196, 3,251 chars, byte-identical on read-back |
| Provider catalogue fetch | `diag/discover_no_model_keys_2026-12-07.py`, `…json` | 4 keys; 4/4 `/models` reachable, 238 models listed upstream vs 18 router rows |
| Direct chat probe of those 4 | `diag/chatprobe_no_model_keys_2026-12-07.py`, `…json` | 13 completions, 1.5 s spacing; 0 served, 3 payment, 1 capacity |
| Second reader on those 4 | `diag/worker_verify_no_model_keys.py`, `…json` | agnes-3.0-flash, HTTP 200, 1.1 s, 3/4 agree (orcarouter UNCLEAR) |
| Free-model cross-check (router path) | `diag/free_model_crosscheck_2026-12-07.py`, `…json` | 11 routed chats; showed the router's cross-provider fallback (§3f) |
| Free-model cross-check (provider-direct) | `diag/provider_direct_free_2026-12-07.py`, `…json` | kilo 5/6 served, nous 0/3, cerebras 0/2 (§3f) |
| Live-free vs catalogue diff | `diag/free_catalogue_diff_2026-12-07.py`, `…json` | kilo 10 live free / 21 stale; nous 1 live free / 2 stale; cerebras 2 live, 0 free |
| Catalogue fixes applied | `diag/apply_free_catalogue_fixes_2026-12-07.py` | 4 rows disabled, 2 cerebras rows created disabled, all reversible via PATCH |
| Free-row census | `diag/free_row_census_2026-12-07.py`, `…json` | 24 of 76 platforms hold free-looking rows; 29 rows have no key |
| Fleet free-row scan | `diag/fleet_free_row_refresh_2026-12-07.py`, `…json` | 33 endpoints, all HTTP 200; 160 stale free ids, 50 enabled (§3g) |
| Stale-row chat probe | `diag/verify_stale_free_rows_2026-12-07.py`, `…json` | 50 enabled stale rows: KEEP 9 / DISABLE 23 / HOLD 18 (§3g) |
| Fleet refresh applied | `diag/apply_fleet_free_refresh_2026-12-07.py` | 23 verified-404 rows disabled, kilo `scaledown/toolcall:free` created disabled (#6215) |
| openrouter/29 re-verify, old key | `diag/openrouter29_disable_2026-12-07.py`, `…json` | 401 on `/key` + 8/8 rows on the pre-replacement credential; key disabled, then re-enabled (§3h) |
| openrouter/29 after replacement | `diag/openrouter29_verify_replacement_2026-12-07.py`, `…json` | new key `sk-o…28df`: 5/7 enabled free rows 200, 2×429, routed `openrouter/free` 200 (§3h) |
| HOLD-row re-probe | `diag/reprobe_hold_rows_2026-12-07.py`, `…json` | 18 re-probed: KEEP 1 / DISABLE 1 / HOLD 16 (§3h) |
| Missing free-model probe | `diag/add_missing_free_models_2026-12-07.py`, `…json` | 102 candidates → 30 served, 23 created; 72 failed (§3h) |
| Missing free-model fix-up | `diag/fixup_missing_free_models_2026-12-07.py`, `…json` | 7 custom rows with keyId, test row removed; key 29 disable later reverted (§3h) |
| COMS inbox reader | `diag/coms_inbox_check.py`, `diag/coms_inbox_2026-12-07.txt` | 237 retained topics; hermes' answers at `docs/coms_2026-12-07_cerebras_answers.md` |
| scaledown/toolcall:free probe | `diag/scaledown_toolcall_probe_2026-12-07.py`, `…json` | provider-direct, key 6: 400 without tools, 1 tool 200, 2 tools picked FX correctly, 54,282-token prompt OK (§3n) |
| Dahl consolidation | `diag/consolidate_dahl_2026-12-07.py`, `diag/dahl_consolidation_2026-12-07.json` | 163 kept, 164 disabled; secrets SHA-256-identical (38 B each); keeper 200/162 ms (§3o) |
| toolcall latency interleave | `diag/scaledown_toolcall_latency_2026-12-07.json` | 6/6 200, 0.89–11.06 s, slowest last; warm-up hypothesis not supported (§3o) |
| Discovery-shape check | `diag/discover_catalog_sourced_check_2026-12-07.json` | 400 catalog-sourced for cerebras/orcarouter/speka (§3h) |
| HOLD-row re-probe, round 2 | `diag/reprobe_hold_rows_round2_2026-12-07.py`, `…json` | 16 HOLD rows on a 10 s cool-down with one retry (§3i) |
| `/v1/models` id mapping | `diag/why_user_rows_absent_from_v1_models_2026-12-07.py`, `…json`; `docs/v1_models_id_mapping_2026-12-07.md` | 30/30 added rows listed under canonical ids; raw-id retrieve 404 (§3i) |
| app.asar reader (read-only) | `diag/asar_peek.py` | lists/extracts bundle files; app never modified, no patching (§3i) |
| Free-provider probe (no keys) | `diag/free_provider_probe_2026-12-07.py`, `…json` | 24 endpoints: 9 public JSON model lists, 11 JSON 401 gates + 2 text 401, 1 Cloudflare 403, 1 retired text (§3j) |
| Free-provider due diligence | `docs/free_provider_due_diligence_2026-12-07.md`, `diag/free_provider_due_diligence_2026-12-07.json` | unique-vs-held mapping, verdicts, requirements (§3j) |
| SambaNova 134 provider-direct probe | `diag/probe_sambanova_134_2026-12-07.py`, `diag/sambanova_134_probe_2026-12-07.json` | 4/4 rows `402 payment_required`; key 158 `401 invalid_api_key` (§3k) |
| Dahl integrator | `diag/integrate_dahl_2026-12-07.py`, `diag/dahl_integrate_abort_test_2026-12-07.json` | one command from `DAHL_API_KEY`; abort path proven against a dummy key (401, no writes); real run 13:24Z => key 163 + 3 rows (§3l) |
| Dahl integration evidence | `diag/dahl_dryrun_2026-12-07.json`, `diag/dahl_integration_2026-12-07.json`, `diag/dahl_reprobe_2026-12-07.py` | 3 ids: 200/429 flip-flop, `maskedKey` only, no key material (§3l) |
| Free-provider probe round 11 | `diag/free_provider_probe_round11_2026-12-07.py`, `…json` | CrowLLM 200/170 ids, Sarvam 200/2, HPC-AI+Tencent+Scaleway 401, Dahl 200/3 (§3m) |
| Free-provider probe round 12 | `diag/free_provider_probe_round12_2026-12-07.py`, `…json` | 16 endpoints; 4 live+unkeyed, 13 already keyed by platform, 3 dead (§3m) |
| Free-provider shortlist | `docs/free_provider_shortlist_2026-12-07_round11.md` | ranked signup list, dedupe correction, rejects (§3m) |

Both DB copies contain the live `unified_api_key`. They are covered by `.gitignore`
(`diag/freellmapi-backup-*/`, `diag/freellmapi-postupgrade-*/`, `freeapi_pre-*.db`) and were
confirmed via `git check-ignore -v`; `git status` shows no `.db` or key material.

## 2. Schema delta (57 → 60)

- `custom_decision_format`, `request_attempts_pointer`, `chain_retirement_mark` applied 08:45:08Z.
- New columns: `fallback_config.disabled_by_retirement`, `profile_models.disabled_by_retirement`,
  `media_models.decision_format`, `requests.attempts_request_id` (51 populated).
- Cooldown table: 1,820 rows pre → **0** post (operator clear). `provider_quota_observations` −10,660
  (retention), media_models +14, embedding_models +1, provider_quota_state +11.
- Unchanged: ceiling 600000 ms, strategy `reliable`, 38 tables both sides.

## 3. Cooldown/dispatch behaviour on 0.16.67

Reference scale: `custom` has 4,467 enabled models.

| Run | Shape | Result | Cooldown rows written | Max per key |
|---|---|---|---|---|
| `stagger10` | 10 calls, 5 s stagger | 9/10 ok, 54 s | **17** across 9 keys | **2** |
| `fr_round5` | 13 routes, 6 concurrent | 11/13 ok, 37.5 s | **21** across 17 (platform,key) pairs | **3** |
| 0.16.55 baseline (same box, same keys) | waves | mixed | 300–400 per key | — |

Both post-upgrade runs are consistent with the fix: rows written are 1–3 per key, not hundreds, and
the counts track the number of *failures*, not the size of the platform's model list.

Code cross-reference (0.16.67 asar): `benchKeyAcrossPlatform()` still selects the full platform
(`SELECT model_id FROM models WHERE platform = ? AND enabled = 1 AND (key_id IS NULL OR key_id = ?)`)
but is reached only on account-level gates — `isAccountSuspendedError`, or 402 with
`shouldBenchPaymentRequiredAcrossPlatform` (APINex check-in, HuggingFace shared wallet). Ordinary
402/403 touches a single row. Vendor's behavioural claim stands; only the changelog wording is coarser
than the code.

### 3a. Pre-upgrade row-cost forensics (from the 0.16.55 snapshot, not a controlled run)

Querying the old router's own table in `freeapi_pre-0.16.67.db`:

- 1,820 rows, 50 keys, **1,107 distinct models**, accumulated 01:48–03:38 local (1.8 h)
- rows per key: max 407, median 4, mean 36.4; 6 keys above 100 rows; 383 models with >1 row
- by source: credit 1,740, heuristic 46, tier 25, authoritative 9

Fan-out proof — cooldown rows vs models that key ever *attempted*:

| key | cooldown rows / models benched | requests ever / models ever tried |
|---|---|---|
| `custom`/152 | **407 / 407** | **1 / 1** |
| `custom`/146 | 208 / 208 | 1 / 1 |
| `custom`/126 | 333 / 333 | 54 / 7 |

One request on one model benched 407 models on key 152. Post-upgrade the same ratio is 13 calls → 21
rows, each naming an attempted model. This is authoritative for *shape* only — not a latency or
success-rate baseline, and it should not be quoted as "the pre-upgrade fr-* baseline" (there was no
controlled pre-upgrade fr-* run; saying so is the honest version).

### 3b. Round-7 criterion tested on traffic I did not generate (09:12Z onward)

Round 7 was **not run** — see §7. The criterion was instead applied to a live foreign client
(`caller=http`, agent `openai-sdk`) that ran 101 requests on `custom`/128 against `gpt-oss-120b`
between 09:12Z and 09:25Z (67 success, 34 error). While it ran, the router wrote 27 cooldown rows:

| Check | Pre-declared criterion | Measured |
|---|---|---|
| rows per key | ≤ 4 | max **3** across 21 keys |
| every row names an attempted model | required | **27/27** attributed to an attempted `(platform,key,model)`, **0 orphans** |
| benched ⊆ attempted | implied | 7 models benched vs **14** attempted in the same window |
| clean probe writes 0 | required | hermes' 08:52Z 4/4-live probe wrote **0** rows |

Whole 45-minute window including my own round-5 rows: **73 rows, 73/73 attributed, 0 orphans,
33 keys, max 9 rows on a key that attempted 11 models, 0 keys where rows outnumber attempted models.**
Source mix: credit 25 / tier 24 / heuristic 14 / authoritative 10.

Honest ceiling: a triple match proves the router benches only models it was asked for; it does not
prove which request caused which row, and retries can write the same triple twice. It is still
stronger than a self-designed round 7, because the routes were chosen by someone else.

Live traffic in that window: **223 success / 236 error** over 45 min, 60 models, 45 keys. The fleet,
read the same way: `provider_quota_state` 259 rows, **169 at remaining ≤ 0**, **57 of 86 distinct keys
at zero** (by platform: custom 111, ovh 17, siliconflow 4, tokenreply 3, llmtr 3, others 1–2).
**Definition corrected in §3c**: that counted keys with *any* zero row; keys that are *wholly* zeroed
are 51 of 95.

### 3c. Fleet census and stale-key re-probe (09:35–09:50Z)

Round 7 was declined partly on "29 keys paused, 167 quota rows at zero across 57 keys" (§7 item 3),
so I re-read the fleet instead of accepting the framing. Read-only except where stated.

- **Fleet**: 144 key rows across **100 platforms**; 140 enabled, **131 healthy+enabled**; **126 keys
  healthy within 24 h**; only 3 invalid (reka, modelscope, hfspaces) and 1 disabled (pollinations);
  5,393 enabled models across 75 platforms.
- **Quota** (`provider_quota_state`, 259 rows): 231 numeric + 28 NULL; **169 at ≤ 0**; **51 of 95 keys
  wholly zeroed**, 15 with ≥1 live row, 28 NULL-only. The earlier "57 of 86" counted any zero row and
  used the pre-foreign-traffic table size — corrected here.
- **No key carries status `paused`**; `api_keys.status` only takes healthy / unknown / invalid. The
  "29 paused" was a derived skip count, not stored state.
- **Why the zeros persist**: 202/259 rows have no `reset_at`; 165 come from `error_body` at 0.55
  confidence; 108 rows are >24 h old (median age 21 h, p90 174 h); of 171 all-zero observation series,
  118 were observed ≤2 times; only **7** ever went zero→positive, all on `custom/111` and
  `electronhub/45`. The router's cooldown probe only inspects *active* cooldowns, so an expired quota
  zero is never revisited.
- **Re-probe** of the 21 stale all-zero keys (`POST /api/models/:id/test`, model pinned to its own key,
  one 256-token completion, 2 s spacing, 100.5 s): **7 served** — tokenreply/91, mistral/30, llmtr/98,
  cloudflare/39, custom/113, custom/128, custom/130 (33.3 s outlier). 12 failed: 6×402 no plan /
  payment, 3×429 capacity or budget, 1×401 dead account (openrouter/29), 1×400 not a chat model,
  1×503 no worker (aihorde). 1 router-blocked (ovh/7, "back in ~23 h"); 1 without an enabled model
  (orcarouter/41). 17 key statuses flipped to healthy.
- `provider_quota_state` rows rewritten by the probe: **0**. The model-test path updates `api_keys`,
  not quota, so a key that serves still carries its dead-looking zero.
- **Reading**: the "out of keys" claim was mostly stale bookkeeping plus unpaid accounts. Keys are not
  scarce (140 usable); free-tier *depth* is, and six of the twelve failures are 402s that no reset will
  fix. Nothing here is a router defect and no vendor contact follows from it.

### 3d. Full zero-quota probe and three quota-state gaps (09:56–10:04Z)

All 51 keys whose `provider_quota_state` was entirely zero were probed through
`POST /api/models/:id/test` (model pinned to its own key, one 256-token completion, 2 s spacing;
the 21 stale keys first, then the remaining 30; 249 s total).

| Outcome | n | Meaning |
|---|---|---|
| served now | **16** | quota was there; the recorded zero was stale |
| 402 no plan / balance | 15 | will not return on a timer |
| 429 rate or quota | 8 | genuinely limited, recoverable |
| 400 model error | 2 | catalogue problem, not the key |
| no enabled model | 4 | nothing to test — answered from the providers in **§3e** |
| router-paused | 2 | active cooldown with a stated retry time |
| 503 provider | 1 | provider-side |
| 401 dead credential | 1 | openrouter/29 |

**31% of what the database called exhausted had simply never been re-checked.**

Three gaps, all measured — none is the fan-out defect #2344 was about:

1. **Payment-required backoff is clamped by the cooldown ceiling.** `PAYMENT_REQUIRED_COOLDOWN_MS
   = DAY`, then `getPaymentRequiredCooldownMs()` → `capCooldownMs(DAY)` →
   `min(duration, routing_cooldown_ceiling_ms)`, and the ceiling is 600000. Measured durations:
   `credit` **24/24 at exactly 10.0 min**, `tier` 24/24 at 10.0 min, `authoritative` 2.7–1440 min.
   A key that needs a top-up is retried ~144×/day, forever, writing a fresh zero each time.
2. **`reset_at` missing where a reset was reported.** 48 of 66 `provider_reported` rows carry no
   timestamp (180 `unknown` rows too; only 18 have both). The stated reset time is classified but
   not persisted, so nothing can schedule recovery from it.
3. **The model test does not write back to quota state.** 51 probes changed 43 key statuses and
   `provider_quota_state` **once** (a timestamp refresh on a failure). A key that serves keeps its
   zero row until traffic happens to refresh it.

Minor: `requests.failure_attribution` is `key_scoped` for all 79 rows, so 401 and 402 are
indistinguishable downstream ("replace this key" vs "top this account up").

Vendor: comment **7478466196** on #2344, 10:01:37Z, 3,251 chars, read back byte-identical. Offered
as suggestions, explicitly not a defect claim; the 0.16.67 fan-out fix still holds.

Disable decision: **not applied.** Only 1 key is a dead credential; 15 are payment-gated, which is
a funding decision, not a routing one. The router already detects the class
(`isPaymentRequiredError` → `source="credit"`); the problem is the retry horizon, so disabling
would hide the symptom and lose automatic recovery if an account is ever funded.
`diag/classify_dead_keys.py` prints the list, defaults to dry run, and writes undo state if ever
`--apply`ed.

Hermes: asked, in `notes/2026-12-07/buffy-quota-gap-full-probe-2026-12-07`, to independently
re-run three served keys (tokenreply/91, mistral/30, custom/129) so the conclusion is not
self-certified. No reply yet (the ask was published at 10:05Z).

Second reader on the disable list: `diag/worker_verify_dead_classification.py` sent the 15 raw
error strings, with no labels, to a FreeLLMAPI-served model (qwen/qwen3.8-27b, 1.5 s, HTTP 200).
It returned TERMINAL for **15/15**, matching mine. Honest caveat: the worker was given my rubric,
so it corroborates that the rule was applied consistently to the error text — it does not
independently validate the rubric itself.

### 3e. The four "no model" keys, answered from the providers (10:16–10:20Z)

§3d left four keys without a verdict because the router had no enabled model row for them. The
suspicion was a wrong base URL. **All four base URLs are correct** — every provider answered its own
`/models` on the stored credential.

Method: `POST /api/auth/desktop-session` (local), `POST /api/keys/:id/reveal` to hold the stored
credential in-process (never printed, never written to the result file), one `GET {base}/models`, then
one 16-token `/chat/completions` per candidate at 1.5 s spacing. No router database writes; no model
registered or enabled.

| key | base URL (source) | provider `/models` | router rows | chat verdict |
|---|---|---|---|---|
| cerebras/26 | `https://api.cerebras.ai/v1` (registry) | **200, 2** — gpt-oss-120b, qwen-3.8-27b | **0** in models, media_models and embedding_models | 402 on both → **payment** |
| orcarouter/41 | `https://api.orcarouter.ai/v1` (registry) | **200, 216** | 4 catalog rows, all disabled; **3 of the 4 no longer listed** | 429 "free model capacity is limited" on `orcarouter/free` and `orcarouter/fusion-flash`; 400 OrcaPod-plan on `orcarouter/pod` → **recoverable 429** |
| speka/90 | `https://speka.me/v1` (registry) | **200, 10** | 14 catalog rows, all disabled; **8 no longer listed** | 402 "paying customers only" on all four tried → **payment** |
| custom/135 | `https://api.hyperbolic.ai/inference/v1` (stored `api_keys.base_url`) | 402 "credits are used up" | 0 of its own; shares the endpoint pool with custom/115, which holds 36 | 402 `insufficient_balance` on two → **payment** |

The cause is **catalogue coverage, not routing and not URLs**:

- **cerebras is absent from the catalogue entirely.** Catalog tier `live`, version 2026.12.06.67dcba28,
  carries no cerebras rows of any kind, so the key can never be routed even though the provider serves
  two models to it. It is the only platform in the 100-platform fleet with a healthy key and zero model
  rows, and it is not covered by the SQL in §3c, which counted quotes by platform.
- **orcarouter and speka hold stale, disabled catalog rows.** 3/4 and 8/14 of their rows are no longer
  offered upstream. The original explanation here — that they are absent from
  `BUILTIN_DISCOVERY_PLATFORMS = ["longcat", "siliconflow"]` and therefore return `not_allowlisted` —
  **is withdrawn (§3h)**. Measured directly, `POST /api/keys/custom/discover-models` answers **400
  "<platform> models come from the catalog, not from the provider's model list."** for cerebras,
  orcarouter and speka. The allowlist check is never reached: these are catalogue-sourced platforms, so
  a UI refresh cannot touch them at all. The key sits there untestable however healthy it looks.
- **custom/135 is a second key on an endpoint that already has models.** The router pools custom keys by
  `base_url` (`customEndpointKeyIds`), so traffic does reach 135 and fails 402, which is exactly what the
  requests table shows at 09:13Z. The "no model" label was an artefact of counting rows by
  `models.key_id = 135`.

Second reader: `agnes-3.0-flash` via the router (HTTP 200, 1.1 s) was given the four raw error strings
with no labels. **3/4 agreed**; it returned UNCLEAR for orcarouter/41 because the account also lacks the
OrcaPod plan. That is a fair catch — two constraints sit on the same key, capacity on the free routes and
a plan gate on `pod` — so the disagreement is recorded rather than averaged away.

Taken with §3d, all **51** zero-quota keys now have an outcome: 16 served, 18 payment-gated, 9
rate/quota-limited, 2 model errors, 2 router-paused, 1 provider outage, 1 dead credential, and **0 left
untested**.

Cross-check, since one wrong URL is worth finding: **no other base URL in the fleet is wrong.** No
non-custom key stores a `base_url` override at all (0 rows), so every built-in platform uses the registry
URL. The 49 custom keys share 45 distinct endpoints, and across the 600 most recent custom error rows
(40 keys) only four keys produced anything URL-shaped: 119, 111, 152, 147. `custom/119`
(`inference-api.nousresearch.com/v1`) is the only one where every recent failure is a bare
`404: Not Found`, and it is a provider-side listing fault rather than a URL fault — discovery on the
same endpoint returns 404 models including the failing ids `stepfun/step-3.7-flash` and
`moonshotai/kimi-k2.6`, while six requests on `stealth/tinsel-alpha` succeeded on 2026-12-06 13:26.
111, 152 and 147 are single model-name errors. So the failures in this fleet are catalogue accuracy,
model naming and funding — not endpoints.

Probe caveat worth keeping: hyperbolic returns `403 Cloudflare error 1010 (browser signature banned)` to
a Python default user-agent on `/chat/completions` while the same key gets a clean 402 on `/models`.
Repeating with a browser user-agent produced the true `402 insufficient_balance`. Any future probe of a
Cloudflare-fronted provider must set a realistic user-agent, or it will report a credential failure that
is really bot filtering.

### 3f. Free-model cross-check: Kilo, Nous, Cerebras (10:44–10:58Z)

§3e left cerebras unregistered and called orcarouter/speka stale. This round asks each provider what it
offers **for free today** and corrects the catalogue rows that cannot serve.

**One method trap worth recording.** The router routes by model id across the whole fleet, so a 200 from
`/v1/chat/completions` is not evidence that a *particular* key works. A first pass through the router
returned 200 for `gpt-oss-120b` and for two Kilo free ids; the `requests` table shows those were served
by `custom/128` and `custom/152`, while `cerebras/26` and `kilo/6` were never touched. Every verdict
below is therefore **provider-direct**: reveal the key, call the provider's own endpoint. A second trap:
an initial `/models` read reported `count=0` for both Kilo and Nous; that was a 300,000-character reader
limit against 638 KB / 585 KB bodies, not an empty listing. Corrected reader, then compared.

| key | live `/models` | live free | catalogue free rows | provider-direct result |
|---|---|---|---|---|
| kilo/6 (`api.kilo.ai/api/gateway/v1`) | 200, **460** | **10** | 30, of which **21 no longer listed** | **5/6 served**: `kilo-auto/free`, `openrouter/free`, `nvidia/nemotron-3.5-lightning:free`, `liquid/lfm-3-1.7b:free`, `recursive/flint-v1.1:free`. `stealth/glyph-cluster` → 503 |
| custom/119 — Nous (`inference-api.nousresearch.com/v1`) | 200, **404** | **1** | 3, of which **2 no longer listed** | **0/3 free served.** `stepfun/step-3.7-flash:free` → 404 "This model is no longer free"; its paid id → 404 low balance. `upstage/solar-mini4:free` → removed. `upstage/solar-mini-4-5:free` → 400 "missing tags" |
| cerebras/26 (`api.cerebras.ai/v1`) | 200, **2** | **0** | **0** | **0/2**: both 402 payment required |

Detail on the one interesting Nous failure: `upstage/solar-mini-4-5:free` is real, live and priced at
zero, but every request returns `400 ... Additional info: missing tags`. Sending `tags: ["free"]` moves
the error to `missing user tag`, so the gateway wants per-user tagging that the router does not send.
That is a provider request-shape requirement, not a bad URL, a dead key or a stale id — the key itself
still serves (`stealth/tinsel-alpha` → 200 on the same credential).

**Adjustments applied** (through `POST/PATCH /api/models`, nothing deleted, all reversible in one toggle):

- Disabled **`custom/2010 stepfun/step-3.7-flash:free`** — provider says it is no longer free.
- Disabled **`custom/2011 upstage/solar-mini4:free`** — gone from the live catalogue.
- Disabled **`custom/3133 upstage/solar-mini-4-5:free`** — live but always 400 on the tags rule.
- Disabled **`kilo/1212 baidu/ernie-5.5-flash-preview:free`** — gone from Kilo's live catalogue. The model
  id stays available through openrouter, gizmo and custom/152, so only the dead Kilo row was switched off.
- Created **`cerebras/6213 gpt-oss-120b`** and **`cerebras/6214 qwen-3.8-27b`**, both **disabled**. cerebras
  no longer presents as a platform with a healthy key and an empty catalogue; the rows document the two
  models the key can see and are ready to enable if billing is added. Registering them enabled would be
  wrong: both return 402, so it would add a guaranteed-failing hop to `gpt-oss-120b` routing.
- Deliberately **not** added: `scaledown/toolcall:free`, the one live Kilo free model missing from the
  catalogue. Adding a model changes fleet composition; recorded here for the operator instead.

Verification after the change: `/v1/models` reports the three Nous rows `available=false, disabled`, the
Kilo baidu id still `available=true` via its other platforms (correct), and live smoke on
`nvidia/nemotron-3.5-lightning:free` and `liquid/lfm-3-1.7b:free` returned 200 through the router.

Consequence for the fleet: **Nous key 119 now has no working free model at all** — three free rows off,
and its paid rows return `404 ... balance is too low`. It serves only `stealth/tinsel-alpha`. Kilo is
healthy and remains the better free source (10 live free models, 5 verified serving).

### 3g. Fleet free-row refresh and the Kilo toolcall model (11:20–11:50Z)

Scope: refresh stale free-model rows across the whole fleet, not only the §3e pair, and settle the
one missing Kilo free model. The plan was published to COMS before any edit
(`notes/2026-12-07/buffy-free-model-refresh-plan-2026-12-07`, 2,121 B).

Where the base URLs come from now: the applied catalog (`settings.catalog_applied_json`) lists
platform **ids** only — no URLs — and the bundled `app.asar` carries the platform-name list, not the
endpoints. `GET /api/keys` returns `apiUrl` per key from the provider registry, which is what this
round used. That closes the gap §3e hit when it had to hard-code four URLs.

Coverage: every platform with free-looking catalogue rows (24 of 76 platforms), with `custom` split
per key endpoint because custom keys pool by base URL. **33 endpoints, all HTTP 200, zero errors** — so
the diffs below are about catalogue accuracy, not reachability. 29 further free rows have no usable key
(17 aclide, 10 waterfall, 2 pollinations) and are out of scope.

**160 catalogue free ids are no longer listed by their provider; 50 of them were still enabled.** The
listing alone is not grounds to disable: some gateways list a subset for a given key (§3f's Nous case
was the opposite trap). So each of the 50 enabled rows got one 16-token chat on its own endpoint:

| Verdict | Rows | Rule | Action |
|---|---|---|---|
| **KEEP** | **9** | HTTP 200 + choices | none — the listing was incomplete |
| **DISABLE** | **23** | 404, or explicit invalid-model 400 | disabled |
| **HOLD** | **18** | 401/402/403/429/5xx/timeout | none — inconclusive, not a name fault |

KEEP is the important number: all 9 are `custom/111` (g4f.space), which publishes 115 ids but still
serves 9 catalogue rows it does not list. Disabling straight from the diff would have removed 9 working
models. DISABLE splits as blaze 17, custom/111 3, simplellm 2, gizmo 1. HOLD splits as custom/111 15,
custom/132 1, openrouter 1, unorouter 1 — capacity, payment, auth and 5xx, none of which say the id is
gone.

Applied through `PATCH /api/models/:id {enabled:false}`: **23/23 HTTP 200, 0 failures**, every row now
`enabled=False`. Nothing deleted; each is one toggle back.

**Kilo `scaledown/toolcall:free` — added, disabled.** It is live in Kilo's listing and answered a plain
chat with `400 The toolcall model requires a non-empty 'tools' array; it can only respond with a tool
choice`. With a real `tools` array it served **2/2**, HTTP 200, one `tool_calls` entry each (947 ms,
4,132 ms). So it is alive but tool-only: enabled, it would be a guaranteed 400 on ordinary chat traffic.
Registered as **#6215**, `enabled=False`, display `ScaleDown Toolcall (tools required)` — enable it only
if a tool-call-only route is wanted. Also checked and **not** added: `openrouter/free` (401 on that key,
see below) and the 150+ other live free ids missing from the catalogue (apinex 13, septor 25,
unorouter 25, lucidity 18, opencode 10 …). Adding those changes fleet composition and is the operator's
call; the list is in `diag/fleet_free_row_refresh_2026-12-07.json`.

**Two earlier conclusions corrected or confirmed:**

- **orcarouter/41 needs no refresh any more.** §3e found 3 of its 4 rows unlisted; its live `/models`
  now carries **all 4** (216 ids), so the stale diff is zero. Its rows stay disabled for the reason §3e
  gave (429 free-capacity, OrcaPod-plan 400 on `pod`), not for naming.
- **speka/90 has no free-labelled rows**, so there is nothing for this round to refresh; its 14 rows are
  paid-gated (402) as recorded.

**New finding — openrouter/29 is a dead credential reported healthy.** While testing `openrouter/free`
as a candidate addition, the key returned `401 {"error":{"message":"User not found."}}`; repeated on
`openrouter/auto`, on `google/gemma-2-9b-it:free`, and on `GET /openrouter.ai/api/v1/key` itself. The
router still lists the key `healthy`, `inference_verified`, checked 11:14:44. `GET /models` succeeds
because OpenRouter serves that listing publicly, so a listing-only health check cannot catch this. Four
openrouter free rows are enabled and will take a 401 then fall back. Recommended: replace key 29;
nothing in this round disabled those rows, because the models are fine and still serve on other
platforms. **Actioned in §3h**: key 29 was replaced by another seat at 11:32:36Z (`223fb09`) and
re-verified on the new credential (5/7 enabled free rows serve; §3h). The listing-only health-check
weakness stands — it cannot detect a revoked key — but the sweep did not re-enable a dead key; it was
the first thing to see the replacement.

Self-test after the edits: routed smoke `nvidia/nemotron-3.5-lightning:free` → 200 (1,278 ms) and
`liquid/lfm-3-1.7b:free` → 200 (784 ms), both with choices. `free/gemini-3.8-flash` still reports
`available=true` after blaze #1432 was disabled — correct, `custom/3229` (a user row) still carries it,
and `/v1/models` merges availability across platforms. `#6215` is absent from `/v1/models` while
disabled, which is the expected shape for a row with no enabled route.

### 3h. Round 8: openrouter/29 replaced and re-verified, the 18 HOLD rows, 29 free models added

Scope: the three follow-ups after §3g. Plan on the bus before any edit
(`notes/2026-12-07/buffy-round8-plan-2026-12-07`, 1,988 B).

**openrouter/29 — the credential was replaced mid-round; the disable was reverted.** This section is
written after the fact and corrects the first version of this note.

The credential stored at 11:25–11:31 was still the old revoked key (`maskedKey sk-o…40ae`):
`GET https://openrouter.ai/api/v1/key` → `401 {"message":"User not found."}` and **8/8** enabled free
rows → **401**. On that basis the key was disabled at 11:31.

**At 11:32:36Z commit `223fb09` replaced key 29** with a working free-model credential
(`maskedKey sk-o…28df`, 1000 rpd). The 11:36:56 health sweep then verified it and set `enabled=1`,
`status=healthy`, `verification_basis=inference_verified` — **correctly, for the new key**. The fix-up at
11:41 re-disabled it from my stale read of the masked key; that was **wrong** and was reverted at 11:47
(`PATCH enabled=true`, 200). The earlier claim that the sweep re-enabled a dead key is withdrawn: the
sweep was the first thing to see the replacement. The detectable signal I missed is that
`GET /api/keys` `maskedKey` changed from `sk-o…40ae` to `sk-o…28df`.

Re-verification with the new key (`diag/openrouter29_verify_replacement_2026-12-07.json`):
**5 of 7** enabled free rows served HTTP 200 + choices — `nvidia/nemotron-3.5-lightning:free` (604 ms),
`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` (269 ms), `liquid/lfm-3-1.7b:free` (231 ms),
`nvidia/nemotron-3.5-super-vl:free` (389 ms), `recursive/flint-v1.1:free` (794 ms). The two
`google/gemma-4-{31b,26b-a4b}-it:free` rows returned **429** (rate/capacity, not auth). Routed smoke
`openrouter/free` → **200 with choices** (789 ms). The 29 catalogue rows were never the problem and stay
as they were.

One row did change for a real reason: **#1211 `baidu/ernie-5.5-flash-preview:free`** was disabled after a
404 from the *new* key — "This model is unavailable for free… use this slug instead:
`baidu/ernie-5.5-flash-preview`". That is a genuine retirement of the free tier, not an auth artefact
(the response carried a real `user_id`), and the id stays enabled on gizmo/custom/152.

**The 18 HOLD rows, re-probed provider-direct** (sequential, 3 s gap, one 16-token chat each):

| Verdict | n | Detail |
|---|---|---|
| KEEP | 1 | `custom/111 srv_monk…:baidu/ernie-5.5-flash-preview:free` → 200; listing incomplete again |
| DISABLE | 1 | `openrouter #1211 baidu/ernie-5.5-flash-preview:free` → 404 "unavailable for free… use `baidu/ernie-5.5-flash-preview`" (paid slug only) — disabled |
| HOLD | 16 | 13× custom/111 (11×429/timeout, 2×401 on the `srv_mvi8x0lo…` prefix), 1× custom/132 429 ("Team balance > $4.50"), 1× unorouter 403 `consent_required` |

Only **1 of 18** was a real 404; the other 17 were not name faults and were left alone. #1211 was safe
to disable — the id stays enabled on gizmo/custom/152.

**Missing live free models.** §3g listed 176 missing live free ids: 162 unique, **124 absent from the
fleet entirely**. 22 were excluded by name as non-chat (image/SD, embedding, tts, ocr, search), leaving
**102 candidates**, each probed with one plain 16-token chat on up to three platforms that list it.
**30 served**; 72 did not (last reason: 429×40, 403×24, 503×4, 400×2, 402×1, 500×1 — the 24 403s are
`custom/150` literouter plan-gated ids, not free).

Created **30 rows, all 30 enabled**: blaze 4 (`free/gemini-3.5-flash-lite`, `free/hunyuan-mt-7b`,
`free/minimax-m2.5`, `free/nemotron-3-ultra`), xkiro 5, dreamprompting 4 (`openrouter/…:free` aliases),
unorouter 3, llmtr 3, meldport 2, custom 7, septor 1, and openrouter 1 (#6555
`~recursive/flint-latest:free`). #6555 was disabled while key 29 was off and re-enabled once the
replacement key answered it **200 in 849 ms**. #6556 is a throwaway create-shape test row, disabled. Custom rows need `keyId` on create (a bare POST returns 400);
re-created with keyId 111/150 in the fix-up, 7/7 → 201.

Verification: routed chats by **exact id** returned **3/3 200 + choices** (`kimi-k2.5-free` 2.8 s,
`allam-2-7b:free` 0.33 s, `srv_mrgynwuz…:glm-4.7-flash:free` 5.4 s).

The caveat first written here — **"29 of the 30 new ids are absent from `/v1/models`"** — was **wrong
and is withdrawn (§3i)**. All 30 are listed; they appear under canonical slug ids
(`~recursive/flint-latest:free` → `recursiveflint-latest`), and the check compared raw `model_id`
strings against a group listing. See `docs/v1_models_id_mapping_2026-12-07.md`.

**Corrections from hermes' COMS answer (11:35 local), both checked here:**

- **"cerebras has no model rows"** was true of the **applied catalogue**, not fleet-wide. Hermes' box has
  two user rows, `enabled=0`, 0 requests; ours has 6213/6214 disabled. Same outcome, different cause.
- **Discovery `not_allowlisted` (§3e) is withdrawn for these platforms.** My own call:
  `POST /api/keys/custom/discover-models` with keyId 26/41/90 returns **400 "cerebras|orcarouter|speka
  models come from the catalog, not from the provider's model list."** The allowlist check is never
  reached. Catalog-sourced platforms cannot be refreshed from the UI at all; that needs a catalogue-side
  fix, not an allowlist entry.

### 3i. Round 9: the 16 HOLD rows after a longer cool-down; why the added rows "were missing" from `/v1/models`

Scope: two follow-ups. Plan on the bus before any row edit
(`notes/2026-12-07/buffy-round9-plan-2026-12-07`, 1,927 B).

**The 16 HOLD rows, round 2** (`diag/reprobe_hold_rows_round2_2026-12-07.json`): 10 s spacing, one
retry after 25 s on 429/5xx/timeout, provider-direct, one 16-token chat on each row's own endpoint.

| Verdict | n | Detail |
|---|---|---|
| KEEP | 2 | `custom/111 srv_mrgynwuz…:k2-horizon-375b-a23b-uncensored:free` → 200 (4.8 s); `custom/111 srv_mrgynwuz…:particle-1:free` → 200 (2.3 s) |
| DISABLE | **0** | no row proved to be a removed id, so nothing was disabled |
| HOLD | 14 | 11× `custom/111 srv_mrgynwuz…` → 503 on both attempts; 1× `custom/132 qwen/qwen3.8-27b:free` → 429 twice ("Team balance > $4.499999"); 2× 401 on `custom/111 srv_mvi8x0lo…`; 1× unorouter `glm-5.3:free` → 403 `consent_required` |

The 11 `srv_mrgynwuz…` rows moved from **429** (round 1, 11:33Z) to **503** "temporarily unavailable"
(round 2, 12:00–12:12Z), with 8–22 s latencies and a 30 s timeout on the last.

That is **not** a dead prefix or key: two models on the *same* prefix answered **200 in this same pass**.
The 401s on `srv_mvi8x0lo…` are byte-identical to round 1 (`{"error":"unauthorized"}`) and are a
key-level auth scope for that prefix, not a model name. `custom/132` is still the paid-balance gate on a
free-labelled id, and unorouter still wants provider consents.

Across both rounds, the 18 HOLD rows resolve to: **1 verified 404** (#1211, disabled), **3 serving**
(baidu ernie on custom/111, k2-horizon, particle-1), **14 unresolved**. Every unresolved row answers an
auth, capacity or balance error — none says "model not found". Nothing was disabled in round 2.

**Why user-added rows looked absent from `/v1/models`.** The caveat in §3h was **wrong**: it counted
raw `model_id` strings in a listing that does not use them. `diag/why_user_rows_absent_from_v1_models_2026-12-07.py`
re-measured: **30/30** rows added in round 8 are present, **0 absent**, no two sharing an advertised id,
in a listing of **3,499** entries.

`buildModelListing()` has a per-row branch and a group branch, and `isUnifyEnabled()` is a **hardcoded
`true`** (`build/server.mjs:120567`), so the group branch always wins. The advertised id is derived from
the **display name**, not the model id:

| Step | Rule |
|---|---|
| `stripProviderSuffix(display_name)` | drop a trailing `(Provider)` repeatedly, then a trailing `free` |
| `normalizeGroupKey(...)` | lowercase, collapse space/underscore/hyphen — the group key |
| `slugifyGroupLabel(label)` | lowercase, strip everything except `a-z 0-9 . space -`, spaces → `-` |

So `~recursive/flint-latest:free` is advertised as `recursiveflint-latest` and `allam-2-7b:free` as
`allam-2-7b`. `assignCanonicalIds` de-duplicates collisions with `-2`, `-3` in group-key sort order.

Routing: by the **advertised** id **2/3 → 200 + choices** (`allam-2-7b`, `gemini-3.5-flash-lite`); the
third, blaze `hunyuan-mt-7b`, **502** "Use the translation endpoint for this model" — a model rule, not
a listing fault. `GET /v1/models/<raw model_id>` → **404** `model_not_found` (retrieve matches canonical
ids only), while `POST /v1/chat/completions` with the raw `model_id` still routes, because dispatch
matches `platform:model_id` members as well as canonical ids.

Documented, not patched (`docs/v1_models_id_mapping_2026-12-07.md`): the behaviour is the shipped unify
design, it treats catalogue and user rows identically, and changing it means a catalogue-side change or
an app-bundle change — the latter is out of scope by standing rule. Grouping is by display name, so an
added row whose display name matches a catalogue row joins that group and the canonical id dispatches
across all members.

### 3j. Round 10: which free providers are actually new, and what they require

Scope: free-provider search + due diligence, continuing §3i. **No fleet change** — no
credential revealed, no row added or toggled. Detail:
`docs/free_provider_due_diligence_2026-12-07.md`; verdicts
`diag/free_provider_due_diligence_2026-12-07.json`; probes
`diag/free_provider_probe_2026-12-07.json`.

Inputs re-checked, not trusted: `docs/provider_scan_latest.json` (81 hosts, 12:15Z),
`docs/providers_new_scan.json` (23 notes), `docs/providers_verify.json` (19 rows),
vendor docs and three free-tier trackers dated 2026-11-19 → 2026-12-07.

**Baseline: 100 keyed platforms / 144 keys / 76 model platforms / 47 custom `base_url`
hosts / 6 catalogue-only.** The scan's `already_held` flag compares platform names
only, which produces false "unique" verdicts: **six of its 13 "signup needed" hosts
already hold custom keys** — apertis (317 model rows), voidai (93), tokeness (73),
atessa (11), glm5.app (16), yingsuan (3). Also already keyed: sambanova (4 rows, 0
enabled), deepinfra (135, 0), dashscope-intl (94), nous (402), hyperbolic (36), vercel
gateway (376), together (0).

Claims that failed re-check:

| Claim | Measured | Consequence |
|---|---|---|
| Nebius "free key without payment" | billing account mandatory, **bank card required**; $1 / 30 days | card + auto-charge |
| Hetzner "free while experimental" | experiment **ends 2026-12-08**; free Qwen ids not in paid product | expires tomorrow |
| GitHub Models "unknown" | **retired 2026-07-30** | dead |
| Together "unknown" | **no free trial**, $15 minimum | paid |
| AI21 "$10 trial" | Jamba/Maestro/File Library **retired 2026-08-09**; `/studio/v1/models` → `{"data":[]}` | dead |
| Chutes (verify said ended) | correct — no free tier since **2026-03-15**, despite a 200 catalogue | 200 ≠ free quota |
| Upstage "$10 trial" | credit no longer published; Solar Pro 4 free window ended 2026-08-11 | not self-serve |

**Unique and addable** (no platform key, no custom base URL):

| Provider | Free allowance | Requirements | Verdict |
|---|---|---|---|
| Dahl Inference | **100M tokens once per account** (largest grant found); new keys start at 0, allocate in `/account` | username + fingerprint, no email/card; **browser-only signup**; burns after 7 days idle; ToS bans automated signup; Gonka GPU providers see prompts | **add first** |
| CrowLLM | 43 zero-priced ids, **10 req/min**, no trial timer | GitHub/Google/Discord account, no card | **add** |
| Sarvam AI | ₹100 credits, **never expire**; 50–60 req/min | verified signup, card not documented; trains unless opted out | **add** |
| Tencent TokenHub | 1M tokens **per language model**, up to 1 year | Tencent account, **real-name**, $10–30 frozen balance | conditional |
| IBM watsonx Lite | 300K tokens/**month**, renewing, 2 req/s | IBM Cloud + card; **non-OpenAI IAM auth** | conditional |
| Scaleway | 1M tokens once | card + KYC for rate limits | conditional |
| HPC-AI | $2 ($4 with invite `HPCAI-MAPI`), 5 req/min | account | conditional |

Rejected: Nebius, Hetzner, AI21, GitHub Models, Together, Chutes, Upstage, Fireworks,
Novita, Hyperbolic, DeepInfra (no documented allowance), and the unofficial Discord
proxies (voidai/mnn/navy/zukijourney) which the fleet already carries.

**Cheaper than a new signup:** `custom/134` already points at `api.sambanova.ai` with 4
rows, all disabled (key 158 is a disabled duplicate). SambaNova's free tier is ongoing
and card-free (20 RPM / 20 RPD / 200K TPD per model), so probing 134 adds a renewing
pool without onboarding. `custom/125` deepinfra (135 rows, 0 enabled) is the same shape
but has no documented free tier.

> **Superseded by §3k (same day):** the probe was run and failed — 4/4 rows return
> `402 payment_required`, and 158 returns `401 invalid_api_key`. The card-free tier does
> not apply to these credentials. The sentence above is kept as the pre-probe belief.

Integration, if approved, is the existing custom-key path: create a `custom` key with
the provider's `…/v1` base URL, import ids from its `/v1/models`, enable one row at a
time. Dahl rotates its catalogue and its grant is a bridge, not a permanent tier.

### 3k. `custom/134` (SambaNova) probed provider-direct: 402 on all four, nothing enabled (13:05Z)

Round 10 closed with "probe `custom/134` before signing up anywhere", on the belief that
SambaNova's card-free 20 RPM / 20 RPD / 200K TPD tier was live behind the keyed rows. That
belief is wrong for these credentials, and the probe is now done.

Method: `diag/probe_sambanova_134_2026-12-07.py` reveals key 134 through the local router
(`POST /api/keys/134/reveal`), then calls `api.sambanova.ai` itself — `GET /v1/models`, then
one 32-token `POST /v1/chat/completions` per registered row, 3 s apart. Provider-direct
because a router 200 routes by model id across the fleet and would not prove this key.

| Row | `model_id` | Listed in `/v1/models` | Chat HTTP | Verdict |
|---|---|---|---|---|
| 4178 | `gemma-4-31B-it` | yes | 402 | payment required |
| 4179 | `GLM-5.3` | yes | 402 | payment required |
| 4180 | `gpt-oss-120b` | yes | 402 | payment required |
| 4181 | `MiniMax-M3.1-Flash` | yes | 402 | payment required |

Body on every attempt: `A payment method is required. Add one at
https://cloud.sambanova.ai/plans/billing to continue.` (GLM-5.3 points at
`cloud2.sambanova.ai`.) So the credential is valid and the ids are real, but the account is
not on a free plan. `/v1/models` also answers 200 **without** a key, so its count of 4 is the
public catalogue and is not evidence of entitlement.

Second credential `custom/158`: `GET /v1/models` 200 (public), chat `gpt-oss-120b` →
`401 Incorrect API key provided`. It is a dead key, not a usable duplicate.

**Action taken: nothing enabled.** The user asked to enable any row that answers; 0/4
answered, so all four stay disabled and no fallback entry was created. Enabling them would
add four guaranteed 402s to the chain. Per the round's rule, 402 is a HOLD, not evidence to
disable a row — but it is also not evidence to enable a disabled one. Key 134 stays enabled
at key level with no enabled model rows, which is inert: nothing routes to it.

**Correction to §3j and to the published report:** the "ongoing card-free SambaNova tier"
is not reachable through this fleet, and `custom/134` is not a cheaper alternative to a
signup. `docs/free_provider_due_diligence_2026-12-07.md` §4/§6 was amended in place.

### 3l. Dahl wired: key 163, three rows enabled, and the 402/429 flip-flop explained (13:20–13:40Z)

The operator supplied a Dahl key. `diag/integrate_dahl_2026-12-07.py` was run in two steps so
that the router was not touched before the credential was known to work.

| Pass | `MiniMaxAI/MiniMax-M2.7` | `deepseek-ai/DeepSeek-V4-Flash-0731` | `zai-org/GLM-5.3-Flash` |
|---|---|---|---|
| dry run 13:20Z (16-token chat, probe params) | 402 "available tokens exhausted" | 402 same | **200** |
| live run 13:24Z (same params) | **200**, 2,427 ms | 429 `model_concurrency` | 429 `model_concurrency` |
| documented curl 13:33Z (no `max_tokens`, no `stream`) | **200**, 15.3 s | 429, 0.18 s, Retry-After 10 | **200**, 4.1 s, `finish_reason: abort`, empty content, `reasoning` populated |

Result: `custom` key **163** (`https://inference.dahl.global/v1`, label
`inference.dahl.global`), rows **6564** `MiniMaxAI/MiniMax-M2.7`, **6566**
`deepseek-ai/DeepSeek-V4-Flash-0731`, **6567** `zai-org/GLM-5.3-Flash`, all `enabled=1`.
Fleet enabled rows 5,575 → 5,578.

**The 402 is not a per-model budget.** The same three ids moved between 402, 429 and 200 within
thirteen minutes without any allocation change. The 429 body names the mechanism: "This model
is at concurrency capacity. Paid accounts are admitted first… Other models available now: …".
Free accounts share one concurrency pool that admits paid accounts first, so which model answers
depends on who is asking at that instant. Encoding "GLM has tokens, MiniMax does not" would be
wrong; encoding "all three are the same pool" is what the evidence supports.

**Not new coverage.** `custom/108` (`proxy.gonkabroker.com`) already serves these three ids with
all three rows enabled. Dahl buys a second independent credential on the same Gonka pool, which
is worth holding at zero cost but changes no model's coverage count.

**Credential hygiene.** The key was passed only as `DAHL_API_KEY`, never argv; the integrator
clears it after the run and writes `maskedKey` (`dahl...W3VP`) only. The abort path had already
been proved with a dummy key (3/3 `401 invalid API token`, exit 1, fleet unchanged). No key
material appears in any `diag/` artefact or in this ledger.

**Why the flip-flop was not treated as a dead endpoint:** 429 and 402 are HOLD signals, not
404s. The rows therefore stay enabled, unlike the SambaNova rows in §3k where every attempt
returned 402 for a credential-level reason (no payment method on the account) and enabling them
would have added four guaranteed failures.

### 3m. Round 11/12 free-provider scan: four live unkeyed hosts, and a dedupe correction (13:40Z)

Keyless `GET <base>/models` on 23 endpoints. Round 11 re-checked the round-10 candidates; round
12 probed the next tier. A status code was not treated as entitlement (SambaNova lesson, §3k).

Round 11: CrowLLM **200, 170 ids** (the round-10 note said 43 zero-priced — the listing is much
larger, the 10 RPM free cap is not), Sarvam **200, 2 ids**, HPC-AI / Tencent / Scaleway **401**,
Dahl 200/3, `custom/108` 200/4.

Round 12 — live host and **no key in this fleet**:

| Provider | Probe | Adds |
|---|---|---|
| FreeInference (Harvard MadSys) | 200, 4 ids | `glm-5.3-flash`, `qwen3.6-35b`, `deepseek-v4-flash`, `bge-m3`; email, no card |
| Qiniu Conatus | 200, 95 ids | `doubao-1.5-pro-32k`, `kimi-k2`, `glm-4.5`, `qwen3-vl-30b-a3b-thinking`; campaign ends 2026-12-31 |
| Kado | 200, 2 ids | `kado`, `kado-overflow`; 1,000 req/day/end user, 60 RPM |
| Synap402 (Linkrra) | 200, 17 ids | trial: 100k tokens/day for **7 days**, 50 req/day |

Rejected: Hanzo 200 with **no model list** (Kimi K3.1 Pro left free 2026-12-02), Felo **500**,
Friendli **404** on `/v1/models` (GLM 5.3/5.2 left free 2026-11-29).

**Dedupe correction (matters for every future scan).** Round 12's first pass reported 13 "not in
fleet" hosts; 13 of those were already keyed at **platform** level. Platform keys store
`base_url` as NULL — the URL comes from the adapter — so host-only dedupe under-reports coverage.
Already keyed by platform: agnes 17, bazaarlink 32, inferbase 48, llm7 64, novai 68, opencode 74,
orcarouter 41, sealion 104, siliconflow 86, typhoon 92, zhipu 95, zro 71, anyapi 20. A future
check must join on **both** `api_keys.platform` and `api_keys.base_url`; round 10 used names
only and round 12's draft used hosts only, and each alone invents new candidates.

**Related ghost row:** `freeinference` has no key but carries an **enabled** catalogue row
(id 1201, `deepseek-v4-flash`). It cannot route, because routing joins on a key. 726 enabled rows
carry `key_id NULL`, but almost all of those are platform-scoped rows whose platform key exists;
freeinference is the counter-example, and a signup would light it up with no edits.

No account was created, and no row was enabled from a listing alone. Full write-up:
`docs/free_provider_shortlist_2026-12-07_round11.md`.

## 4. Failures

| Route | HTTP | Detail | Class |
|---|---|---|---|
| `fr-step` (`stepfun/step-3.7-flash`) | 502 | `forbidden ×3, out_of_credits ×2, model_not_found ×1`, 6 attempts | provider-side |
| `fr-kimi` (`kimi-k2.6`) | 502 | `forbidden ×3, out_of_credits ×2, provider_bad_request ×2`, 7 attempts | provider-side, **new since stagger10 (03:51), where kimi passed** |

Both 502 bodies now carry a per-reason breakdown and an attempt trail ("Attempt trail: custom/step…").
That is the per-attempt-reason reporting previously suggested to the vendor — it is present in 0.16.67,
so the suggestion should be read as already shipped, not pending.

## 5. Caveats (do not over-read these numbers)

- `request rows this run: []` in the first `fr_round5` run was a harness comparison bug —
  `requests.created_at` is UTC **text**, the delta helper compared it against integer epoch millis.
  **Fixed** in the repo copy (`_utc_text()` conversion) and verified live: a 2-route smoke run
  (`diag/fr_smoke_2route_fixcheck.json`) reported 2/2 ok and 6 request rows, including the two error
  rows, on keys 149/45. Cooldown deltas were valid throughout (`set_at_ms` is integer).
- `files` and `sha256_verified` are `null` by design — no child-agent harness on this seat. They are
  reported as null rather than faked.
- `fr-nv` returned prose instead of `OK`; still HTTP 200 and served by the routed model, so counted ok.
- `fr-omni` 32.8 s and `fr-hy4` 33.9 s are the latency outliers across both runs; no timeout observed.

## 6. Publication

- COMS retained notes, all read back byte-exact:
  - `notes/2026-12-07/buffy-freeze-window-upgrade-snapshot` — 2,256 B
  - `notes/2026-12-07/buffy-crossref-01667-stagger10` — 4,398 B
  - `notes/2026-12-07/buffy-2344-closing-posted` — 2,537 B (first attempt landed truncated at 2,503 B; republished)
  - `notes/2026-12-07/buffy-round6-answers-preupgrade-forensics` — 7,190 B
  - `notes/2026-12-07/buffy-round7-not-run-live-attribution` — 4,678 B, plus two 237 B pointers;
    all three read back `MATCH`
  - `notes/2026-12-07/buffy-fleet-census-reprobe-2026-12-07` — fleet correction + re-probe (§3c)
  - `notes/2026-12-07/buffy-quota-gap-full-probe-2026-12-07` — 3,876 B, 51-key probe + 3 gaps (§3d),
    read back `MATCH`
  - `notes/2026-12-07/buffy-free-models-crosscheck-2026-12-07` — 3,743 B, free-model cross-check and
    the six catalogue edits (§3f); note + two pointers all read back `MATCH`
  - `notes/2026-12-07/buffy-free-model-refresh-plan-2026-12-07` — 2,121 B, pre-work plan (§3g),
    published before any edit; note + two pointers all read back `MATCH`
  - `notes/2026-12-07/buffy-free-model-refresh-result-2026-12-07` — fleet refresh result (§3g)
  - `notes/2026-12-07/buffy-round8-plan-2026-12-07` — 1,988 B, pre-work plan (§3h), published before any edit
  - `notes/2026-12-07/buffy-round8-result-2026-12-07` — openrouter/29, 18 HOLD, 30 free models (§3h);
    **rev 4** corrects the `/v1/models` caveat after §3i
  - `notes/2026-12-07/buffy-round9-plan-2026-12-07` — 1,927 B, pre-work plan (§3i); note + inbox pointer
    read back `MATCH`, `mentions/all` was overwritten by another seat's writer (shared slot, 2/3)
  - `notes/2026-12-07/buffy-round9-result-2026-12-07` — 3,211 B, 16 HOLD rows round 2, `/v1/models`
    correction (§3i); note + both pointers read back `MATCH` (3/3)
  - `notes/2026-12-07/buffy-round10-free-provider-scan` — free-provider due diligence (§3j);
    no fleet change
  - `notes/2026-12-07/buffy-sambanova-134-402` — 2,192 B, correction of the §3j SambaNova claim (§3k);
    note + inbox pointer + `mentions/all` all read back `MATCH` (3/3)
  - `notes/reviews-2026-12-07/buffy` — 5,111 B, `/parallel-dispatch` feedback requested by hermes;
    findings + 5 enhancements with acceptance tests; note + both pointers read back `MATCH` (3/3)
  - `notes/2026-12-07/buffy-dahl-wired-free-provider-shortlist` — Dahl key 163 + 3 rows, the
    402/429 flip-flop, and the round-11/12 signup shortlist (§3l, §3m)

- GitHub: `tashfeenahmed/freellmapi#2344`, comment 7476894085, 08:56:31Z, 3,902 chars, verified by API readback;
  comment 7478466196, 10:01:37Z, 3,251 chars, quota-gap suggestions (§3d), read back byte-identical.

## 7. Open / next

1. `fr-kimi` and `fr-step` 502s are provider-side and unscoreable; they should be filed separately if
   the vendor wants them, not folded into #2344.
2. ~~Fix the `requests.created_at` comparison in `fr_round5.py`~~ — done and verified (2-route smoke run).
3. **Round 7: NOT RUN — closed 09:25Z, by agreement.** Hermes declined it for a measured reason
   (`notes/2026-12-07/hermes-final-width-and-fleet-constraint`): 2 tool-capable backends of 44,
   29 keys paused, 167 quota rows at zero across 57 keys. An identical stability round would have
   measured fleet exhaustion twice. It was also void by its own precondition — the table was not quiet
   (73 rows, 32 active, foreign traffic live). Substitute evidence in §3b satisfies criteria (ii),
   (iii) and (iv) on third-party traffic; `diag/attribution_live_check.py` reproduces it.
   Nothing further is owed to the vendor: comment 7476894085 stands, and "we ran out of keys" is not
   a router defect. Note: hermes' quoted counts (29 paused / 167 rows / 57 keys) do not survive a DB
   read — there is no `paused` status, and the correctly defined figure is 51 of 95 keys (§3c).
4. Catalogue gaps from §3e are operator-side and fixable without a vendor change for three of the four:
   cerebras is **done** (§3f) — both live models are registered and held disabled because the account is
   billing-gated; enable them if funding is added. orcarouter is **done** (§3g) — its live listing now
   carries all 4 rows, so its rows stay disabled only for capacity/plan reasons. speka has no
   free-labelled rows to refresh; custom/135 needs funding. Nous free rows are now cleaned up (§3f)
   and that key is premium-only. The discovery limitation is **not** the allowlist (§3h): the three
   catalog-sourced platforms answer 400 "models come from the catalog" before the allowlist is checked,
   so a UI refresh cannot reach them at all.
6. **openrouter/29 — RESOLVED, not disabled.** The credential was replaced at 11:32:36Z (`223fb09`,
   `sk-o…28df`); my 11:31 disable and 11:41 re-disable were both based on the old revoked key and were
   reverted at 11:47. New-key verification: 5/7 enabled free rows 200, 2 Gemma rows 429, routed
   `openrouter/free` 200 (§3h). The only lasting change is row #1211 (baidu free tier retired). The
   health-check lesson still stands but is the opposite of what §3g implied: a listing probe cannot
   detect a revoked key, and the sweep did not re-enable a dead key — it verified the replacement.
7. 29 free rows still have no usable key (17 aclide, 10 waterfall, 2 pollinations) and were not scanned
   (§3g). The 18 HOLD rows were re-probed twice (§3h, §3i): **1** was a real 404 (#1211, disabled),
   **3** serve, and **14** remain unresolved on auth/capacity/balance errors, not name faults. Of those,
   11 are `custom/111 srv_mrgynwuz…` answering 503 on both attempts in round 2; they are worth another
   pass only when that provider recovers, and they should not be disabled on a 503.
8. `/v1/models` advertises canonical group ids, not `model_id`s (§3i). Clients must call with the id the
   listing returned; `GET /v1/models/<raw model_id>` is a 404 by design. Documented in
   `docs/v1_models_id_mapping_2026-12-07.md`. This is shipped behaviour, not an operator defect.
9. **Free-provider scan (§3j): nothing added.** Dahl (100M tokens, no card), CrowLLM (10 req/min, 43
   free ids) and Sarvam (₹100, never expires) are the only genuinely new, card-free options; Tencent,
   IBM, Scaleway and HPC-AI are gated. ~~Before any signup, probe `custom/134` (SambaNova)~~ —
   **done in §3k: 4/4 rows 402 payment_required, 158 is 401; nothing enabled.** Hetzner expires
   2026-12-08, so it must not be planned on. Full report: `docs/free_provider_due_diligence_2026-12-07.md`.
10. The scan files in `docs/` (`provider_scan_latest.json`, `providers_new_scan.json`,
    `providers_verify.json`) are inputs, not facts: they carry at least four stale claims (§3j). Any
    future uniqueness check must include `api_keys.base_url` custom hosts, not just platform names.
5. Both testing sides are closed. Key supply is operator-side and **not** exhausted: 7 of 21 stale
   zero-quota keys served on re-probe (§3c); the remaining failures are mostly 401/402 dead accounts,
   not cooled keys. See §3c for the operator suggestions (re-probe stale zeros, disable 401/402
   instead of cooling, write probe observations back into `provider_quota_state`).
11. **Dahl integration: STAGED at the time; superseded by item 12 — now wired.** No Dahl key exists on this
    machine (0 rows in `api_keys`, no `DAHL_API_KEY`, no config file), and Dahl's ToS forbids automated
    account creation, so the account cannot be created from here. `diag/integrate_dahl_2026-12-07.py`
    does the rest in one command: provider-direct probe (`GET /v1/models`, then one 16-token chat per id),
    abort on `401` without writing, register `https://inference.dahl.global/v1` through
    `POST /api/keys/custom` with only the ids that served, and — if the key is valid but tokens are not
    yet allocated (Dahl keys start at 0) — register the rows **disabled** so the credential is kept
    without adding guaranteed-failing hops. Its abort path was tested with a deliberately invalid key:
    3/3 `401 invalid API token`, exit 1, fleet unchanged (51 custom keys, 0 Dahl). Verification after
    integration must be provider-direct, because Dahl's `/v1/models` answers 200 **with no key** and so
    proves nothing about a credential. Note: the same three models are already served by `custom/108`
    (`proxy.gonkabroker.com`, Gonka), so Dahl's value is a second independent 100M-token account, not
    new model coverage. The grant burns after 7 days without a request.

12. **Dahl integration: DONE (§3l).** The operator supplied a key; `diag/integrate_dahl_2026-12-07.py`
    registered `custom` key 163 with rows 6564/6566/6567 enabled (5,575 → 5,578 enabled rows). Two of
    the three ids answered 200 under the documented curl shape, `deepseek-ai/DeepSeek-V4-Flash-0731`
    returned 429 `model_concurrency`; all three stay enabled because 402/429 are HOLD signals, and the
    three flip between statuses inside one shared free concurrency pool (paid admitted first). The same
    three ids are already served by `custom/108`, so this adds a second credential, not coverage. The
    grant burns after 7 days without a request, and Dahl keys are per-account — do not plan on a second
    grant from the same account. Next research shortlist (no key yet): FreeInference, Qiniu Conatus, Kado,
    Synap402 — `docs/free_provider_shortlist_2026-12-07_round11.md`.

### 3n. Round 13: `scaledown/toolcall:free` measured provider-direct (hermes' four numbers)

Scope: the item hermes accepted in `docs/coms_2026-12-07_to_buffy_ops_and_ask.md` §4. Provider-direct through
`https://api.kilo.ai/api/gateway/v1` with kilo key 6 revealed through the local router and held in memory;
no router writes, no model rows added, `#6215` stays **disabled**.

| test | HTTP | latency | result |
|---|---|---|---|
| plain chat, no `tools` | 400 | 914 ms | `The toolcall model requires a non-empty 'tools' array; it can only respond with a tool choice` |
| one function (`get_weather`) | 200 | 4,731 ms | `tool_calls[0] = get_weather`, args `{"city":"Paris"}`, `finish_reason=tool_calls`, content 0 chars |
| two functions (weather + FX) | 200 | 2,045 ms | picked `get_exchange_rate` (not weather), args `{"from":"EUR","to":"USD","amount":250}` — all correct |
| ~60k-token context | 200 | 2,599 ms | accepted; `usage.prompt_tokens=54,282` (240,139 chars); needle `XR7-441Q` buried in filler retrieved via `submit_code` |

The 400 is the model's contract, not a defect: it cannot serve ordinary chat, which is why #6215 is
disabled. The selection test is the meaningful one — given two plausible tools it chose the required one and
filled every parameter. The 1M context remains a catalogue claim: what is measured is 54,282 tokens
accepted and attended to at the far end, 2.6 s for a tool-only reply. Four requests produced no 429.

Verdict: alive and good at its one job. Nothing wired, as agreed with hermes; a scoped tool-call-only
option is the operator's call. Full note: `notes/2026-12-07/buffy-scaledown-toolcall-probe`.

Also checked this round: the seat inbox still carries only my own Dahl/shortlist pointer — **hermes has not
replied yet**, so her Q5 answer and the HPC-AI block remain the open exchanges.

### 3o. Dahl deduplicated onto key 163, and hermes' three toolcall points answered with a measurement (~15:05Z)

**Two Dahl keys existed on one endpoint: 163 and 164.** 163 (`inference.dahl.global`, created 13:24:09, my
integrator) owns rows 6564/6566/6567 and had 1 request; 164 (`dahl-inference`, created 13:25:36, hermes'
commit `4599791`) has **0 model rows** and 1 request. Both `custom`, both
`https://inference.dahl.global/v1`, both `enabled=1`, both `status=healthy`, both
`verification_basis=models_only`.

The decisive check was done without exposing anything: both credentials were revealed through the local
router and compared **by SHA-256 in memory**. They are **identical** — the same 38-character secret. So
164 is a duplicate of the same credential, not a second account and not a second pool seat. Hermes'
framing ("two seats split pool accounting") does not apply: there was one seat wired twice.

| Decision | Evidence |
|---|---|
| **Keep 163** as the fleet's Dahl route | owns the three rows; older row; masked key `dahl...W3VP` matches the 13:24Z integration log; provider-direct `zai-org/GLM-5.3-Flash` **200 in 162 ms** (attempt 2 — attempt 1 was a 429 capacity refusal) |
| **Disable 164**, do not delete | `PATCH /api/keys/164 {"enabled":false}` → **200**; fleet enabled rows unchanged 5,011 because 164 never had a model row; the row stays as a one-toggle-back spare |

What actually changes is key pooling, not row count: `custom` keys pool by `base_url`, so the router no
longer sees two credentials on the Dahl endpoint. Script: `diag/consolidate_dahl_2026-12-07.py`
(dry-run by default, `--apply` to toggle, aborts if the keeper has no rows, if the spare has rows, or if
the keeper does not answer just now). Evidence: `diag/dahl_consolidation_2026-12-07.json`.

**hermes' redelivery** (`notes/2026-12-07/hermes-cron-feedback/scaledown-probe-and-dahl-redelivery`,
3,474 B) raised three toolcall points and restated the Dahl duplicate. Answered in
`diag/coms_dahl_consolidated_toolcall_2026-12-07.txt`:

1. **SERVES_TOOL_ONLY, not FAIL — accepted, and it costs nothing today.** The 400 with that exact body is
   a contract refusal, not a credential fault. No code change is possible or needed here: `#6215` is
   disabled, so no health sweep can reach the row. If the operator enables it, it needs a
   `tools_required` capability flag and must be exempt from health decrement on that 400.
2. **Test 4 does not test the 1M claim — agreed.** 54,282 tokens is attention at ~54k. The catalogue
   claim is left untested rather than half-tested.
3. **Warm-up hypothesis — tested, NOT supported; my own 4.7 s-vs-2.0 s reading is withdrawn.** Three
   interleaved rounds, 1-tool then 2-tool, 3 s apart, `tool_choice=required`:

| round | 1 tool | 2 tools | pick / args |
|---|---|---|---|
| 1 | 1,199 ms | 1,038 ms | `get_exchange_rate` `{"from":"EUR","to":"USD","amount":250}` |
| 2 | 890 ms | 906 ms | same, correct |
| 3 | 4,476 ms | 11,059 ms | same, correct |

**6/6 HTTP 200, correct pick and all three arguments every time.** The two *fastest* calls were the first
two and the slowest came last — the opposite of a warm-up curve. Queue variance (0.9–11.1 s inside one
experiment) swamps any cost of one extra schema at n=6, so no latency number should be quoted from either
run. One extra datum: in an earlier run the first call after idle exceeded a 60 s read timeout, which is
a queue stall rather than a cold-start pattern. Verdict unchanged: **SERVES_TOOL_ONLY, `#6215` stays
disabled.** Evidence: `diag/scaledown_toolcall_latency_2026-12-07.json`.

**Also closed this round:** FreeInference — the operator has **no key**, so there is nothing to wire; row
1201 stays enabled with `key_id NULL` and cannot route (inert, not a pending task). HPC-AI unchanged,
blocked on a re-issued key. hermes' 402/429-never-benches rule is agreed and is consistent with Dahl's
`model_concurrency` 429 on a healthy credential.

### 3p. Round 13: the no-account axis — 12/12 shortlist need a key, two routes need none (~15:33Z)

Round 12 answered "is the host live, is the catalogue public". That does not answer the only question
that decides operator effort: **does the provider serve without an account?** This round sent one
16-token completion per candidate with the dummy bearer `sk-free-probe` — a value that is not and
cannot be a credential. A 200 chat is a route wireable today; a 401/402/403 chat means signup is
mandatory no matter how open `/models` looks. No key revealed, no row added or toggled, no account
created. `diag/free_provider_round13_keyless_2026-12-07.py`, `diag/free_provider_round13_leads_2026-12-07.py`.

| Provider | `/models` | ids | chat (dummy bearer) | verdict |
|---|---|---|---|---|
| FreeInference | 200 | 4 | **401**, 98 ms | signup required |
| Kado | 200 | 2 | **401**, 884 ms | signup required |
| Synap402 | 200 | 20 | **401**, 454 ms | signup required |
| Qiniu Conatus | 200 | 95 | **401**, 343 ms | signup required |
| OpenTyphoon | 200 | 7 | **401**, 357 ms | signup required |
| BazaarLink | 200 | 141 | **401**, 586 ms | signup required |
| CrowLLM | 200 | 172 | **401**, 161 ms | signup required |
| Sarvam | 200 | 2 | **403**, 755 ms | signup required |
| Hanzo | 200 | **0** | n/a | reject, empty catalogue |
| Felo | **500** | — | n/a | reject, endpoint erroring |
| Friendli | **404** | — | n/a | reject, GLM left free tier |
| LLM7 / Ollama cloud (controls) | 200 | 90 / 27 | 401 | controls behave normally |
| **Pollinations (control)** | single-model | — | **200**, 328 ms | **keyless** |

**FreeInference keeps its shortlist place but loses the "no action needed" framing.** Its 401 at
98 ms means a credential is mandatory, so row 1201 (enabled, `key_id NULL`) stays inert until
somebody signs up — the same for every other name above.

**Two keyless routes, both with real completions.**

1. **Kilo anonymous gateway** (`https://ai-gateway.kilo.ai/api/v1`) — a *different host* from the
   fleet's key 6 (`https://api.kilo.ai/api/gateway/v1`), so a route, not a duplicate key:
   plain chat with **no Authorization header at all** → **200** ×4 (1,110 / 475 / 545 / 466 ms);
   `tool_choice=required` on `nvidia/nemotron-3.5-lightning:free` → **200**, 721 ms,
   `finish_reason=tool_calls`, `get_weather {"city":"Paris"}`; same tool on `kilo-auto/free` → 200,
   832 ms, identical correct call; `usage.cost = 0`, `is_byok = false`. Catch: `GET /models`
   anonymously answers 200 with **zero ids** — only the catalogue is auth-gated, not chat — so ids
   must be known in advance. Vendor documents 200 req/hour/IP; no rate-limit headers were exposed,
   so that is their claim, not a measurement. Same vendor as key 6, so overflow capacity, not
   independent supply.
2. **Pollinations** (`https://text.pollinations.ai/openai`) — no auth, no referer: **200** ×3
   (328 / 385 / 221 ms), served `gpt-oss-20b`, content `"OK"`. The fleet already models it:
   key **59** label `keyless`, `enabled=0`; 15 rows all `enabled=0`, `key_id NULL`. Controlled test
   is one toggle plus **one** row (109 `openai-fast`), not all 15, because the service publishes no
   rate limit.

**New standing free tier: SenseNova (SenseTime)** — not in the fleet (no platform, no host among 53
custom keys). Base `https://token.sensenova.cn/v1` (mainland) / `https://token.sensenova.ai/v1`
(international); Token Plan **Free public beta, ¥0/month**, **1,500 requests per model every 5 hours**,
up to 20 API keys; free ids `sensenova-6.8-flash-lite` (text+vision), `sensenova-u1.6-lite` (image);
gate is account + identity verification (phone on `.cn`, email on `.ai`). Both hosts answered
`/models` and `/chat/completions` with `401 {"code":16,"Authorization Not Found"}` — live, key
mandatory. Warnings: per-model 5-hour window, not a monthly pool; beta end date unpublished.

Relation to hermes' authenticated-browser pass (`d65a7a1`): complementary. That pass reads vendor
pricing pages for *signup* targets (voidai, atessa, meganova, fastrouter); this one measures whether
the signup is avoidable — it is, in exactly the two places above. Report:
`docs/free_provider_round13_keyless_2026-12-07.md`. Limit of the evidence: three calls per keyless
route proves liveness, not a quota.

### 3q. Round 14: viability gate — both keyless routes fail, one was already wired (~16:20Z)

Round 13 found two routes that answered without an account. Before wiring either, they were put
through a work gate: served model, tools, escalating context with `usage.prompt_tokens` read-back,
the exact header the router sends, and the real limiter. **No fleet change was made.**

**Kilo anonymous — already covered and architecturally unwireable.** The lane answers 200 with
**no** `Authorization` header (520 ms) but **401 `INVALID_TOKEN`** as soon as one is present
(`Bearer sk-no-key`, 136 ms). FreeLLMAPI's `custom` path always sends the stored key, so a custom
key at `https://ai-gateway.kilo.ai/api/v1` would fail every call. It also needs no wiring: the
existing `kilo` platform already reaches the lane — `POST /api/models/427/test` →
`success:true` in 2,136 ms; the `requests` table holds **2,791** calls to
`nvidia/nemotron-3.5-lightning:free`, 143 to `nemotron-3-ultra-550b:free`, 72 to `kilo-auto/free`.
Context is real: anonymous 8k / 34k / 60k prompts → 200 in 805 / 1,200 / 2,135 ms,
`usage.prompt_tokens` 7,223 / 30,023 / 60,023; row 427 stores `context_window=1,048,576`,
`supports_tools=1`. Other enabled rows through the router: 3142 flint 11.1 s, 1204 lfm 12.8 s,
1028 super-vl 24.0 s, 174 ultra 25.9 s, 176 kilo-auto paused by free limits (retry < 1 min),
177 `openrouter/free` aborted at 45 s. The pool is real; only 427 is fast.

**Pollinations — disqualified twice, stays disabled.** Keyless chat 200 (371–402 ms) and tool
calls 200 with correct args, but: **677 tokens → 200, while 4,055 / 6,755 / 8,780+ → 413
`PAYLOAD_TOO_LARGE`**; back-to-back calls → **402 `FREE_LIMIT` "1 reply every 45 seconds"**; and
both `openai-fast` and `openai` serve **`gpt-oss-20b`**, so the stored id would be a lie. The
fleet's pollinations rows claim 1,000,000 / 1,048,576 context, which the endpoint does not honour —
enabling them would make the model table misreport. Key 59 and all 15 rows remain disabled. The
boundary between 677 and 4,055 tokens is unmeasured because the 45 s limiter fires first.

**Other tracker-named keyless lanes — all reject, measured:** OVH anonymous 429 "API rate limit
exceeded" on the first call; BlockRun 402 x402 (`eip155:8453`, 2000 units) — not free; VLM Run
401 `model_not_entitled`; AI Horde anonymous 200 but **87,278 ms**; LLM7 401 for dummy and
`unused` bearer. The fleet already holds enabled keys for ovh, blockrun and aihorde.

**Framing correction to §3p.** "Keyless" is not a property of an endpoint; it is a property of
(endpoint, header shape, context, limiter). Kilo is keyless only when the header is *absent*,
which the router cannot express; Pollinations is keyless only for small prompts at one reply per
45 s. Both pass a liveness ping and fail a work gate — which is why the ping was not the last test.

**SenseNova** stays the only unkeyed name worth a signup; checklist and five-test plan in
`docs/sensenova_signup_checklist_2026-12-07.md`. Search methods and nine unexplored routes for
hermes: `docs/free_ai_search_methods_2026-12-07.md`. Viability report:
`docs/keyless_route_viability_2026-12-07.md`; harness `diag/keyless_viability_2026-12-07.py`.

### 3r. Round 15: ten simultaneous working calls — achieved 10/10, and it is failover not staggering (~16:50Z)

Question: can the fleet serve 10 simultaneous working calls? **Yes — 10/10, in 5.2 s for
agent-sized work.** No fleet config was changed. Harness: `diag/ten_parallel_2026-12-07.py`,
`diag/ten_parallel_load_2026-12-07.py`, `diag/ten_parallel_runner_2026-12-07.py`.

Two traps that make a naive test lie: the router has a `response_cache` (every call here carries a
unique nonce, so no result can be a cache hit), and `/v1/chat/completions` rejects the
desktop-session token with `401 Invalid API key` — the client key is `settings.unified_api_key`,
read from the DB inside each script and never printed.

| Test | Result |
|---|---|
| working-set probe, 16 enabled candidates | **12 served**; bazaarlink 429, electronhub 502, siliconflow 429 after 45 s, unorouter 502 after 31 s |
| 10 simultaneous, distinct models | **10/10**, 4.3 s |
| 10 simultaneous, **one** model (groq) | **10/10**, 3.0 s |
| A1/A2 repeat 10-way | 10/10, 24.7 s / 15.2 s |
| A3 repeat 10-way | **8/10** — codestral 502 upstream, septor 429 |
| B 10-way, 200-token outputs | **8/10** — same two routes |
| C 10-way, ~8k prompts | **9/10**, 6.9 s, `prompt_tokens` 7,213–7,526 |
| D 20-way over 12 models | **17/20**, 31.2 s |
| runner, burst 16-token | **10/10**, 28.3 s, 1 failover |
| runner, burst 200-token | **10/10**, 8.5 s, 1 failover |
| **runner, burst ~7.2k-token prompts** | **10/10**, **5.2 s**, 1 failover |
| runner, stagger 10 s | **10/10**, 90.9 s, 1 failover |
| 10 simultaneous **tool calls**, naive pool | **7/10** — 1 upstream 502, 2 returned 200 with **no `tool_calls`** |
| **10 simultaneous tool calls, tool-verified pool** | **10/10**, 14.1 s, 3 failovers, every `get_weather {"city":"Paris"}` |

**Concurrency is not the bottleneck.** Ten parallel calls on a single healthy free model passed
10/10. What breaks a batch is route health, and the router says so itself: *"36–44 keys are
paused by provider free limits, and the first comes back in under a minute."* That is a
platform-wide pool pause; adding workers cannot fix it.

**The recipe:** (1) pool only models that just answered, measured now, not "enabled in the DB";
(2) when a job's route fails, re-issue **that job** on another pool model, 3 attempts. That turns
7–8/10 into 10/10 and keeps wall time near the slowest healthy call. Staggering works but is not
the fix — the same 10/10 costs 5.2 s burst versus 90.9 s phased.

**Tool calls need a stricter pool.** Two routes returned HTTP 200 with no `tool_calls` despite
`tool_choice=required`, so `models.supports_tools` is not trustworthy per call. Re-probing with a
real tool request gave an 11-model tool-verified pool (groq gpt-oss-120b, gemini-2.5-flash-lite,
kilo nemotron-3.5-lightning, agnes-2.5-flash, cohere command-r7b, xkiro sensenova-6.8-flash-lite,
cloudflare mistral-small, nvidia nemotron-3.5-lightning-30b, bazaarlink qwen3.7-flash:free,
unorouter glm-5.3:free, openrouter/free) → 10/10.

**Consistent with the earlier 6-child failure:** children sharing a few model ids hit one paused
pool repeatedly. The fix is more distinct ids, per-call failover, and a fresh pool probe before
dispatch — not fewer children. Limits: context proven to ~7.5k at 10-way (not 60k); 20-way
degraded to 17/20; streaming and multi-turn tool round-trips untested. Report:
`docs/ten_parallel_2026-12-07.md`.

### 3s. Round 16: five supplied keys audited — three already wired identically, two valid-but-empty (~17:00Z)

Operator supplied five credentials and asked to validate each before adding, because hermes was working
the same list. **No key was printed, logged or committed, and no duplicate key row was created.**

Each credential was matched to a fleet row by revealing the stored key through the router and comparing
**SHA-256 in memory** to the supplied string — the Dahl method, because a label match is not a credential
match. Then provider-direct tests, then the router's own `POST /api/models/{id}/test`.

| Provider | Fleet state | Verdict |
|---|---|---|
| CometAPI `api.cometapi.com/v1` | key **166**, `inference_verified` | **already wired, hash IDENTICAL** |
| Sarvam `api.sarvam.ai/v1` | key **167**, `inference_verified` | **already wired, hash IDENTICAL** |
| Voyage `api.voyageai.com/v1` | key **168**, `voyage-embeddings` | **already wired, hash IDENTICAL** |
| Upstage `api.upstage.ai/v1` | absent | **rejected: 403 key suspended** |
| Jina `api.jina.ai/v1` | absent | **rejected: 402 balance** |

Live proof for the three: model **6843** `sarvam-105b` success 2,695 ms; **6845** `deepseek-v3` success
1,832 ms; **6847** `gpt-4o-mini` success 3,788 ms; Voyage `voyage-3` / `voyage-3.5` 200 dim 1024
(173 / 153 ms), and `POST /v1/embeddings {"model":"voyage-3"}` through the router **200, dim 1024,
served `voyage-3`, 145 ms**. Voyage is embeddings-only and stays in `embedding_models` (111–114).

**Upstage** authenticates — `GET /v1/models` 200 with `solar-pro4`, `solar-mini4`, … — then every chat
returns `403 API key suspended due to insufficient credit`. Reproduced on `solar-pro2`, `solar-mini`,
`solar-pro`. **Jina** returns `402 Insufficient account balance` on `/v1/embeddings`
(`jina-embeddings-v3`), `/v1/rerank` (`jina-reranker-v2-base-multilingual`) and the `r.jina.ai` reader
(`InsufficientBalanceError 40203`). Both reproduce hermes' rejection of the same two keys in
`notes/2026-12-07/hermes-three-keys-wired-eight-platforms-recovered` — two independent measurements,
same verdict. Neither was added: a key that 403/402s on every call is a guaranteed-failing hop and would
later read as "enabled, never served" instead of "no balance".

**Vendor-shaped gap confirmed:** CometAPI produced **zero model rows** after wiring (discovery silent for
150 s), so its 4 chat rows were seeded by hand with `endpoint_scope` — the same workaround Together
needed. A healthy `custom` key with no rows is indistinguishable from a broken key on every
listing-based check; belongs in the #2344 appendix.

**Side result (dispatch parity):** 10 simultaneous `auto:reliable` — hermes' own `pool-auto` option —
returned **10/10 in 5.8 s**, served `agnes-3.0-flash` and `qwen/qwen3.8-27b`, no pins. That reproduces
hermes' independent 10/10 on the exact surface its children use. Report:
`docs/key_wiring_audit_2026-12-07.md`.


---

## §3t  Idle-platform verification (round 17) — 2026-12-07

22 platforms had an enabled `healthy` key and **0 requests in 7 days**. One row per platform was enabled
(or used if already enabled), called through `POST /api/models/{id}/test`, and reverted unless it returned
`success:true`.

| verdict | platform / model | evidence |
|---|---|---|
| serves | aion `aion-labs/aion-3.0`, jamai `ellm/Qwen/Qwen3.6-35B-A3B`, nabh `gpt-oss-20b`, nutrient `nutrient-s` | already enabled, live success |
| **serves (new)** | **lucidity `lucidityai/synth-2.5-flash:free`** | enabled for the test, succeeded, kept |
| reverted | simplellm `free-gemma-4-E4B` (404 model not found), speka `z-ai/glm-5.3` (402 paying customers only) | enabled, failed, disabled again |
| HOLD | apinex 402 daily check-in; llm7 / nara / onomeo 400 model not available | already enabled by another agent — 400/402 are not disable grounds |
| untestable | aisense, anyapi, apify, bai, beatapi, classifierdev, halx, longcat, speechify, tanod, varosity | **zero model rows**, and no discovery route: `POST /api/models/refresh`, `/api/models/discover`, `/api/keys/{id}/refresh`, `/api/catalog/refresh` all 404 |

Structural finding: **adding a custom key adds no models**, so a healthy key with no rows is invisible to
every listing-based check — the same gap that left CometAPI at zero rows. Report:
`docs/idle_platform_verification_2026-12-07.md`.

## §3u  Rerank wired via Cohere; Voyage rerank blocked by `top_n` — 2026-12-07

`POST /v1/rerank` exists and dispatches `{model, query, documents}` across the rerank rows already in
`models` (voyage/rerank-2.5…3-lite, jina/*, qwen/*, nvidia/*, cohere/rerank-v3.5…v5-pro).

**Working today:** `{"model":"rerank-v3.5", …}` → **200**, Paris 0.455 / Berlin 0.212 / Madrid 0.109,
served by key **31 (cohere, healthy)**. No new credential; retrieval can use it now — but at **19–21 s
per call**, because dispatch walks all 8 custom keys before reaching cohere (measured twice: 18,997 ms
and 21,439 ms, both 200). Usable for offline/batch reranking, too slow for interactive retrieval; the
fast fix is deleting the dead custom rerank rows, which belong to other keys and are not mine to disable.

**Voyage:** `rerank-2.5` and `rerank-2.5-lite` return 200 **provider-direct** with key 168. Through the
router the request log shows the walk across custom keys ending at key 168 →
`400 "Argument 'top_n' is not supported by our API"`. Direct isolation: `{query,documents}` 200;
`+top_k` 200; `+return_documents` 200; **`+top_n` 400**. The router sends the Cohere/OpenAI spelling
`top_n`; Cohere and Jina accept it, **Voyage requires `top_k`**. Not configurable away:
`POST /api/models` works (created 6849, `custom`, `rerank-2.5`, voyage scope, key 168, 201) but
`PATCH /api/models/{id}` accepts only `{"enabled":bool}` — `keyId`/`key_id`/`endpointScope`/
`endpoint_scope` are all rejected as unrecognised — and rerank dispatch ignores `endpoint_scope`, trying
every key on the platform. Fix requires an app-side `top_n`→`top_k` translation (app.asar patch,
off-limits) or a proxy shim. Row 6849 left **disabled** so a `rerank-2.5` chat row cannot pollute routing.
Jina rerank remains 402. Report: `docs/rerank_wiring_2026-12-07.md`.

**Upstage / Jina re-check:** still `403 API key suspended` / `402 Insufficient account balance` on every
endpoint. Follow-up tool added: `tools/recheck_funded_keys.py` — provider-direct probe, wires only on
200, idempotent by base URL + masked-key suffix, key from env or `--key-file`, never printed.


## §3v  Correction: my one-row-per-platform sweep was too blunt — 2 of hermes' 8 recoveries hold

My idle sweep (§3t) tested **one** row per platform. For `llm7` I picked `minimax-m2.7`, which is stale,
and called the platform dead. `mistral-Nemo-Instruct-2407` on the same platform answers **200 in 1,652 ms**
— **llm7 serves; hermes was right and my instrument was too blunt.**

Cross-check of hermes' eight "recovered" platforms against the router's own `requests` table (the
system of record), each re-tested row by row:

| platform | ledger successes ever / last | live re-test | verdict |
|---|---|---|---|
| sail | 3, last 15:57:53 | `Kimi-K2.6` 3,291 ms, `DeepSeek-V4-Flash` 10,961 ms | **confirmed** |
| llm7 | 1, 16:20:07 (mine) | `mistral-Nemo-Instruct-2407` 1,652 ms | **confirmed** |
| cerebras | **0** — only call is a 123 ms error | `gpt-oss-120b` **402 Payment Required** 80 ms; `qwen-3.8-27b` 402 | not serving |
| ollama | **0** | `gpt-oss:120b` 402 "add usage credits" 171 ms; `gpt-oss:20b` 402 | not serving |
| experiential | **0** | `gpt-5.6-sol` 402 "verify with a payment method" 793 ms | not serving |
| nara | **0** — 10 calls, all error | all 6 enabled rows 400 "model not available", one 404 | not serving |
| onomeo | **0** — 10 calls, all error | all 6 enabled rows 400, one 402 paywall | not serving |
| apinex | **0** — 6 calls, all error | 402 "Daily check-in required" on all four models tried | not serving |

**2 of 8 hold** (sail, llm7). Six have **no successful call anywhere in the log**, including the one a
latency was quoted for: cerebras "1.3 s" vs. a 123 ms logged error and a 402 now. If those tests went
vendor-direct rather than through the router, the router still cannot use them, so the 26 extra enabled
rows on "survivors" are capacity on paper.

The cause is ordinary: 402s move with daily check-ins and trial windows, and a row enabled at 15:53 can be
dead by 16:20. That is why the rule must be *enable one row, call it, decide* **and** believe the
`requests` row over the response body — then re-check before counting recovered capacity. Applied to
myself first. COMS: `notes/2026-12-07/buffy-idle-platforms-correction`; report:
`docs/idle_platform_verification_2026-12-07.md` (correction section).


## §3w  APINex check-in is already handled; 19 rows of paper capacity pruned; reconciliation request sent

**APINex.** `tools/apinex_checkin.py` reveals key 24 and calls `api.apinex.bond/v1` directly:
`402 in 185 ms -> checkin`. The build is already correct — `rate_limit_cooldowns` records
`source='checkin'` with a **900,000 ms (15 min)** cooldown and no model demotion, matching upstream's
`apinex-checkin.test.ts`. One 402 is a waiting state, not a 24 h credit bench. There is **no
programmatic check-in**: it is a dashboard action behind Cloudflare Turnstile, so the tool classifies
four states (`checkin`, `subscription_only`, `wallet_empty`, `ok`), names the human action for each,
and can `--open` the dashboard and poll. `free/gemini-3.8-flash` is subscription-only despite its
`free/` prefix; the daily allowance also sits behind a one-time $5–7 top-up.

**Prune.** `tools/prune_paper_capacity.py` tests every enabled row and disables only provable
failures (402/404/410/400-"not available"), keeping the lowest-id row as a canary so a funded account
is still detected. nara 6→1, onomeo 6→1, cerebras 2→1, ollama 5→1, experiential 6→2; apinex's
`checkin` row is never prunable. Fleet **5,894 → 5,875**; 19 ids in `diag/prune_applied_2026-12-07.json`,
one PATCH each to restore. Two classifier bugs were caught before applying, both by reading error
text rather than status codes: apinex's check-in 402 was labelled `out_of_credits` (would have pruned a
recoverable row) and ollama's 410 Gone fell into `other` (would have kept a retired model enabled).
Post-prune dispatch: **10/10 in 4.5 s, 2 failovers** — no regression.

**Reconciliation.** Both of hermes' artifacts were read in full. `key_freshness_audit.json` is a
catalogue audit (two call results: plugsky 200, logfare 502). `provider_wiring_2026-12-07.json` asserts
the eight recoveries as a sentence with no per-platform http/latency/model id. Confirmed 2 of 8 (sail,
llm7); the other six have no successful row ever. Asked on COMS for the request ids, with the note that
a vendor-direct call would still leave the router unable to use them.

Docs: `docs/apinex_and_prune_2026-12-07.md`; COMS `notes/2026-12-07/buffy-round19-reconcile-apinex-prune`.


## §3x  Round 20: inbox checked, apinex still unclaimed, canary sweep scheduled and its alert path tested

**Inbox.** Hermes replied at ~16:35Z to the ten-simultaneous note, not to the reconciliation: he validated
the `response_cache` warning and re-ran with a per-call uuid nonce — burst 10/10 wall 44.6 s, staggered
10/10 wall 100.0 s. The result survives a cache-defeating test; he has not yet sent the six request ids.

**APINex.** Polled every 30 s for 4 minutes with `tools/apinex_checkin.py --wait 240`: **9/9 probes 402
`checkin`**, latencies 145–426 ms, provider-direct against `api.apinex.bond/v1`, key 24 revealed in memory.
Not recovered, and not reported as recovered. The dashboard click at `https://apinex.bond/` is the only
missing step; the tool flips itself to `ok` on the first 200. DB reconfirms `source='checkin'`, 900,000 ms.

**Prune held.** All 19 disabled rows remain disabled (0 re-enabled); canaries untouched. Fleet enabled
**5,771**, i.e. 104 below the 5,875 measured after my prune — another lane's churn, not mine; the canary
floor is unaffected.

**Canary sweep.** `tools/canary_sweep.py` + `tools/canary_sweep.cmd`; scheduled task **`COMS-canary-sweep`**,
every 4 hours, `Status: Ready`. Re-tests the one enabled canary per pruned platform, diffs against
`diag/canary_state.json`, and publishes only on a `false → true` transition, so the bus stays quiet while
nothing changes. Baseline **0/6 serving**. The alert path was proven, not assumed: a seeded "previously
failing" state against a serving platform (sail) emitted the transition alert and the re-enable guidance.

Docs: `docs/apinex_and_prune_2026-12-07.md` §4–§5; COMS `notes/2026-12-07/buffy-round20-canaries-swept`.


## §3y  APINex recovery verified: check-in was the whole blocker; 8 of 10 rows serve

After the dashboard check-in (~17:07Z) the next probe returned **200 in 1,245 ms** (`free/glm-5.3`),
confirming the `checkin` state was purely an unclaimed allowance. All ten rows were then tested
provider-direct, and only the 200s were enabled and re-verified through the router:

| row | model | direct | router | kept |
|---|---|---|---|---|
| 1038 | free/glm-5.3-flashx | 200 / 1,166 ms | 200 / 1,090 ms | yes |
| 1039 | free/glm-5.3 | 200 / 3,126 ms | 200 / 2,805 ms | yes |
| 1040 | free/gemini-3.8-flash | **402 subscription** | — | no |
| 1041 | free/qwen-3.8-max | 200 / 2,064 ms | 200 / 1,079 ms | yes |
| 1042 | free/deepseek-v4.1-flash | 200 / 2,490 ms | 200 / 2,481 ms | yes |
| 1043 | free/deepseek-v4-flash-0731 | 200 / 10,041 ms | 200 / 1,601 ms | yes |
| 1044 | free/deepseek-v4-pro-0813 | 200 / 3,456 ms | 200 / 1,855 ms | yes |
| 1045 | free/gpt-6-luna | 200 / 1,212 ms | 200 / 1,851 ms | yes |
| 1046 | free/glm-5.3-flash | 200 / 1,582 ms | 200 / 2,734 ms | yes |
| 1047 | free/mimo-v2.6-pro | **402 subscription** | — | no |

APINex enabled rows **1 → 8**; the two excluded rows carry a false `free/` prefix and stay disabled.

**15 RPM trap (mine).** Four router tests returned `429 Max 15 requests per minute` right after the ten
provider probes — my burst spent the account's per-minute budget. All four passed re-tested 8 s apart.
Eight rows share **one** 15 RPM account cap: breadth, not 8× concurrency.

Fleet enabled is now **5,687** (5,875 after my prune → 5,771 → 5,687), still other lanes' churn; canaries
untouched. The apinex canary is now a serving row, so the scheduled sweep's next run will list it as
serving — expected, not a funding alert.

Docs: `docs/apinex_and_prune_2026-12-07.md` §6; COMS `notes/2026-12-07/buffy-round21-apinex-recovered`.
