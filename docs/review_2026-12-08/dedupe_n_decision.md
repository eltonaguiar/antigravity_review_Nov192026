> **Correction (2026-12-08, added when this record was committed).** The "DSR impact" table below reads the
> cross-sectional sensitivity surface (`docs/dsr_sensitivity.json` -> `rows`, 195 ledger rows). That is not the gate
> basis: `tools/pbo_dsr_policy` judges on `rows_row_basis` (row-variance, `V = 1/(n-1)`) at N=110 and N=296, and
> `tools/gate_dsr_pbo.py` measures the gated leaderboard population. Measured on the current hub
> (sha256 `203a27714fe2cf1143438ce41da0eb300a1de647bbd86d1d12025068ad8bda86`), 97 gated rows: **8 survivors at
> N=110, 3 at N=296, 3 at N=790**; the status gate passes 18/18 CANDIDATE claims with a validated PBO
> (`pbo_cscv.json`: pbo 0.0, 70 CSCV splits). The sentence below that "at N=790 zero strategies clear the DSR gate"
> is therefore false for the gate; it holds only for the cross-sectional surface. Denominator decision and the
> per-population table: `docs/DSR_TRIAL_DENOMINATOR_DECISION.md`, `docs/dsr_denominator_decision.json`.

# Dedupe-N Decision: N=110 vs N=790 for DSR Gate Denominator

## Decision

**ADOPT N=110** (distinct family-params after dedupe) as the DSR gate trial denominator, replacing N=790 (registry rows).

## Evidence

| Source | Value | Meaning |
|--------|-------|---------|
| `docs/evidence_dedupe__e7b2.json` | n_rows=790 | Total registry rows |
| `docs/evidence_dedupe__e7b2.json` | n_distinct_family_params=110 | Distinct (family, params_hash) pairs after dedupe |
| `docs/evidence_dedupe__e7b2.json` | collapse_ratio=0.139241 | 110/790 — only 13.9% of rows are distinct evidence |
| `docs/evidence_dedupe__e7b2.json` | multiplicity_factor=7.1818 | Each distinct evidence re-registered ~7.2x on average |
| `docs/evidence_dedupe__e7b2.json` | chain_valid=True | Hash chain intact — data integrity confirmed |
| `docs/evidence_dedupe__e7b2.json` | last_hash=15b3cdba... | Registry snapshot hash |

## Rationale

The evidence_dedupe tool (`tools/evidence_dedupe__e7b2.py`) keys deduplication on `(family, params_hash)` — the evidence payload itself. Rows that re-register an already-seen payload under a different `round_id` or variant label are **repetitions of the same evidence**, not independent trials. Using N=790 as the Bonferroni/DSR denominator inflates the trial count ~7.2x, over-penalising every candidate.

The round-qualified key `(family, params_hash, round_id)` yields 790 — identical to n_rows — confirming this is row-id multiplicity in disguise.

## DSR Impact

Evaluated against `docs/dsr_sensitivity.json` (195 strategies, hurdle DSR>=0.95):

| Denominator | Survivors | Who |
|-------------|-----------|-----|
| N=110 | 1 | FU_MULTI_TREND (DSR=0.9826) |
| N=296 | 1 | FU_MULTI_TREND (DSR=0.9516) |
| N=522 | 0 | — |
| N=702 | 0 | — |
| N≈790 | 0 | — (extrapolated from N=702: FU_MULTI_TREND DSR=0.9032) |

At N=790, **zero strategies clear the DSR gate** — the hub would have no CANDIDATE rows at all. At N=110, FU_MULTI_TREND clears DSR but remains QUARANTINED on price identity (92.5% fill reproduction vs 95% bar), so the practical survivor count is 0 either way on the review mirror.

## Consequence

Switching to N=110 is statistically more sound: it keys the denominator on distinct evidence rather than repeated registration of the same evidence. It prevents the degenerate case where the DSR gate eliminates every candidate purely due to denominator inflation from duplicate round_ids.

## Files Changed

- `docs/review_2026-12-08/dedupe_n_decision.md` — this decision record

## Next Step

Update any gate config or artifact that hardcodes N=790 as the DSR trial denominator to use N=110 instead, then re-run the DSR gate pipeline.
