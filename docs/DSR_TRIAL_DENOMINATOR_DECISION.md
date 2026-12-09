# Trial denominator for the DSR gate: decision of record (N=110)

**Decided:** 2026-12-08 (kanban `t_164b6195`). **Machine-readable twin:** `docs/dsr_denominator_decision.json`.
**Scope:** the DSR denominator only. The DSR hurdle (0.95), the PBO hurdle (0.05) and the frozen
`docs/gate_thresholds.json` `dsr` block are untouched.

## Decision

1. **Adopt N = 110** (`n_distinct_family_params`, distinct `(family, params_hash)` payloads) as the
   evidence-based trial denominator. Do **not** use N = 790 (registry rows).
2. **Keep the dual requirement**: a promotable row must clear DSR >= 0.95 at **both** N=110 and N=296
   (`docs/gate_thresholds.json:promotion_gate.dsr.trial_counts`, `tools/pbo_dsr_policy.DSR_TRIAL_COUNTS`).
   The smaller denominator is never used alone.
3. **The gate basis of record is row-variance, `V_row = 1/(n-1)` per row**, declared in
   `docs/dsr_sensitivity.json:gate_basis.field = rows_row_basis` and read by `tools/pbo_dsr_policy.dsr_for_row`.
   The cross-sectional table (`docs/dsr_sensitivity.json:rows`, SD = 0.1651) is a **sensitivity surface**;
   it is never a gate verdict and never a survivor count.

## Why N=110 and not N=790

The registry enumerates the same evidence payload once per round under a new `round_id`:

| quantity | value |
|---|---|
| registry rows | 790 |
| distinct `(family, params_hash)` payloads | **110** |
| distinct `(family, params_hash, round_id)` | 790 (= row count by construction) |
| collapse ratio / multiplicity | 0.139241 / 7.18 rows per payload |
| chain | valid, `last_hash = 15b3cdba...530615` |

Families name the instrument (`EQ-DONCH-QQQ`, `FX-MA-EURUSD`, `CM-TSMOM-CL`, ...) and the variant string is
the parameter grid, so `(family, params_hash)` is a hypothesis identity. The verdict is deliberately not in
the key, so KILL/withdrawn rows still count once as tested hypotheses, as the frozen
`dsr.disqualified_trials_count_toward_N` rule requires. Counting 790 therefore counts re-registrations, not
trials — 7.18x inflation of the multiple-testing denominator, which over-penalises every candidate.

Two older numbers are retired as denominators: **536** (a stale dedupe snapshot from when the registry had 536
rows — it is what kept `gate_dsr_pbo.resolve_trials` in its "snapshot is stale, fall back to registry rows"
branch) and **522** (frozen prose that neither current registry snapshot reproduces).

## What the denominator choice actually changes (measured)

Same construction, three populations. A survivor is DSR >= 0.95.

| population | N=110 | N=296 | N=790 |
|---|---|---|---|
| 97 gated leaderboard rows, per-row `V=1/(n-1)` (`tools/gate_dsr_pbo.py`) | **8** | **3** | **3** |
| 224 hub rows with published `evidence.dsr`, `rows_row_basis` | 35 | 31 | — |
| 195 canonical-ledger rows, cross-sectional surface (SD 0.1651) | 1 | 1 (frozen record: 0) | — |

The 110 -> 790 swing is **8 -> 3** (5 rows); the binding promotion count is N=296 (**3**). The "1 survivor"
figure is the cross-sectional sensitivity surface at N=110, a different population and a different null, not
the gate's count. That is the whole reason both numbers must be quoted with their construction.

### Correction to this card's premise

- "N=110 gives 1 survivor" — that 1 is the cross-sectional sensitivity surface over 195 ledger rows.
- "N=790 gives 8" — measured, N=790 gives **3**; the 8 is N=110 on the 97 gated leaderboard rows.
- The 1 / 8 / 35 spread is the **V convention and the row set**, not the denominator. The independent
  reconciliation (`docs/review_2026-12-07/DSR_BASIS_RECONCILIATION.md`) measured a 10-68x DSR move from
  switching V against a 0.7% move from N=233 to N=296.

## What was done

- **`docs/evidence_dedupe__e7b2.json` regenerated at the current 790-row registry** (was stale at 536 rows).
  It now records 790 rows / 110 payloads, chain valid, same `last_hash` as `docs/trial_registry_summary.json`.
  `tools/gate_dsr_pbo.py` run with **no `--trials` override** resolves
  `n_source = "docs/evidence_dedupe__e7b2.json:n_distinct_family_params (evidence-based, rows match registry)"`
  and writes `n_trials = 110`; the denominator is no longer supplied by hand.
