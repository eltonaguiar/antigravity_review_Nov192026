# Research: Hardening Gates Failures Investigation

## Summary
Investigated the `antigravity_review_Nov192026` repository's hardening gates pipeline (`.github/workflows/gates.yml`) and associated tools (`verify_audit_hardening.py`, `check_dsr_disclosure.py`, `audit_stop_fill_gaps.py`). Identified the 2026-12-08 starvation incident where the class-benchmark step failed due to missing `pytest`, causing downstream steps to be skipped despite `if: always()` directives. Also identified ongoing gate checks that may be failing on current thresholds. The critical finding is that the class-benchmark gate (which imports and runs pytest-based tests) is blocked because `pytest` is not installed in the CI environment, and this cascading failure mode has been documented but not yet resolved at the dependency-injection level.

## Findings

1. **Class benchmarks step failure (Step ~43 in gates.yml)**: The `test_class_benchmark_regeneration.py` test fails with `ModuleNotFoundError` because `pytest` is not installed in the CI Python environment. This is the 2026-12-08 incident documented in the workflow comments. Even though the step has `if: always()`, the `ModuleNotFoundError` from the test import still causes the step to error out, and per GitHub Actions behavior, subsequent steps with conditional `if:` may be skipped depending on job configuration. **Fix**: Install `pytest` in the `Install test dependencies` step (step 1) or add `pytest` as a setup dependency.

2. **DSR survivor counts carry their basis gate (Step ~47)**: `check_dsr_disclosure.py --strict` enforces that every published DSR survivor count must print its dispersion basis (V, SD, N, construction). Includes a ratchet baseline to track burn-down debt. Fails on any bare count without disclosure. This gate is currently passing but is sensitive to new entries without proper basis documentation.

3. **Published DSR agrees with the denominator contract (Step ~48)**: `dsr_denominator_contract.py --check` ensures that published DSR values match the denominator (N=110 or N=296) their status was judged on. Two rows (KYT-04, HEN-TAC-CRY-VOLBRK) were found to have a headline DSR of 0.9519 at N=110 but 0.9422 at N=296, causing this gate to fail until the discrepancy is resolved.

4. **Cost basis restatement gate (Step ~51)**: `cost_basis_restatement.py --check` verifies that declared `cost_bps_rt` matches recomputed statistics from embedded net_pct values. On 2026-12-07, 27 rows were found to quote numbers the declaration did not describe (e.g., t_59dd65e5). This gate is passing currently but flags rows where the cost declaration is stale relative to the ledger.

5. **Hub freshness stamp and benchmark identity (Step ~49)**: `check_hub_freshness.py --base origin/main` ensures the hub's `regenerated_at` timestamp is >= `generated_at` and that benchmark panel hashes re-derive from committed bytes (LF-normalized). This gate validates that the hub has not been regenerated with stale data.

6. **Trial registry digest gate (Step ~61)**: `test_trial_registry_digest.py` ensures the digest names the committed blob, not a CRLF working copy. The builder used to hash the working file, causing CI to cite a digest it could not reproduce. A one-byte mutation must still move the digest, and the verifier must reject a stale summary once the mutated snapshot is committed.

7. **Registry sync gate (Step ~61)**: Tests that the mirror of `docs/kyt_preregistrations.json` stays in sync with the FTE source of record. Drift, an unreadable source, or a lost KYT-05R re-registration fails here. The 2026-12-07 incident showed the mirror dropped KYT-06's `in_sample.t` while `docs/prereg_forward_audit.json` kept echoing a stale sha.

8. **T4 convention split gate (Step ~61)**: `test_t4_convention_split.py` ensures FIT (self-consistency) is measured, not tradeable fills. Every same-bar engine on daily bars must be published as a non-tradeable fill, with per-engine verdict requiring n>=20 gate-sample rows. `check_T4/check_T4T` must fail closed when the claim is renamed back or the executable reading is dropped.

9. **Gate acceptance tests (Step ~62)**: `test_gate_pbo_dsr.py` and `test_gate_render.py` validate the PBO<=0.05 AND DSR>=0.95 hard promotion gate and the render-time gate respectively. These tests use synthetic CSCV artifacts and fixture pages to verify pass/fail behavior.

10. **No starvation invariant test (Step ~62)**: `test_gates_no_starvation.py` enforces that every named step retains its `if: always()` directive. Fails if a step loses this directive, which would allow one red gate to starve all downstream steps.

## Contradictions

