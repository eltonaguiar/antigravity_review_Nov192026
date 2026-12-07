# Re-stamp verification - PR-2026-12-07-MOM121

**Verdict: PASS.** The amended spec is score-ready after two residual ambiguities were closed in v4.
`registered_at` was re-stamped to **2026-12-07T19:56:16Z**, which is later than every amendment and
23 days before the 2026-12-31 deadline.

- Final spec: `docs/strategy_hub/prereg_momentum_12_1.json`, stamp commit `3b2c3e7`, version 4,
  revision 4, 29,260 bytes, blob sha256 `3812f489d50924e4b70fb63fdf2f467a705412ad12b8a19aa29c75f02ed96d03`
  (unchanged on `origin/main` after this report was pushed).
- v3 amendment (the 18 adjudicated findings): commit `1032179`, feature commit `ab43bf3`, blob sha256
  `85fb3007fa73d1f54fcfa4daa4e58948fe4851b9d37c4730614fa51f5e2e4ae5`, 26,672 bytes.
- v4 ambiguity fixes (this verification): commit `d7382dc`, pre-stamp blob sha256
  `85a9fba11addb0056a1a264169a62526ef4c57f4881241395cf4bfb8fc039c58`, 29,260 bytes.
- Re-stamp commit: `3b2c3e7`. Structural diff `d7382dc..3b2c3e7` = exactly one changed field,
  `registered_at`.

Order of record: amended spec `1032179` -> v4 `d7382dc` -> stamp `3b2c3e7` -> this report. The amended
spec was committed before the stamp was recorded.

## 1. Inputs and the commit chain

| Item | Value |
|---|---|
| Spec under test | `docs/strategy_hub/prereg_momentum_12_1.json` at `origin/main` |
| Pre-amendment (v2) | commit `2612371` (same blob as `f1304cd`), 7,809 bytes, version 2 |
| Amended (v3) | commit `1032179` (feature `ab43bf3`), version 3, revision 3 |
| Ambiguity fixes (v4) | commit `d7382dc`, version 4, revision 4 |
| Re-stamp | commit `3b2c3e7`, version 4, revision 4 |
| Adjudication | `docs/strategy_hub/reports/prereg_momentum_review_adjudication.md` (552 lines) |
| Power analysis | `docs/strategy_hub/reports/prereg_momentum_power_analysis.md` (518 lines) |

The earlier note that v2 at `f1304cd` was "already done" predates the adjudication and the power report.
It is superseded by `1032179`. The v2 blob at `2612371` and `f1304cd` is identical (7,809 bytes, version 2),
so the pre-amendment baseline is unambiguous.

## 2. Step 1 - diff against the pre-amendment version

### 2.1 v2 -> v3: every change traces to a finding

`git diff 2612371 1032179 -- docs/strategy_hub/prereg_momentum_12_1.json` = **459 insertions,
55 deletions, one file**. A structural JSON comparison finds no unlisted content area. Mapping:

