# DSR and PBO contract (what each number is, and what it is not)

Written after an external review pointed out that the site was using one number for two questions.
This page is the definition of record: if an artifact or a page disagrees with it, the page is wrong.

## The two questions are different

| quantity | question it answers | what it needs | what it cannot tell you |
|---|---|---|---|
| **Deflated Sharpe Ratio (DSR)** | "Given that I searched N configurations, is this Sharpe distinguishable from the best one chance would produce?" | per-trial Sharpe, n, skew, kurtosis, the trial count N | nothing about out-of-sample rank; it is not an overfitting probability |
| **Probability of Backtest Overfitting (PBO)** | "If I split the return matrix into in-sample and out-of-sample halves, how often does the winner rank below the median out of sample?" | the COMPLETE trial-return matrix across CSCV splits | nothing about the trial count; it is not a selection-bias correction |

**1 − DSR is not PBO.** DSR corrects for selection bias under a null; PBO estimates the probability
that the selected configuration ranks badly out of sample. They use different inputs and can disagree
in both directions. Any artifact that prints `1 − DSR` under a PBO heading is mislabelled — including
anything produced before this page existed.

## Status of PBO on this site: **UNAVAILABLE**

- No complete trial-return matrix is retained. The ledger stores executed trades, not the return series
  of every configuration that was evaluated, so CSCV splits cannot be formed from what exists.
- `tools/gate_dsr_pbo.py` (another seat's artifact) emits a 0/1 verdict. A degenerate binary output is
  **failed validation**, not a passing score: a gate that can only return 0 or 1 cannot express a
  probability, and its 0 must not be read as "no overfitting".
- Consequence, and it is binding: **no strategy may be labelled PROVEN or CANDIDATE on the strength of a
  DSR-derived number alone.** Until a real PBO runs on a retained matrix with a threshold declared in
  advance, every row is capped at **research-only**.

## PBO has no universal cutoff

The chance-like value of PBO is about **0.5** — a coin flip on whether the in-sample winner beats the
out-of-sample median. That is a baseline, not a release criterion. A cutoff must be declared from a
documented risk policy before the test is run, and then tested in validation. A number picked after
seeing the result is not a gate.

## Trial count: report a range, never a single number

`296` is a **label count** (rows in the hub), not the number of independent hypotheses examined.
`702` is a candidate universe of database names — aliases need deduplication before it means anything.
`522` is the enumerated count in `docs/trial_registry.jsonl`. `48,577` is the sum of `trials_total`
reported by `results.jsonl`. None of these is definitive.

Measured sensitivity of the survivor count (DSR ≥ 0.95, full skew/kurt denominator):

| N | 46 | 100 | **110** | 296 | 522 | 702 | 1009 | 48,577 |
|---|---|---|---|---|---|---|---|---|
| survivors | 1 | 1 | **1** | 0 | 0 | 0 | 0 | 0 |
| SR0 (per-trade) | 0.374 | 0.422 | 0.482 | 0.511 | 0.525 | 0.543 | 0.705 |

**At the evidence-based count (N=110, distinct `family+params_hash` payloads, E7) exactly one strategy clears DSR: FU_MULTI_TREND, n=40 trades, per-trade Sharpe 0.678, DSR 0.982.** It is blocked from promotion by the sample floor (40 non-overlapping trades against a 200 minimum), not by the deflation. Zero survivors is therefore a statement at N>=296, not a universal claim — and the earlier headline that said "zero" at every N was too broad.

The conclusion of zero survivors is stable from N=296 upward, which spans both the enumerated (522)
and the reported (48,577) counts. It is **not** stable below 296, so a claim of "zero survivors" must
state the N it was computed at. `docs/dsr_sensitivity.json` carries the whole grid.