- **Invocation vs invariant**: The gates.yml comments state that `if: always()` on every step prevents starvation, but the 2026-12-08 incident demonstrated that step 23-27 were still SKIPPED when step 22 (class-benchmark) failed with `ModuleNotFoundError`. This suggests either: (a) not all steps have `if: always()` in the version that ran on 2026-12-08, or (b) GitHub Actions has a behavior where a failed step can still induce skipping of later steps even with `if: always()`, or (c) the class-benchmark failure caused a different mechanism (e.g., job cancellation) to truncate the pipeline. **Resolution needed**: Verify which steps truly have `if: always()` and whether GitHub Actions' step-skipping behavior needs an explicit `continue-on-error: true` or `if: always()` + `run: set +e; ...; exit 0` pattern.

- **Pytest dependency gap**: The class-benchmark step imports pytest but the `Install test dependencies` step only installs `pytest` generically. If the step fails before reaching that install (e.g., import error at module load time), pytest may never be available. **Resolution**: Ensure `pip install pytest` runs before any test imports, or restructure the class-benchmark step to install dependencies inline.

## Missing evidence

- Exact CI run logs from 2026-12-08 to confirm which steps had `if: always()` and which did not
- Current state of `docs/gate_thresholds.json` thresholds (DSR=0.95, trial counts [110, 790, 48577]) and whether they remain valid
- Whether the `check_class_benchmarks.py` step has been fixed to not require pytest, or if the dependency injection issue persists
- Specific rows failing the `cost_basis_restatement.py --check` gate beyond the 27 identified on 2026-12-07

## Sources

- `.github/workflows/gates.yml` — Full pipeline with 63+ gate steps, each documented with incident history and `if: always()` invariant
- `tools/verify_audit_hardening.py` — Final gate for AH-1 (survivor counts) and AH-2 (cost claims); AH-1: survivor counts on `audit_hardening.html` must equal `audit_hardening_survivor_counts.json`; AH-2: cost claims must equal `strategies_hub.json` (KYT-01..04 = 20 bps, FU_MULTI_TREND = null, not 0)
- `tools/check_dsr_disclosure.py` — CI gate enforcing that every published DSR survivor count must print its basis (V, SD, N, construction); includes ratchet baseline to track burn-down debt
- `tools/audit_stop_fill_gaps.py` — Audits residual stop-fill gaps in ledger data; tests whether bars opened THROUGH stop levels (engine defect) vs. data defects; writes/verifies `docs/stop_fill_gap_audit.json`
- `docs/gate_thresholds.json` — Frozen threshold record (2026-12-07): DSR threshold = 0.95. Trial counts: [110, 790, 48577]. Note: "Survivor count is a RANGE test: 1 at N≤100, 0 from N=296 through 48,577"
- `docs/audit_hardening_survivor_counts.json` — Authoritative survivor-count table, copied verbatim from frozen artifacts
- `docs/audit_hardening_verification.json` — Records two confirmed contradictions (AH-1, AH-2) and their remediation status
- `tests/test_class_benchmark_regeneration.py` — Pytest-native test file in the workflow; currently fails due to missing pytest
- `tests/test_gates_no_starvation.py` — Enforces `if: always()` on all named steps; fails if a step loses this directive

## Next steps

1. **Fix pytest dependency**: Add `pip install --quiet pytest` to the `Install test dependencies` step in `.github/workflows/gates.yml`, before the class-benchmark step runs. Verify this resolves the 2026-12-08 starvation pattern.

2. **Audit `if: always()` coverage**: Run `python -c "import yaml; yaml.safe_load(open('.github/workflows/gates.yml'))"` and verify every named step has `if: always()`. Add missing directives and consider adding `continue-on-error: true` where a step's failure should not block successors.

3. **Resolve DSR denominator discrepancy**: Investigate the KYT-04 / HEN-TAC-CRY-VOLBRK rows where headline DSR (0.9519 at N=110) differs from the gate denominator DSR (0.9422 at N=296). Either update the published DSR to reflect N=296 or adjust the gate threshold methodology.

4. **Audit cost basis restatement**: Review the 27 rows flagged on 2026-12-07 to determine if the cost declarations need updating or if the recomputation logic has a bug. Update `cost_basis_restatement.py` if the discrepancy is due to a code defect.

5. **Run full gate pipeline locally**: Execute `python3 tools/serve_local.py` and `npx playwright test tests/gates.yml` to confirm all gates pass with the pytest fix in place.

6. **Monitor ratchet baseline**: The `check_dsr_disclosure.py --strict` gate has a ratchet baseline that tracks burn-down debt. Watch for `docs/stop_fill_gap_audit.json` to grow, indicating new bare counts without disclosure basis.
