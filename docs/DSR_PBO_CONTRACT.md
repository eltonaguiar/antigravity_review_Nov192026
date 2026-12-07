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

**Disclosure of that table (binding).** V = 0.0274; SD = 0.1654; N = 46/100/110/296/522/702/1009/48577; construction = cross-sectional (SR0(N) = SD_cs x [(1-g)PhiInv(1-1/N) + gPhiInv(1-1/(N*e))], DSR = Phi((sr - SR0) x sqrt(n-1) / denom), denom = sqrt(1 - skew*sr + (kurt-1)/4 x sr^2)). V and SD are the cross-sectional dispersion of per-trade Sharpe over the 195 strategy rows with >= 30 dated trades in `docs/all_trades_canonical.json`, measured by `tools/measure_dsr_dispersion.py` into `docs/dsr_dispersion_measurement.json`.

**At the evidence-based count (N=110, distinct `family+params_hash` payloads, E7) exactly one strategy clears DSR: FU_MULTI_TREND, n=40 trades, per-trade Sharpe 0.678, DSR 0.982.** It is blocked from promotion by the sample floor (40 non-overlapping trades against a 200 minimum), not by the deflation. Zero survivors is therefore a statement at N>=296, not a universal claim — and the earlier headline that said "zero" at every N was too broad.

The conclusion of zero survivors is stable from N=296 upward, which spans both the enumerated (522)
and the reported (48,577) counts. It is **not** stable below 296, so a claim of "zero survivors" must
state the N it was computed at. `docs/dsr_sensitivity.json` carries the whole grid.

Why the row set belongs in the disclosure: the same hub measured on the flat export (`docs/all_trades.json`, 201 eligible rows) gives SD 0.1737 and V 0.0302. Moving six rows and ~1,750 trades moves V by 10%. For scale, 33 passers at N=296 implies V around 0.0030 (ten times smaller than either measurement) and 23 passers implies V around 0.0018; neither is reproducible from either ledger, so neither number is a measurement of this hub.

**A count with no recorded dispersion is not a survivor count (binding).** The class-N figures that circulate ("8 of 164 rows at class N", later corrected to 3) were produced by a computation that never recorded its V, SD or N, so no reader can tell which null they were deflated with. They are published as an *unverified claim, not a survivor count*, beside the reproducible `docs/dsr_sensitivity.json` record, or they are deleted. Do not invent a dispersion to rescue them.

**Both halves of a comparison must print their construction, because the same N gives different counts.** At N=110, construction = cross-sectional over the 195 canonical rows (V = 0.0274, SD = 0.1654) leaves **1** survivor, while at the same N=110 construction = row-variance over the promotion gate's 97 evaluated leaderboard rows (V = 0.0047170, SD = 0.0686803, `docs/dsr_pbo_gate_report.json`) leaves **8** survivors. Neither number is wrong; they answer different questions, which is exactly why a bare number is unusable.