| Changed fields / area | Finding | Adjudication section |
|---|---|---|
| `rationale`, `data.series`, `data.vendor_note`, `data.snapshot_vendor`, `snapshot_superseded`, `current_ranking_at_registration`, `note_on_ranking`, `expected_fail_note`, disqualifiers 4 and 5, `known_limitations[5]` | AD-1 (price-return vs total-return) | section 3, AD-1 (line 220) |
| `rule.signal`, `signal_formula`, `signal_example`, `signal_variant_rejected` | RV-1 (window endpoint) | section 3, RV-1 (line 62) |
| `rule.decision_clock`, `rule.last_complete_month_end`, `snapshot_as_of`, `snapshot_basis` | RV-2a (reference date) | section 3, RV-2a (line 79) |
| `rule.validation_window` (replaces `rule.gap_handling`) | RV-2b (window gaps) | section 3, RV-2b (line 98) |
| `rule.tie_break` | RV-2c (top-3 tie-break) | section 3, RV-2c (line 110) |
| `rule.selection`, `rule.rebalance`, `rule.hold`, `rule.equal_weight` | RV-2d (drift vs rebalance) | section 3, RV-2d (line 122) |
| `rule.universe_as_of`, `rule.universe_construction`, `known_limitations[0]`, disqualifier 4 | RV-3 (survivorship) | section 3, RV-3 (line 136) |
| `rule.rebalance`, `rule.entry`, `rule.exit`, `rule.execution_note` | AD-2 (single execution clock) | section 3, AD-2 (line 253) |
| `falsifiers[2]` (F3 test and `fails_if`) | AD-3 (F3 units) | section 3, AD-3 (line 268) |
| `costs.applied_to`, `costs.per_side_bps`, `costs.turnover_definition`, `costs.stress` | AD-4 (cost application) | section 3, AD-4 (line 285) |
| `hurdle.used_in_F3`, `hurdle.sensitivity` | AD-5 (dated vs fixed hurdle) | section 3, AD-5 (line 301) |
| `costs.cash_return`, `rule.cash_when_empty` | AD-6 (cash return) | section 3, AD-6 (line 313) |
| `benchmark.primary`, `benchmark.start`, `benchmark.sensitivity`, `benchmark.why` | AD-7 (benchmark construction) | section 3, AD-7 (line 323) |
| `scoring.annualisation`, `scoring.primary_statistic` | AD-8 (annualisation) | section 3, AD-8 (line 336) |
| `scoring.first_scored_month`, `scoring.first_verdict_eligible`, `first_eligible_decision` | AD-9 (December 2026 boundary) | section 3, AD-9 (line 346) |
| `scoring.power_at_minimum_months`, `minimum_months_for_80pct_power`, `minimum_detectable_effect_at_minimum`, `underpowered_rule`, `power_disclosure`, `power_analysis`, `scoring.informational_statistics[0]`, `falsifiers[0].note` | RV-5 (power) | section 3, RV-5 (line 169) |
| `scoring.verdict` | RV-6 (failed-result interpretability) | section 3, RV-6 (line 208) |
| `version`, `revision`, `amended_at`, `amendment_log[2]` | bookkeeping required by section 7 | section 7 (line 529) |

RV-4 is rejected and explicitly logged as "no spec change"; no field was invented for it. The two
top-level fields `expected_fail_note` and `first_eligible_decision` are supporting edits of AD-1 and
AD-9 respectively, not independent changes.

### 2.2 Frozen values did not move

| Invariant | Required | Observed in v3 and v4 | Evidence |
|---|---|---|---|
| Universe | same 30 symbols, no adds/removes | identical list, 30 unique strings | `v2.rule.universe == v3.rule.universe` is `True`; no duplicates |
| Signal | 12-1 total return, entry month skipped | 12 monthly total returns through D; entry month never in the window | `rule.signal`, `rule.signal_formula`; the one-month-gap variant is explicitly rejected with its measured cost |
| Hurdle | `^IRX`, 4.235% at registration | 4.235 | `hurdle.value_at_registration_pct` unchanged v2 -> v3 -> v4 |
| Costs | 10 bps round trip, 5 bps per side, 2x stress in F4 | 10, 5, F4 uses 10 per side | `costs.round_trip_bps`, `costs.per_side_bps`, `costs.stress` |
| F1 / F2 / F4 meaning | unchanged | F2 and F4 byte-identical v2 = v3; F1 `test` and `fails_if` identical, only its `note` gained the power numbers | structural diff of `falsifiers` |
| F3 meaning | still "beats cash"; units corrected | "annualised net total return ... exceeds time-weighted ^IRX"; `fails_if` compares net return to hurdle | AD-3 replacement, `falsifiers[2]` |
| Selection | top 3, equal weight 1/3 | `1/3` at entry, drift intra-month, reset at next entry | `rule.selection`, `rule.equal_weight` |
| Minimum run | 24 months | 24 | `scoring.minimum_run_months` |
| `registered_at` | untouched by the amendment | stayed `2026-12-07T19:20:00Z` through v3 and v4 | `registered_at` diff between v2 and v3 is empty; v4 also leaves it unchanged |

### 2.3 The two logged deviations, checked independently

**Deviation 1 - 628 vs 527 months.** The adjudication's section 6.5 uses 527 months for `d = 0.122`
under a literal `|t| > 2`. The power report (section 11, lines 239-254; table at line 115) supersedes
that with **787 months under `|t| > 2`** and **628 months under the v2 CI-replication rule**, and its
single recommendation is **`minimum_run_months = 24` (keep, unchanged)**. The spec matches the power
report exactly:

