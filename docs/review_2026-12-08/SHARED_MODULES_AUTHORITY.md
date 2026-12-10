# Shared modules across FTE and this repo: which copy is the authority

Date: 2026-12-08. Status: enforced by test + daily sync.

## The defect

`ci_anchor_gate.py` — the authority for the hub's four headline benchmark
anchors — existed twice:

| file | repo | PC-09 anchor |
|---|---|---|
| `tools/ci_anchor_gate.py` | FTE (`findtorontoevents_antigravity.ca`) | 10.7 BEATS (then correct; 9.4 since 2026-12-09) |
| `PLAN/tools/ci_anchor_gate.py` | this repo | **11.9 LAGS** (superseded) |

Nothing compared them. `tests/test_class_benchmark_regeneration.py` then did:

```python
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "PLAN", "tools"))   # a second insert(0) wins
```

Two `insert(0, …)` calls put `PLAN/tools` at index 0, and this repo had no
`tools/ci_anchor_gate.py` at all — so the stale copy always ran. The gate then
rejected the correct hub (`PC-09 MISMATCH stored 10.7 BEATS vs expected 11.9
LAGS`) and, on a hub reverted to the SPY proxy, produced **zero** failures:
it failed the right answer and passed the regression it exists to catch.

The stale number was the symptom. The defect is **two unsynced copies of a
canon** — so the repair is one copy plus a guard, not a corrected constant.

## The decision

**FTE is the authority for every module listed here.** This repo *vendors*
FTE's file where the copies must not differ and records a fork, with both
digests pinned, where they legitimately do.

The inventory is `tools/shared_modules_authority.json` — one place, machine
readable, checked by `tools/check_shared_module_authority.py`. Digests are
sha256 over **LF-normalised** bytes, so `core.autocrlf` cannot make a Windows
checkout disagree with the Linux CI checkout (a raw byte hash would).

| module | authority | relationship | guard |
|---|---|---|---|
| `tools/ci_anchor_gate.py` | FTE | vendored, byte-identical | sha256 pin + anchor-table equality (live `CANONICAL` == pinned table) + gate accepts the published hub / rejects a PC-09 revert |
| `tools/check_benchmark_windows.py` | FTE | vendored, byte-identical | sha256 pin |
| `tools/__init__.py` | FTE | vendored, byte-identical | sha256 pin |
| `tools/check_class_benchmarks.py` | FTE | **forked-superset** — this copy adds hub-path precedence and `panel_file` provenance checks the upstream lacks | both digests pinned; daily sync flags either side moving |
| `tools/hc_gates_python.py` | per-repo dashboard (`audit_dashboard/hc_filter.js` + `config/hc_gate_params.json`) | **forked** — FTE's copy carries the later config-driven COMMODITY floor; this copy hardcodes 0.55 and defaults `trustScoreMinOther` to 6 | both digests pinned; `tests/test_hc_parity.py` + daily sync |

`PLAN/tools/ci_anchor_gate.py` is now a **shim**: it loads the authority by file
path, re-exports it, and contains no anchor values. `pages.yml` calls
`tools/ci_anchor_gate.py` directly. The shim stays only so old callers keep
working; it is guarded by `test_plan_shim_carries_no_canon`.

The sweep that found this is repeatable: with a FTE checkout available,
`check_shared_module_authority.py --upstream-root <path>` walks `tools/` and
`PLAN/tools/`, and fails when a `.py` name exists upstream but has no inventory
entry. That is the shape `ci_anchor_gate.py` had.

## The `sys.path` order

`tests/test_class_benchmark_regeneration.py` now does:

```python
sys.path.insert(0, os.path.join(ROOT, "tools"))          # preferred: the authority
sys.path.append(os.path.join(ROOT, "PLAN", "tools"))     # fallback: the shim
```

`test_preferred_tools_path_wins_over_the_plan_fallback` reproduces both orders on
a synthetic pair of modules and asserts the old order picks the fallback while the
new one picks `tools/`; `test_class_benchmark_test_sets_the_preferred_order`
parses this file so the order cannot regress back to two `insert(0, …)` calls.

## Changing the canon (the only correct procedure)

1. Edit FTE `tools/ci_anchor_gate.py` (`CANONICAL`, `AUTHORITY_CHANGED`).
2. Bump FTE `tools/anchor_canon.pin.json` — FTE `tests/test_anchor_canon_is_pinned.py`
   goes red until the pin matches, which is the authority-side ratchet.
3. Copy the file here **byte-for-byte** and update
   `tools/shared_modules_authority.json`: `sha256_review` +
   `sha256_upstream_at_pin` + `anchor_canon` + `pinned_commit`.
4. `python tools/check_shared_module_authority.py --upstream-root <FTE checkout>`
   must print OK; then run `python tests/test_shared_module_authority.py`.

The daily `.github/workflows/shared-modules-sync.yml` shallow-clones FTE main and
re-runs step 4, so a canon move on either side alone is red within a day — the
reason this is "vendor it and sync it in CI" rather than "read FTE over the
network from a unit test".

## Open follow-ups (not done here)

- `tools/check_class_benchmarks.py`: upstream the hub-path precedence and the
  `panel_file` provenance checks into FTE, then re-vendor and drop the fork.
- `tools/hc_gates_python.py`: reconcile the two ports (FTE's config-driven
  commodity floor + lazy per-class-cost import vs this copy's hardcoded 0.55),
  then vendor one copy or declare the fork permanent in the manifest.