- **`docs/dsr_pbo_gate_report.json`** re-run at N=110 (97 evaluated, 8 survivors) and at N=296 / N=790 for the
  comparison above. The committed artifact is the N=110, no-override run.
- **`docs/status_gate_report.json`** re-run: 18 claims checked, 18 pass, 0 violations, PBO valid
  (`docs/pbo_cscv.json`: pbo 0.0, 70 CSCV splits, 219 configs).
- **`docs/audit_hardening_survivor_counts.json`** regenerated (`tools/derive_survivor_counts.py`), which removes
  pre-existing drift against the newer `docs/dsr_sensitivity.json`; the survivor map is unchanged, only the
  `generated_at` stamp and 6th-decimal DSR values moved.
- **`tools/evidence_dedupe__e7b2.py`** no longer hardcodes "536, identical to n_rows": the decision text is
  templated from the counts it just measured, so the artifact cannot contradict itself after an append.
- **`tests/test_dsr_trial_denominator.py`** guards the decision: snapshot matches the registry, the gate resolves
  110 from the artifact (not 790) without a CLI override, the decision text carries the measured counts, and a
  stale snapshot falls back with a warning.

## Reproduce

```bash
python tools/evidence_dedupe__e7b2.py
python tools/gate_dsr_pbo.py                 # N must resolve from the evidence artifact, not a flag
python tools/gate_dsr_pbo.py --trials 296
python tools/gate_dsr_pbo.py --trials 790
python tools/gate_pbo_dsr.py --allow-fail
python tools/derive_survivor_counts.py --check
python tools/check_dsr_disclosure.py --strict
```

## Not changed

- `docs/gate_thresholds.json` `dsr` block: frozen 2026-12-07T04:58:48Z, verified byte-identical.
- No row status changes: CANDIDATE still requires PBO <= 0.05 **and** DSR >= 0.95 at N=110 and N=296.
- No page was re-rendered by this decision; pages citing the cross-sectional sensitivity table stay correct as
  sensitivity, provided they say so.

## Addendum 2026-12-08 - the published headline denominator (237) had no contract

The decision above fixes the **gate** denominators (N=110 and N=296). The hub's per-row
`evidence.dsr` is minted at a third number, `evidence.dsr_trials` = the board's own variant
count at regen time (**237** on the 2026-12-08 13:21Z hub), and nothing compared the two.
Measured on that hub (`tools/dsr_denominator_contract.py`, 224 rows carrying a DSR, all
reproducing from their own ledgers):

| denominator | basis | rows at DSR >= 0.95 |
|---|---|---|
| N=110 | evidence payloads (gate, permitting leg) | 35 |
| N=237 | the published headline (`evidence.dsr_trials`) | 33 |
| N=296 | published hub rows (gate, **binding** leg) | 31 |

Two rows fell in the gap: **KYT-04** and **HEN-TAC-CRY-VOLBRK** (one strategy filed twice -
157 shared fills) published `evidence.dsr = 0.9519` ("pass") beside status **OBSERVE**,
because the gate read 0.9422 at N=296. Every row already carried `evidence.dsr_at_n[110/296]`,
so the gate value was present but undisclosed as a contradiction, and no gate noticed.

Contract now enforced (`tools/dsr_denominator_contract.py`, wired into `gates.yml`):

1. every published `evidence.dsr` reproduces from the row's own ledger at its published
   `dsr_trials` (the mint's own reproduction test);
2. DSR is monotone non-increasing in the denominator: `dsr@110 >= dsr@237 >= dsr@296`;
3. a CANDIDATE / FORWARD / PROVEN row must clear 0.95 at the **binding** N=296;
4. a row whose headline DSR clears 0.95 while its N=296 gate value does not MUST carry
   `evidence.dsr_gate` naming the gate value and the verdict.

Applied: `evidence.dsr_gate` stamped on KYT-04 and HEN-TAC-CRY-VOLBRK (headline 0.9519,
gate 0.942198 at N=296, `passes: false`). No published DSR, status, ledger or other field was
changed - the hub diff is 16 insertions / 2 deletions on those two rows only.

Not changed: the headline stays at 237 (re-minting all 224 rows at 296 would move 191
published numbers and invalidate page claims that name the 237 basis). The gate's job is to
make the difference visible and to stop a passing headline being published alone.

Follow-up: upstream's row-detail whitelist in `tools/strategy_hub.py` does not carry
`dsr_gate`, so `docs/strategies.html` will print the disclosure only after that key is added
and the next hourly regen runs. Until then the disclosure is machine-readable in the hub and
in `docs/dsr_denominator_contract.json`.