Detection is wider than "N rows pass DSR". `tools/check_dsr_disclosure.py` also matches "N of D rows reach DSR", "N/D rows pass DSR", "pass count is N/D", "N rows clear .95 at their class count", and the fraction form in a KPI cell; each phrasing has a seeded-fail case in `tests/test_dsr_disclosure.py`. `docs/dsr_dispersion_measurement.json` additionally publishes `published_sr0_backsolved` (the V recovered from each row's published hurdle, N=237, V = 0.00429182 / SD = 0.065512) and `pooled_cluster_hurdle` (V = 0.022102 / SD = 0.148667) so no page has to cite an SD that no measurement carries.

## Implementation: the gate is now code, not prose

Written 2026-12-07. Until this section existed, every statement above was a
policy with no enforcement: `tools/derive_status.py` still promoted a row at
`DSR >= 0.75`, and the hub advertised 74 CANDIDATE rows against 0 derived
survivors. The rule is now a single module with one definition of "pass".

    tools/pbo_dsr_policy.py    the policy of record (thresholds, artifact validation, row verdict)
    tools/gate_pbo_dsr.py      CLI gate: exit 1 while any row claims a gated status without both gates
    tools/gate_render.py       render-time gate; blocks a page advertising an ungated claim
    tools/render_status_gate.py keeps the static HTML in step with the data of record
    docs/status_gate_report.json  machine-readable verdict: inputs, hashes, per-row reasons

What "both gates" means, exactly:

| gate | requirement | source |
|---|---|---|
| DSR | >= 0.95 at N=110 **and** N=296 | `docs/dsr_sensitivity.json` |
| PBO | <= 0.05 board-wide **and** for the row | `docs/pbo_cscv.json`, validated |

N is reported as a range, so the gate binds both denominators: 110 is the
evidence-based count of distinct `family+params_hash` payloads and 296 is the
published row count. A row must clear the smaller denominator and the published
one, which removes the "pick the friendlier N" degree of freedom.

The PBO artifact is validated, not trusted. It must declare
`schema: pbo-cscv/v1`, name CSCV, carry `n_splits >= 8`, a `ranks_oos` map per
split, `selected_by_split`, and the sha256 of the retained matrix it was computed
from. The gate recomputes the reported PBO from the splits and rejects a
disagreement, a hash mismatch, or a degenerate rank output. Absent artifact =
unanswered question = failed gate. This is the mechanism that makes the
"PBO unavailable" standing above binding instead of advisory.

Consequence, measured: the 27 rows the hub still carried as CANDIDATE on
2026-12-07 were demoted to OBSERVE by `gate_pbo_dsr.py --repair`; 26 failed DSR
(and none had a PBO). FU_MULTI_TREND is the single row that clears DSR at both
N=110 (0.9826) and N=296 (0.9516) and it is still not promotable: its PBO is
unavailable, so the gate answers one of two questions. That is the honest state,
and it is now the only state CI will deploy.

`docs/status_gate_report.json` is the artifact to quote for this count. It is
regenerated on every gate run and carries the sha256 of the exact hub and
strategy files it judged, so a reader can tell whether the verdict applies to
the page in front of them.

### Why the gate uses 0.05 when the CSCV module's canonical decision point is 0.50

`tools/pbo_cscv.py` in the hub repo sets `PBO_CANONICAL_THRESHOLD = 0.50` and is
explicit that 0.50, not a smaller number, is the point at which a selection
procedure becomes indistinguishable from chance. That is the *interpretation*
threshold and it is not being redefined here.

The *release* criterion for calling a row a candidate is a policy choice, and
this programme sets it at 0.05 -- ten times stricter than the coin-flip
baseline. The two numbers answer different questions ("is this selection
informative?" vs "is this good enough to publish as a candidate?"), and the gate
is always the stricter of the pair. It is declared prospectively in
`docs/gate_thresholds.json` (`promotion_gate.pbo.threshold = 0.05`) with the
rationale recorded, and it is not moved after a result is seen. If 0.05 proves
unreachable in practice, the documented fix is to run fewer pre-registered
trials so the hurdle is achievable (see the power design in the same file), not
to relax the criterion once the answer is known.

## Disclosure of a survivor count (binding, enforced in CI)

A survivor count is a number of strategies clearing a deflated-Sharpe hurdle. It is not comparable
across seats unless the page that prints it also prints the four things that produced it:

| field | what it must name |
|---|---|
| **V** | the dispersion of trial Sharpes that sets the hurdle (the variance, not a proxy) |
| **SD** | the same dispersion as a standard deviation, so V = SD^2 |
| **N** | the trial count the hurdle was evaluated at |
| **construction** | how the hurdle was derived: which variance (`row-variance`, `cross-sectional`, `cross-sectional-denom1`, `bracket-over-sqrt-n`), which bracket, which denominator |

Why this is a gate and not a style note: the same hub produced published counts of 1, 23 and 33 passers
at the same N=296. The only thing that differs is the dispersion term. A count without it cannot be
reproduced, compared, or refuted, and a reader cannot tell whether two seats disagree about the data or
about the definition.

Enforcement, in one place:

    tools/dsr_disclosure.py           the rule: vocabulary, V = SD^2 check, require_basis() (SystemExit 2)
    tools/check_dsr_disclosure.py     CI gate over docs/**/*.html; --strict fails every bare count,
                                      --baseline ratchets the remaining debt page by page
    tools/measure_dsr_dispersion.py   measures V and SD from the ledgers, with input sha256, into
                                      docs/dsr_dispersion_measurement.json
    tools/build_dsr_sensitivity.py    refuses to emit a survivor table without a validated basis
    tools/gate_dsr_pbo.py             prints its survivor count with V, SD, N and construction, or not at all
    docs/dsr_disclosure_baseline.json the burn-down ledger; emptied 2026-12-07, CI now runs --strict

Two honest notes about scope. The 2026-12-07 burn-down emptied the baseline: every published survivor count
in `docs/**/*.html` now carries V, SD, N and its construction, and CI runs `--strict`, so any new bare count
fails immediately. `--baseline` remains available as a ratchet if a future migration needs one. And a disclosed SD that matches neither published measurement is reported as a warning rather than a
failure, because a legitimate row set can differ -- but then the row set belongs in the disclosure.