- `scoring.minimum_run_months` = 24
- `scoring.minimum_months_for_80pct_power` = `{"abs_t_gt_2": 787, "ci_replication_rule": 628}`
- `power_analysis.sensitivity_at_measured_mean_0_477_pp_per_month.months_for_80pct_power` keeps 527
  as the adjudication sensitivity, so the older figure is preserved rather than erased.

**Deviation 2 - the `signal_example` arithmetic.** The adjudication's replacement sentence says
"Neither December 2026 nor January 2027 is in the window". For `D = 2026-12` that is wrong: the
window endpoints are the 2025-12-31 and 2026-12-31 closes, i.e. the 12 monthly total returns of
January through December 2026. December 2026 is the window endpoint; only the entry month
(January 2027) is outside. v3 states the corrected arithmetic. This is a correction to the
adjudication's example, not a change to the signal.

### 2.4 v3 -> v4: only the two ambiguity fixes

`git diff 1032179 d7382dc -- docs/strategy_hub/prereg_momentum_12_1.json` = **21 insertions,
9 deletions, one file**. A structural diff shows only these content fields changed:
`rule.tie_break`, `rule.exit`, `rule.execution_note`, `rule.hold`, `costs.applied_to`, plus
`version`, `revision`, `amended_at`, `amendment_log[2].status` and the new `amendment_log[3]` entry.
Universe, signal, selection, hurdle, cost *values*, falsifiers and scoring fields are untouched.
Both fixes trace to findings already in the adjudication: AD-4 (line 285) and RV-2c (line 110).
They are clarifications of scoring mechanics, not parameter changes, and no value protected by
section 7 of the adjudication moved.

## 3. Step 2 - ambiguity checklist, read as a stranger

The test for every row: **could two honest scorers implement this differently and get different
results?** A "yes" is a blocker and had to be fixed before stamping.

| Checklist item | Before v4 | After v4 | Where it is settled |
|---|---|---|---|
| Top-3 tie-break | **FAIL** - precision and ADV basis undefined | PASS | `rule.tie_break` |
| Weight drift vs rebalance | PASS | PASS | `rule.equal_weight`, `rule.hold` |
| Formation-window gaps | PASS | PASS | `rule.validation_window` |
| Entry timing | PASS | PASS | `rule.decision_clock`, `rule.entry`, `rule.exit`, `rule.execution_note` |
| Cost application | **FAIL** - two incompatible cost models | PASS | `costs.applied_to`, `rule.exit`, `rule.hold` |
| Hurdle comparison | PASS | PASS | `hurdle.used_in_F3`, `falsifiers[2]` |

### 3.1 Cost application - the v3 text supported two different drags

v3's `rule.exit` said every position exits at the first close of `E+1`, immediately before that
month's entry. v3's `costs.applied_to` simultaneously said "A retained name pays only on the trade
that restores its weight to 1/3". Those are different strategies:

- **Implementation A (literal exit):** sell all three sleeves and re-buy all three at the same
  close every month. Gross traded notional = 2 x NAV per month, so cost = 5 bps x 2 = **10 bps of
  NAV every month**, even when the selection is unchanged. Over a year that is about **1.2 pp** of
  drag, and F4 doubles it.
- **Implementation B (retained-name delta):** keep a name that is still selected; trade only the
  weight difference back to 1/3. If the selection is unchanged and drift is small, the cost is near
  zero; a rotated sleeve costs only the two legs actually traded.

The gap is up to 10 bps per month, doubled under F4 - enough to decide a falsifier by construction.
The v3 sentence "A full 1/3-sleeve rotation costs 10 bps of NAV" was also arithmetically wrong: one
1/3 sleeve sold and re-bought is 2/3 of NAV of gross notional, i.e. **3.33 bps of NAV** at 5 bps per
side; 10 bps is the cost of rotating **all three** sleeves.

v4 fixes this by choosing B and making every related field say the same thing:

- `costs.applied_to`: 5 bps per buy and per sell on gross traded notional; a retained name trades
  only the weight difference; a single 1/3-sleeve rotation costs **3.33 bps of NAV**; a full
  three-sleeve rotation costs **10 bps of NAV**; `cost in bps of NAV = round_trip_bps x turnover_m`.
- `rule.exit`: dropped names are sold in full; retained names are not sold and re-bought, only the
  delta is traded; under the cash condition every name is sold.
- `rule.execution_note` / `rule.hold`: a retained name stays invested through the month boundary and
  is not re-purchased; a new name is bought at `E`'s first close and forgoes `E`'s day-1 return.
- Frozen values unchanged: 10 bps round trip, 5 bps per side, F4 at 20 bps.

The arithmetic is now reproducible from the spec alone: full rotation has
`turnover_m = 0.5 x (1 + 1) = 1`, so cost = 10 bps x 1 = 10 bps; one sleeve has
`turnover_m = 0.5 x (1/3 + 1/3) = 1/3`, so cost = 10 bps x 1/3 = 3.33 bps.

### 3.2 Top-3 tie-break - precision and ADV basis were undefined

v3 said "ties broken by higher average daily dollar volume (close x volume) over the same formation
window". It did not define (i) whether "close" is the as-traded close or the dividend-adjusted close,
(ii) which trading days are averaged, or (iii) what counts as a tie. The recorded snapshot itself
says XLP and XLB are **tied at 18.07** (two decimals), so the precision question is not hypothetical.
Two honest scorers can differ:

- one uses `adjclose x volume`, another uses `as-traded close x volume`; the adjustment factor can
  reorder two tied names with similar volume;
- one ranks unrounded signals (XLP and XLB are not exactly equal), another ranks the recorded
  two-decimal values (they are equal); the two rules pick a different third holding when the tie is
  at the top-3 boundary.

v4 fixes this with a total, reproducible order: the ranking value is
`signal_pct = 100 x (adj_close(D) / adj_close(D-12) - 1)` rounded **half away from zero to two
decimal places**; equal rounded values are tied; ADV is the arithmetic mean over the trading days
from the `D-12` month-end close through the `D` month-end close inclusive of **as-traded unadjusted
close x reported share volume**; if either ADV is undefined the tie proceeds to the ticker test;
remaining ties go to ticker ascending (ASCII). No discretionary choice remains.

### 3.3 The four items that already passed

- **Weight drift vs rebalance.** `rule.equal_weight` and `rule.hold` say every selected name is
  exactly 1/3 of the book at the entry price of month `E`, weights drift inside the month, and the
  book is re-set to 1/3 at the next entry. There is no residual choice between drift and monthly
  re-set for the strategy. (The benchmark's drift variant is explicitly a reported sensitivity only.)
- **Formation-window gaps.** `rule.validation_window` requires 13 consecutive month-end adjusted
  closes (`D-12` through `D`), with no forward-fill, no interpolation and no partial-window signal;
  a symbol that fails is excluded from that month's ranking, and if fewer than 8 symbols are valid
  the cash condition applies. Three formerly defensible treatments (truncate, fill, drop) are now
  reduced to one.
- **Entry timing.** `rule.decision_clock` dates the decision at the last trading day of month `D`
  and allows no data after that close; `rule.entry` fills at the first close of `E = D+1`, or the
  next trading day if that day is a holiday; `rule.exit` is the first close of `E+1`, immediately
  before the re-set. The month-end-close implementation is no longer available.
- **Hurdle comparison.** `falsifiers[2]` now compares the strategy's **annualised net total return**
  to the **time-weighted average ^IRX over the same scored months**, weighted by days in each month;
  the fixed 4.235% registration value is reported only as a sensitivity. Numerator and hurdle are
  both annualised percentages, so the old benchmark-relative-excess-versus-cash-rate mismatch is
  gone. The discount-basis convention of ^IRX is named in `hurdle.series` and used identically in
  `costs.cash_return`.

## 4. Step 3 - mechanical validation

All checks run against the blob committed at `3b2c3e7` (carried unchanged on `origin/main`), not the shared dirty checkout.

| Check | Requirement | Observed | Evidence |
|---|---|---|---|
| JSON parses | valid JSON object | parses with `json.loads`; one object, 29,260 bytes | no exception; `type == dict` |
| `frozen_params` | `true` | `true` | top-level field |
| Minimum months | matches the power recommendation | **24** | `scoring.minimum_run_months`; power report section 11 line 241: "`scoring.minimum_run_months` = 24 (keep, unchanged)" |
| Universe | exactly 30 symbols | **30**, all unique, identical to v2 | list equality with `2612371`; `len == 30`, `len(set) == 30` |
| Version / revision | coherent post-amendment | 4 / 4 | top-level fields |
| Hurdle | 4.235% | 4.235 | `hurdle.value_at_registration_pct` |
| Round trip / per side | 10 / 5 bps | 10 / 5 | `costs.round_trip_bps`, `costs.per_side_bps` |
| Top-3 weight | 1/3 each | 1/3 | `rule.selection`, `rule.equal_weight` |
| Falsifiers | four, decidable | F1-F4 present | `falsifiers` length 4 |

## 5. Step 4 - the stamp

| Check | Value |
|---|---|
| `registered_at` | **2026-12-07T19:56:16Z** |
| Format | ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`), parses as a valid timestamp |
| Later than every amendment | yes: v2 `19:31:58Z`, v3 `19:50:49Z`, v4 `19:56:02Z` (all 2026-12-07) |
| Strictly before the deadline | yes: `2026-12-07T19:56:16Z` < `2026-12-31T00:00:00Z` |
| Stamp commit | `3b2c3e7` |
| Fields changed by the stamp commit | exactly one: structural diff `d7382dc..3b2c3e7` = `["registered_at"]` |
| Final blob | 29,260 bytes, sha256 `3812f489d50924e4b70fb63fdf2f467a705412ad12b8a19aa29c75f02ed96d03` |
| Remote verification | after the report was pushed, `git show origin/main:docs/strategy_hub/prereg_momentum_12_1.json` reproduces the sha256 above, and `3b2c3e7` is an ancestor of `origin/main` |
| Amendment committed before the stamp | `1032179` and `d7382dc` are ancestors of `3b2c3e7` |

The v4 `amended_at` is `2026-12-07T19:56:02Z`; the stamp is 14 seconds later, so the ordering is
strict and auditable rather than relying on a date-only comparison.

## 6. Declared limitations (not scoring ambiguities)

These are disclosed limits of the test, and each is written into the spec. They do not make two
honest scorers disagree; they bound what a result can mean.

- **Power.** At the trailing effect size, power at 24 months is 7.6% as a true 5% test (8.5% at the
  literal `|t| > 2` cutoff); 80% power needs 787 months under `|t| > 2` or 628 under the CI rule.
  The spec keeps 24 as a reporting floor and declares the conclusion rule in
  `scoring.power_disclosure`, `scoring.underpowered_rule` and `scoring.verdict`.
- **Survivorship.** The 30-name list is survivorship-selected. `known_limitations[0]` states the
  direction of the bias and why the forward paired excess is unaffected; a disqualifier forbids
  citing the 107-month trailing result as evidence.
- **Data basis.** The recorded registration snapshot and the 107-month motivation were price
  return. They are preserved in `snapshot_superseded` and may not be used for any scored quantity;
  `snapshot_basis` and `data.series` now mandate total return.

## 7. Reproduction

From a clean checkout of `origin/main`:

```bash
git fetch origin
git show origin/main:docs/strategy_hub/prereg_momentum_12_1.json | sha256sum
git diff 2612371 1032179 -- docs/strategy_hub/prereg_momentum_12_1.json
git diff 1032179 d7382dc -- docs/strategy_hub/prereg_momentum_12_1.json
git diff d7382dc 3b2c3e7 -- docs/strategy_hub/prereg_momentum_12_1.json
python -c "import json; d=json.load(open('docs/strategy_hub/prereg_momentum_12_1.json')); print(d['registered_at'], d['version'], d['frozen_params'], len(d['rule']['universe']), d['scoring']['minimum_run_months'])"
```

Expected: sha256 `3812f489...`, `2026-12-07T19:56:16Z 4 True 30 24`.

## 8. Bottom line

The amended spec passes the traceability, ambiguity, and mechanical checks. The only two blockers
found were the cost-application contradiction and the tie-break under-specification; both were
explicitly fixed in v4 without moving a frozen parameter, and the re-stamp was performed afterward.
`registered_at` is `2026-12-07T19:56:16Z`, recorded in commit `3b2c3e7`, and the spec is ready for
the 2026-12-31 decision and the 2027-01 first scored month.
