# Adjudication — adversarial review of PR-2026-12-07-MOM121 (12-1 cross-sectional momentum)

**Status:** FINAL, pre-scoring. **Adjudicated:** 2026-12-07. **Task:** kanban `t_d5d40371`.
**Spec under review:** `docs/strategy_hub/prereg_momentum_12_1.json` — `frozen_params=true`, `registered_at=2026-12-07T19:20:00Z`, first eligible decision `2026-12-31`.
**Review input:** `deleg_8b65fc36`, model `nvidia/nemotron-3.5-lightning-30b-a3b`, completed 2026-12-07T19:19Z, 6 findings; artefact `docs/prereg_review_parent.json`.
**Evidence:** §6. All numbers there are reproducible from the code in §6.6 and the inputs named.

---

## 0. Bottom line

- 18 findings adjudicated: **9 accept**, **8 accept-with-modification**, **1 reject**. Nothing is left open.
- **12 are `blocks-scoring`.** The spec is not safe to score until the four buckets in §4 are closed. All four are wording/definition fixes and none touches a frozen numeric parameter (universe, 12-month window, top-3, 10 bps, 4.235%, 24 months, |t|>2), so they are clarifications, not parameter changes, and do **not** trigger the spec's own `OVERFIT_DISQUALIFIED` clause (§7).
- The most consequential finding was **not** in the dispatched review. The registration snapshot does not reproduce under the spec's own "total return" wording. It reproduces **exactly** (8 of 8 symbols, 0.00 pp) using **price** returns, and the 107-month benchmark CAGR reproduces exactly at **7.89%** on price returns vs **9.96%** on total returns. The registered motivation (+4.65 pp/yr, t=1.26) is therefore a price-return, dividend-stripped number, while the spec mandates total return (AD-1).
- The review's clearance of the four falsifiers ("all decidable, no issues") is **rejected**: F3 compares a benchmark-relative excess to a cash rate (units error, AD-3), the cost application is undefined (AD-4), and the cash hurdle is fixed at its registration value while the falsifier says "dated" (AD-5).
- The review's power arithmetic is confirmed (7.6% power at n=24), but its recommendation to raise the minimum to ~787 months is **rejected**: it would make every falsifier undecidable for 65 years and is itself a post-registration parameter change. The defect is interpretive, and is fixed as one (RV-5).

---

## 1. What was reviewed, and how

The dispatched review (`deleg_8b65fc36`) completed in 130 s, 10 API calls, 6 findings, and wrote `docs/prereg_review_parent.json` (`n_findings=6`, one `summary_md` blob). Its findings are prose, not structured records; the verbatim text is quoted in §3. Two process notes from its transcript, both relevant to the adjudication:

1. Its `read_file` on the spec failed twice ("Terminal environment unavailable"); it read the spec only through `execute_code`. It never opened the two artefacts the spec lists as its own motivation — `momentum_test_parent.json` and `momentum_test_10y_parent.json` — which is why it missed the price-return defect in AD-1 and the 0.39 vs 0.477 pp/month discrepancy in RV-5.
2. Its write of the findings JSON failed JSON validation on the first attempt and was rewritten through `execute_code`. The delivered file parses and is quoted here unedited.

The adjudication therefore re-ran the five checks independently against the spec and against the artefacts, rather than treating the review as authoritative. §6 records what could be verified and what could not.

---

## 2. Decision table

Severity: `blocks-scoring` = a scorer could produce a different, defensible result under the current text. `clarifies-scoring` = result unchanged, interpretation or reporting changes. Scope is flagged where a finding blocks a claim but not the forward score.

| ID | Area | Finding (abridged — verbatim in §3) | Severity | Scope | Decision | Spec change (field) |
|---|---|---|---|---|---|---|
| RV-1 | look-ahead / window | "last COMPLETE month end" is not anchored to a reference point; the window endpoint is reinterpretable | blocks-scoring | forward score | accept-with-modification | `rule.signal` replaced by `signal` + `signal_formula` + `signal_example` + `signal_variant_rejected` |
| RV-2a | ambiguity / reference date | endpoint undefined relative to registration date vs signal date | blocks-scoring | forward score | accept-with-modification | `rule.decision_clock` + `snapshot_as_of` / `snapshot_basis` |
| RV-2b | ambiguity / gaps | no treatment of missing bars in the 12-month window | blocks-scoring | forward score | accept | `rule.validation_window` |
| RV-2c | ambiguity / tie-break | no rule when two symbols tie on signal | blocks-scoring | forward score | accept-with-modification | `rule.tie_break` (terminal ticker rule added) |
| RV-2d | ambiguity / weighting | equal weight rebalanced vs left to drift | blocks-scoring | forward score | accept | `rule.selection`, `rule.rebalance`, `rule.hold` |
| RV-3 | survivorship | 30-ETF universe is all survivors of a screen run today | blocks-scoring | claims / promotion only | accept-with-modification | `rule.universe_as_of`, `known_limitations`, new disqualifier |
| RV-4 | falsifier decidability | "all four falsifiers are decidable … No issues here" | n/a (rejected) | — | **reject** | none; replaced by AD-3, AD-4, AD-5 |
| RV-5 | statistical power | 24 months gives ~7% power; ~785 months needed | clarifies-scoring | claims | accept-with-modification | `scoring.power_at_minimum_run`, `scoring.underpowered_rule`; `minimum_run_months` **stays 24** |
| RV-6 | interpretability | failed results are readable; conflicting falsifiers are "nuanced" | clarifies-scoring | claims | accept-with-modification | `scoring.verdict`, `scoring.annualisation` |
| AD-1 | data series | snapshot and motivation computed on **price** returns, spec mandates total return | blocks-scoring | forward score | accept | `data.series`, `snapshot_basis`, corrected snapshot, disqualifier |
| AD-2 | look-ahead / execution | "rebalance at each month end, after the close" contradicts "entry: first close of the next month" | blocks-scoring | forward score | accept | `rule.rebalance`, `rule.entry`, `rule.exit` |
| AD-3 | falsifier units | F3 compares benchmark-relative excess to an absolute cash rate | blocks-scoring | forward score | accept-with-modification | `falsifiers[2]` (F3 only) |
| AD-4 | costs | "every entered and exited name at each rebalance" undefined between full round trip per name and turnover-based | blocks-scoring | forward score | accept | `costs.applied_to`, `costs.per_side_bps`, `costs.turnover_definition` |
| AD-5 | hurdle vintage | F3 says "dated" but the spec pins 4.235% at registration | blocks-scoring | forward score | accept-with-modification | `hurdle.used_in_F3`, `hurdle.sensitivity` |
| AD-6 | cash return | return on cash (`cash_when_empty`, overnight) never defined | clarifies-scoring | forward score | accept | `costs.cash_return` |
| AD-7 | benchmark | equal-weight "buy-and-hold": drift vs monthly rebalance, start date, distributions undefined | blocks-scoring | forward score | accept | `benchmark.primary`, `benchmark.start`, `benchmark.sensitivity` |
| AD-8 | annualisation | "annualised" undefined (geometric vs arithmetic) against a 4.235% hurdle | clarifies-scoring | forward score | accept | `scoring.annualisation` |
| AD-9 | scoring boundary | whether December 2026 (entered 2026-12-01, before registration) counts as month 1 | clarifies-scoring | forward score | accept | `scoring.first_scored_month`, `scoring.first_verdict_eligible` |

---

## 3. Findings in detail

Each entry: the verbatim finding (quoted from `deleg_8b65fc36` / `docs/prereg_review_parent.json`), the adjudication reasoning, the decision, and the exact text the amendment must produce.

### RV-1 — look-ahead: the window endpoint is not anchored

> "The clause `total return over the 12 months ending at the last COMPLETE month end, skipping the most recent month (12-1)` has ambiguity in `last complete month end` but no inherent look-ahead leak if the rule is followed literally—the signal uses data through the signal computation month end, and entry is at the first close of the next month, creating a clean timing separation. However, `last complete month end` is not rigorously defined relative to a reference point, which could allow a future scorer to reinterpret which month qualifies as the window endpoint."

**Adjudication.** The reviewer called this LOW; it is not. The sentence names a window endpoint ("the last complete month end") and simultaneously says a month is skipped, so the window can end at `D` (12 monthly returns through the last complete month) or at `D-1` (12 monthly returns ending one month earlier, the Jegadeesh–Titman "skip a month" formation). The two readings are one month apart and both are defensible from the text. They select different holdings in at least one recent month (IBB replaces SMH under an 11-month variant, §6.4) and they move the 107-month trailing excess from +5.13 to +4.80 pp/yr on price closes and from +6.13 to +2.62 pp/yr on total returns, with t falling from 1.42 to 0.74 (§6.3). A one-month reinterpretation can therefore flip the headline stat. Severity is upgraded to blocks-scoring.

**Decision: accept-with-modification.** Adopt the reading the artefacts actually implement — 12 monthly total returns ending at the last complete month end, with the *entry* month as the month the rule skips. This is the only reading that is simultaneously (a) free of entry-month data, (b) consistent with the recorded December-2026 holding, and (c) comparable to the trailing test that motivates the pre-registration. The true gap variant is recorded as rejected, with its measured cost, so no future scorer can choose it.

**Exact change — replace `rule.signal` with:**

```json
"signal": "12-month total return ending at the last complete month end; the entry month is never used (the '1' in 12-1)",
"signal_formula": "signal_s = adj_close_s(last trading day of month D) / adj_close_s(last trading day of month D-12) - 1, where D is the last calendar month that has closed at the decision date and adj_close is split- and dividend-adjusted (total return). The window contains the 12 monthly total returns of months D-11 through D.",
"signal_example": "Decision at the close of 2026-12-31 (D = 2026-12); entry at the first close of month E = 2027-01 (2027-01-04); signal = adj_close(2026-12-31) / adj_close(2025-12-31) - 1. Neither December 2026 nor January 2027 is in the window. For the 2026-11-30 snapshot, D = 2026-11 and E = 2026-12.",
"signal_variant_rejected": "A one-month-gap variant (window ending at D-1) was considered and rejected: on the same data it moves the trailing 107-month excess from +5.13 to +4.80 pp/yr on price closes and from +6.13 to +2.62 pp/yr on total returns (t 1.30 to 1.17 and 1.42 to 0.74). Only the formula above may be used.",
```

### RV-2a — ambiguity: reference date for "last complete month end"

> "`last complete month end` is not defined relative to what reference date (registration date? signal computation date?)"

**Adjudication.** Distinct from RV-1's endpoint problem: even with the formula pinned, a scorer can choose the decision date to suit the result (for example, score a rebalance using a window that ends at the registration date rather than at the decision close). The spec must name the clock, and the snapshot must carry an explicit as-of date — the parent artefact dates its rows `month_end: (2026, 12)`, which is the *holding* month while the data end 2026-11-30, so a reader cannot tell from the artefact which information set was used.

**Decision: accept-with-modification.** Add the decision clock and the snapshot date/basis.

```json
"decision_clock": "The decision date is the last trading day of month D. The signal may use only data timestamped at or before that close. Rebalance decisions are dated D; execution is dated E = D+1 (see rule.entry). A future scorer may not substitute the registration date, the scoring date, or a month-holding label for D.",
```

and at top level:

```json
"snapshot_as_of": "2026-11-30",
"snapshot_basis": "total return (split- and dividend-adjusted close)"
```

### RV-2b — ambiguity: gaps in the 12-month window

> "No treatment of 12-month window gaps: if a symbol has missing bars (e.g., delisting, suspension), the total-return calculation is unspecified"

**Adjudication.** This is material because the spec's only validity gate is "fewer than 8 symbols have a valid 12-1 signal", and "valid" is never defined. A scorer can truncate the window (inflating or deflating the signal), forward-fill the last print (a stale price), or drop the name — three different selections. The universe includes funds with short histories (XLRE, listed 2015; XLC, listed 2018), so short windows are not hypothetical for any back-extension.

**Decision: accept.** Define validity by data completeness only.

```json
"validation_window": "A symbol has a valid signal only if it has 13 consecutive month-end adjusted closes (D-12 through D) with no missing month. No forward-fill, no interpolation, no partial-window signal. A symbol failing this is excluded from that month's ranking, not carried at its last value. If fewer than 8 symbols are valid, the rule's cash condition applies."
```

### RV-2c — ambiguity: top-3 tie-break

> "Top-3 tie-break not defined: if multiple symbols share the same signal value, there is no rule for which are selected"

**Adjudication.** A tie is rare with float signals but not impossible (identical underlying exposure, or a vendor rounding to 2 dp), and any undefined choice is a free parameter for a future scorer — exactly the failure mode pre-registration is supposed to remove. It is not hypothetical: on the corrected total-return snapshot, XLP and XLB are tied at 18.07 pp (§6.2). Severity blocks-scoring.

**Decision: accept-with-modification.** Adopt the liquidity-then-ticker rule, and add the terminal ticker rule so the ordering is total even when volume is unavailable or also tied.

```json
"tie_break": "Rank by signal descending. Ties broken by higher average daily dollar volume (close x volume) over the same formation window. Any remaining tie broken by ticker ascending (ASCII). The rule is total: no discretionary selection is permitted.",
```

### RV-2d — ambiguity: equal weight rebalanced or drifted

> "`equal weight` rebalancing: ambiguous whether weights are set to 1/3 each at inception and left to drift, or rebalanced to equal weight at each month end (though `rebalance at each month end` leans toward the latter)"

**Adjudication.** The reviewer's lean is right, but "leans toward" is not a rule. Drift vs monthly re-set changes both the return stream and the turnover, and therefore F2 and F4. With three concentrated sector positions over a month the difference is small per month and compounds over 24–107 months; more importantly it changes what the 10 bps is charged on (AD-4), so the two must be decided together.

**Decision: accept.** Monthly re-set to 1/3 at entry, drift inside the month.

```json
"selection": "top 3 by signal, equal weight 1/3 each at the entry price",
"rebalance": "weights are restored to 1/3 each at the entry price of month E",
"hold": "one month, from the entry close of E to the entry close of E+1; intra-month weights drift with prices and are not re-set until the next entry"
```

### RV-3 — survivorship in the 30-symbol universe

> "The 30-symbol universe consists entirely of large, liquid ETFs with long histories. No description of universe construction, no inclusion of delisted/merged symbols, and no broader universe from which these were selected. This survivorship bias potentially inflates returns by excluding failed/faded instruments."

**Adjudication, in two parts.**
1. **Forward test: not biased.** The universe is fixed and all 30 names are listed and trading at registration; the scored quantity is the *paired excess* against the equal-weight return of the same 30 names. Selection cancels in a paired comparison, so survivorship cannot inflate the forward excess. The only exposure is a fund closing mid-test, which RV-2b's validity rule and the cash rule handle.
2. **Trailing motivation: biased, and now doubly so.** The registered rationale cites +4.65 pp/yr over 107 months. That number is (a) survivorship-selected by construction — the list was assembled in 2026 from funds that survived — and (b) computed on price returns (AD-1). It may not be cited as evidence. The artefact `momentum_test_10y_parent.json` already says so in its own `caveats`: "fixed universe chosen today = selection/survivorship bias", "ETFs only, no delisted funds". The spec dropped that caveat when it copied the number.

**Decision: accept-with-modification.** Record the construction and the bias direction, and turn the citation rule into a disqualifier. Scope is claims/promotion, not the forward score — which is why the severity is blocks-scoring with that scope rather than for the score itself.

```json
"universe_as_of": "2026-12-07. All 30 symbols were listed and trading on that date; membership is fixed for the life of the test and may not be added to or reduced.",
"universe_construction": "Fixed list of US-listed liquid ETFs chosen by the hub on 2026-12-07, one per exposure sleeve (broad equity, sectors, rates, credit, real assets, biotech/semis). No screen, no rank, no delisted names: the list contains only funds that still exist.",
"known_limitations": ["The 30-name list is survivorship-selected: funds that closed or faded before 2026-12-07 are absent. Any back-extension of this universe inherits an upward bias; the direction is up, and it cannot be quantified from this universe alone. The forward test is unaffected because membership is fixed before the outcome window and the scored statistic is a paired excess against the same names."]
```

and add to `disqualifiers`:

```json
"citing the 107-month trailing result (+4.65 pp/yr, t=1.26) as evidence of an edge => INVALID_EVIDENCE (price-return, survivorship-selected, and not significant)"
```

### RV-4 — falsifier decidability: the reviewer's clearance is rejected

> "All four falsifiers (F1-F4) are independently decidable from data a scorer could obtain: F1 (paired t-statistic), F2 (costs net of 10 bps round trip), F3 (excess vs ^IRX hurdle), F4 (recomputation at 20 bps round trip). No issues here."

**Adjudication.** Decidability is not correctness. Three defects sit inside that clearance:
- **F3 is a units error** (AD-3): it compares an excess over the *benchmark* to a *cash* rate. Both quantities are in percent, so it computes, and it is wrong.
- **F2/F4 rest on an undefined cost application** (AD-4): "every entered and exited name at each rebalance" can mean 30 bps/month of NAV (three names × 10 bps) or roughly 3–8 bps/month of turnover. That is a factor of 4–10 on the drag, and it decides F4.
- **"Dated" hurdle vs pinned 4.235%** (AD-5): the two readings differ by however far ^IRX moves over 24 months, which is enough to flip F3.

**Decision: reject** the reviewer's "no issues here", and accept AD-3, AD-4 and AD-5 in its place. No spec change is derived from RV-4 itself.

### RV-5 — statistical power of 24 monthly observations

> "The trailing test suggested excess ~0.39 pp/month with sd ~3.9 pp (effect size d = 0.10). A paired t-test with n = 24 monthly observations and d = 0.10 has approximately 7% power at alpha = 0.05 two-sided—far below the conventional 80%. Roughly 785 months (~65 years) would be needed for ~80% power. The 24-month minimum was likely chosen for convenience, not statistical adequacy."

**Adjudication.** The arithmetic is confirmed, and the input is slightly mis-stated. 0.39 pp/month is the *annualised* excess divided by 12 (4.65/12); the paired monthly mean in `momentum_test_10y_parent.json` is **0.477 pp** with sd 3.9, i.e. d = 0.122. Recomputed exactly (non-central t, §6.5):

| effect input | power at n=24, alpha=.05 | months for 80% | mean detectable at n=24 with 80% power |
|---|---|---|---|
| 0.39 pp/mo (d=0.100) | 7.6% | 787 | 2.33 pp/mo (28.0 pp/yr) |
| 0.477 pp/mo (d=0.122) | 8.9% | 527 | 2.33 pp/mo (28.0 pp/yr) |

Either way the design is grossly underpowered: at the trailing effect, F1 fires about 8–9% of the time.

**The recommendation to set the minimum to ~787 months is rejected.** Three reasons:
1. 787 months is 65.6 years. A falsifier that cannot fire inside any plausible holding period of the strategy is not a falsifier; it converts F1 into "never conclude".
2. `minimum_run_months` is a frozen numeric parameter. Changing it after registration is precisely the act the spec's own `OVERFIT_DISQUALIFIED` clause exists to punish, even when the motive is statistical honesty. A pre-registration cannot be amended into adequacy after the fact by raising its own bar; it can only be scored as designed and read honestly.
3. Raising the bar does not fix the actual defect, which is interpretive: a null at 24 months would be read as "no edge" when the test cannot see an edge of the size hypothesised.

**Decision: accept-with-modification.** Keep 24 months as the first verdict point, and fix the interpretation plus disclose the power.

```json
"minimum_run_months": 24,
"power_at_minimum_run": {
  "effect_pp_per_month": 0.477,
  "sd_pp_per_month": 3.9,
  "effect_size_d": 0.122,
  "alpha_two_sided": 0.05,
  "power_at_24_months": 0.089,
  "mde_80pct_power_at_24_months_pp_per_month": 2.33,
  "months_for_50pct_power": 259,
  "months_for_80pct_power": 527,
  "months_for_80pct_power_at_d_0_10": 787
},
"underpowered_rule": "A |t| <= 2 result at n < 527 scored months is reported as INCONCLUSIVE-UNDERPOWERED, never as evidence that the edge is absent. Scoring continues monthly and the running t is reported until |t| > 2 or n >= 527.",
"power_disclosure": "If the true effect equals the trailing estimate (0.477 pp/month), F1 will fail at 24 months with probability ~0.91. That is an accepted false-negative bias, chosen over a 65-year test that could never conclude."
```

The 24-month gate is unchanged, so F1's text and semantics are unchanged; only the reporting rule is added. This is the one decision in this document that is a judgment call the owner may reverse before the re-stamp (§8).

### RV-6 — failed-result interpretability

> "A failed result is interpretable, especially given the strict disqualifiers preventing p-hacking. If F1 fails but F2 passes, the strategy covers costs but isn't significant. If all four fail, the result is clean: the strategy doesn't survive significance or cost hurdles. Conflicting falsifier outcomes (e.g., F1 passes, F3 fails) would give a nuanced but valid picture. The disqualifiers ensure failed results remain unambiguous."

**Adjudication.** Mostly right, but it assumes the four falsifiers have comparable power, and F1 does not (RV-5). "F1 fails, F2 passes" is not a nuanced picture when F1 fails 91% of the time under the hypothesised effect; it is the default outcome. The spec also has no overall verdict algebra, so each reader will assemble one differently.

**Decision: accept-with-modification.** Add the verdict rule (and the annualisation convention it depends on, AD-8).

```json
"verdict": "CANDIDATE only if F1, F2, F3 and F4 all pass. FAILED if F2, F3 or F4 fails. INCONCLUSIVE if F1 is the only failure and n < 527 scored months. Every verdict is reported with the t-statistic, P(excess<=0), the power disclosure and the MDE."
```

### AD-1 — the data series: the snapshot and the motivation are price-return, the spec says total return

The review did not check whether the registered numbers are reproducible under the spec's own definition. They are not. Using unadjusted monthly closes (Yahoo Finance chart API, retrieved 2026-12-07):

- the registration snapshot reproduces **exactly** — XLE 37.58, XBI 30.12, SMH 27.52, IBB 26.84, XLV 16.27, XLB 15.97, XLP 14.92, XLK 13.09 — all at 0.00 pp difference (§6.1). With split- and dividend-adjusted closes the same window gives XLE 41.50, XBI 30.68, SMH 27.91, IBB 27.10, XLV 18.21, XLP and XLB 18.07 (§6.2).
- the 107-month equal-weight benchmark CAGR of **7.89%** reproduces exactly on price returns; on total returns the same construction gives **9.96%** (§6.3).
- the dividend effect is not small and is not random across names: HYG -5.40% price vs **+0.35%** total return over the same window; SHY -1.87% vs **+1.70%**; XLU -3.87% vs -1.13%. Price returns systematically penalise the income sleeves and flatter the zero-yield growth sleeves (SMH, XBI, IBB) that dominate this month's ranking.

**Adjudication.** The spec says "total return" three times, and the recorded numbers are price returns. Either the words or the numbers are wrong, and the forward test cannot be comparable to its own motivation until one is fixed. The words are the registered intent, so the numbers are the defect.

**Decision: accept.** Mandate total return, keep the incorrect snapshot visible as superseded, and regenerate it.

```json
"data": {
  "series": "split- and dividend-adjusted month-end closes (total return). A price-only close series is not admissible for the signal, the benchmark, the cash-inclusive return, or any falsifier.",
  "vendor_note": "Record the vendor and the adjustment convention next to the snapshot. Adjusted closes must reproduce the recorded total-return snapshot within 0.05 pp."
},
"snapshot_superseded": {
  "as_of": "2026-11-30",
  "basis": "PRICE return - non-conforming",
  "ranking": [{"symbol": "XLE", "mom_12_1_pct": 37.58}, {"symbol": "XBI", "mom_12_1_pct": 30.12}, {"symbol": "SMH", "mom_12_1_pct": 27.52}],
  "why_superseded": "Computed from unadjusted closes. Contradicts rule.signal ('total return'). Reproduces exactly as a price-return series (8/8 symbols, 0.00 pp), so the divergence is the series, not the window."
}
```

and replace `current_ranking_at_registration` with the total-return values in §6.2 (same top-3 set: XLE 41.50, XBI 30.68, SMH 27.91 — the selection is unchanged, the values and the rest of the ranking are not).

Add to `disqualifiers`:

```json
"using a price-only series for any scored quantity => INVALID_SCORING"
```

### AD-2 — the spec's execution clock contradicts itself

`rule.rebalance` says "at each month end, after the close". `rule.entry` says "first close of the next month". These are two different timestamps one trading day apart; a scorer can execute at the month-end close (capturing the overnight gap and day 1) or at the next month's first close (not capturing them). On a monthly strategy this is a per-month return difference of the gap plus one day, and it is exactly the kind of leak the pre-registration is meant to close.

**Adjudication.** The registered intent is clearly the conservative one ("no look-ahead", entry at the next month's first close); "rebalance at each month end, after the close" describes the *decision*, not the fill, and is simply badly worded.

**Decision: accept.** Rewrite the three fields so the clock is single-valued, and state what is deliberately not captured.

```json
"rebalance": "decision at the close of the last trading day of month D (month end = last trading day of the calendar month)",
"entry": "first close of month E = D+1 (market-on-close of E's first trading day; if that day is a holiday, the next trading day)",
"exit": "first close of month E+1, immediately before that month's entry",
"execution_note": "The position is not held overnight from D's close to E's first close and does not earn E's day-1 return; that gap is deliberately forgone to keep execution strictly after the signal. The signal uses no data after D's close."
```

### AD-3 — F3 compares a benchmark-relative excess to a cash rate

`falsifiers[2].test` = "annualised excess exceeds the dated cash hurdle", `fails_if` = "excess <= hurdle". But "excess" everywhere else in the spec means excess over the equal-weight universe (F1, F2, `scoring.primary_statistic`). Comparing that to ^IRX is dimensionally wrong: a strategy returning 20% against a benchmark returning 16% "fails" F3 with excess 4.0% even though it beat cash by 15 pp, and a strategy returning 3% against a benchmark returning -1% "passes" with excess 4.0% even though it lost to cash.

**Adjudication.** The falsifier's *meaning* ("beating cash") is right; its formula is wrong. Fixing the formula preserves the meaning, which is the distinction the amendment brief requires ("do not change the falsifiers' meaning; fix defects").

**Decision: accept-with-modification.** F3 only; F1, F2, F4 untouched.

```json
{
  "id": "F3",
  "test": "annualised net total return of the strategy (after 10 bps costs) exceeds the time-weighted ^IRX over the same scored months",
  "fails_if": "net annualised return <= hurdle",
  "also_report": "the benchmark-relative excess, so the two comparisons are never confused"
}
```

### AD-4 — the cost application is undefined, and it decides F4

`costs.applied_to` = "every entered and exited name at each rebalance". If every retained name is treated as entered and exited every month, the drag is 3 x 10 bps = 30 bps/month = 3.6%/yr of NAV. If cost is charged on traded notional, a name held for a year pays almost nothing and rotation pays 10 bps per round trip. The gap is 3-10x the drag, and F4 doubles it — so the ambiguity decides a falsifier by construction.

**Adjudication.** Replace the phrase with an arithmetic rule; keep 10 bps round trip and the 2x stress exactly as registered.

**Decision: accept.**

```json
"round_trip_bps": 10,
"per_side_bps": 5,
"applied_to": "gross traded notional at each monthly rebalance: 5 bps on every buy, 5 bps on every sell. A full 1/3-sleeve rotation costs 10 bps of NAV. A retained name pays only on the trade that restores its weight to 1/3.",
"turnover_definition": "turnover_m = 0.5 * sum_s |w_s(m+) - w_s(m-)| with w(m-) the drifted weight and w(m+) the target weight",
"stress": "F4 recomputes with per_side_bps = 10 (20 bps round trip) and no other change"
```

### AD-5 — "dated cash hurdle" vs 4.235% pinned at registration

`hurdle.value_at_registration_pct` = 4.235 and F3 says "dated cash hurdle". Over 24-107 months ^IRX moves far more than the 0.4-0.8 pp margins this test will produce. A scorer can pick the fixed 4.235% (easy) or the time-weighted path (hard) and get opposite F3 outcomes.

**Decision: accept-with-modification.** Time-weighted is the primary (it is what "dated" means and it is the harder, honest test); the fixed value is reported as a sensitivity and kept as the registration record.

```json
"used_in_F3": "time-weighted average of ^IRX over the scored months, weighted by days in each month",
"rule": "report excess against the benchmark and against the dated cash hurdle; never against zero",
"sensitivity": "also report F3 against the fixed registration value 4.235%"
```

### AD-6 — the return on cash is never defined

`cash_when_empty` says "hold cash for the month", and AD-2 creates a one-day cash position between D's close and E's first close. Neither is priced. If cash earns 0% while the hurdle is ^IRX, the rule is internally inconsistent (it penalises itself for holding cash); if cash earns ^IRX, that must be stated.

**Decision: accept.**

```json
"cash_return": "idle cash accrues ^IRX (13-week T-bill, discount basis) at actual/360 from execution to execution; if ^IRX is unavailable for a date, use the last available print, and if none exists, 0"
```

### AD-7 — the benchmark's own construction is undefined

`benchmark.primary` = "equal-weight buy-and-hold of the same 30-symbol universe over the same window". "Buy-and-hold" implies no rebalancing (weights drift); "equal-weight" implies restoration. The start date is also unstated (registration 2026-12-07 vs first entry 2027-01-04), and distributions are not specified. Since the paired differences are the whole test, the benchmark's drift convention is as material as the strategy's own (RV-2d).

**Decision: accept.** Monthly-rebalanced equal weight is primary because it is the only construction that keeps "equal weight" true over time and it is what the trailing artefact used (it reproduces its 7.89% exactly, §6.3); the pure-drift version is a required sensitivity.

```json
"primary": "equal weight (1/30) total return of the same 30 symbols, rebalanced to 1/30 at each monthly entry close, distributions reinvested",
"start": "the first entry close of the first scored month (2027-01-04)",
"sensitivity": ["drift equal weight (never rebalanced, distributions reinvested)", "SPY total return"],
"why": "isolates selection skill from beta and puts the benchmark on the same rebalance clock as the strategy"
```

### AD-8 — "annualised" is undefined

F2, F3 and F4 all compare an "annualised" quantity to 0 or to 4.235%. Geometric compounding and arithmetic x12 differ by roughly 0.5-1.5 pp/yr at these variances — the same order as the margins being tested. F3 in particular can flip on the convention alone.

**Decision: accept.**

```json
"annualisation": "geometric: (prod_m (1 + x_m))^(12/n) - 1, applied identically to the strategy, the benchmark and the difference; the arithmetic mean x 12 is also reported"
```

### AD-9 — is December 2026 a scored month?

The falsifier says "scoring on any month before 2026-12-31" is a disqualifier, the spec's `first_eligible_decision` is the 2026-12-31 month end, and the registered snapshot shows a December-2026 holding that was entered on 2026-12-01 — before registration. A scorer can count 2026-12 as month 1 (it is "after" the registration date in wall-clock terms) and reach 24 months one month early.

**Decision: accept.** Fix the boundary explicitly.

```json
"first_scored_month": "2027-01 - the first holding month entered after the 2026-12-31 decision. December 2026 was entered 2026-12-01, before registration, and is not scored.",
"first_verdict_eligible": "2028-12 (24 scored months)"
```

---

## 4. Unsafe to score until fixed

Four buckets. Every item is a definition, not a parameter, so the fixes do not disturb the registered thesis or the four falsifiers' arithmetic.

1. **Information set and data series** — RV-1, RV-2a, AD-1. Without these, the signal can be computed from a different month and from a different price series than the registered one. AD-1 is already proven to change the recorded values (XLE 37.58 price vs 41.50 total return) and the motivation (benchmark 7.89% price vs 9.96% total return).
2. **Selection set** — RV-2b (validity), RV-2c (tie-break). Without these, a different top-3 can be selected from the same data. The tie is live: XLP and XLB are both 18.07 on the corrected snapshot.
3. **Portfolio mechanics** — RV-2d (drift), AD-2 (execution clock), AD-4 (cost application), AD-6 (cash return). Without these, the monthly return series and the cost drag are not reproducible; AD-4 alone spans a 3-10x difference in drag, which is the difference between passing and failing F4.
4. **Benchmark and hurdle** — AD-3 (F3 units), AD-5 (hurdle vintage), AD-7 (benchmark drift/start/distributions). Without these, F3 and the paired excess are not computable as written; AD-3 currently compares two different quantities.

Not unsafe for the forward score, but required before any promotion or claim: RV-3 (the trailing +4.65 pp/yr must be withdrawn as evidence), RV-5 and RV-6 (a null at 24 months must be labelled inconclusive, not absent).

---

## 5. Coverage of the five dispatched review areas

| Review area | Findings | Decision coverage |
|---|---|---|
| Look-ahead leaks | RV-1, RV-2a, AD-1, AD-2 | All four decided; three blocks-scoring; the review's LOW severity on RV-1 upgraded with measured sensitivity |
| Ambiguity a scorer could exploit (tie-break, drift, gaps) | RV-2b, RV-2c, RV-2d, AD-3, AD-4, AD-5, AD-7, AD-8, AD-9 | All decided; every one has a field-level change |
| Survivorship in the 30-symbol universe | RV-3 | Decided with a two-part split: forward test unbiased, trailing claim withdrawn |
| Statistical power of 24 observations | RV-5 | Numbers confirmed, recommendation to raise the minimum rejected, interpretation fixed |
| Falsifier decidability / interpretability | RV-4, RV-6, AD-3, AD-4, AD-5 | Reviewer's clearance rejected; three defects accepted; verdict algebra added |

No finding is left undecided. `RV-4` is the only rejection.

---

## 6. Verification evidence

All computations in this section were run on 2026-12-07 against monthly bars from the Yahoo Finance chart API (`query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1mo&range=11y`), unadjusted `close` and `adjclose`. The code is in §6.6. These are reproduction checks, not the engine's exact rerun: my monthly returns are close-to-close with entry assumed at D's close and no cost drag, so the 107-month figures are indicative (plus or minus 0.5 pp). The two exact matches below — the 8/8 snapshot and the 7.89% benchmark — are the load-bearing evidence, and they are exact to 0.01 pp.

### 6.1 The snapshot is price-return: exact reproduction

Window: 2025-11-28 (last trading day of Nov 2025) to 2026-11-30 (last trading day of Nov 2026). Recorded values are from `prereg_momentum_12_1.json` / `momentum_test_parent.json`.

| Symbol | Recorded | Recomputed, unadjusted close | Diff | Recomputed, adjusted close (spec basis) |
|---|---|---|---|---|
| XLE | 37.58 | 37.58 | 0.00 | 41.50 |
| XBI | 30.12 | 30.12 | 0.00 | 30.68 |
| SMH | 27.52 | 27.52 | 0.00 | 27.91 |
| IBB | 26.84 | 26.84 | 0.00 | 27.10 |
| XLV | 16.27 | 16.27 | 0.00 | 18.21 |
| XLB | 15.97 | 15.97 | 0.00 | 18.07 |
| XLP | 14.92 | 14.92 | 0.00 | 18.07 |
| XLK | 13.09 | 13.09 | 0.00 | 13.67 |

All 30 recorded values in `momentum_test_parent.json` were recomputed, not just the eight shown: every one reproduces on unadjusted closes, with a maximum residual of 0.005 pp (pure 2-dp rounding) and the same rank order. The divergence from "total return" is therefore the series, not the window.

### 6.2 Corrected (total-return) snapshot, same window

This is the ranking the amendment should install in place of `current_ranking_at_registration` (same top-3 set, different values; ranks 5-30 move).

| Rank | Symbol | Price (recorded) | Total return (corrected) |
|---|---|---|---|
| 1 | XLE | 37.58 | 41.50 |
| 2 | XBI | 30.12 | 30.68 |
| 3 | SMH | 27.52 | 27.91 |
| 4 | IBB | 26.84 | 27.10 |
| 5 | XLV | 16.27 | 18.21 |
| 6 | XLP | 14.92 | 18.07 |
| 7 | XLB | 15.97 | 18.07 |
| 8 | XLK | 13.09 | 13.67 |
| 9 | KRE | 10.21 | 12.83 |
| 10 | EEM | 10.01 | 12.17 |
| 11 | IWM | 9.99 | 11.11 |
| 12 | XLI | 8.63 | 9.87 |
| 13 | EFA | 5.50 | 9.12 |
| 14 | XLRE | 4.85 | 8.55 |
| 15 | SPY | 7.25 | 8.40 |
| 16 | XLF | 6.64 | 8.32 |
| 17 | VNQ | 4.17 | 8.11 |
| 18 | QQQ | 6.28 | 6.78 |
| 19 | XLY | 1.74 | 2.58 |
| 20 | SHY | -1.87 | 1.70 |
| 21 | HYG | -5.40 | 0.35 |
| 22 | XLU | -3.87 | -1.13 |
| 23 | IEF | -6.02 | -2.24 |
| 24 | LQD | -7.05 | -2.61 |
| 25 | XLC | -5.31 | -4.14 |
| 26 | TLT | -9.64 | -5.40 |
| 27 | ITB | -7.36 | -6.09 |
| 28 | XME | -8.28 | -7.99 |
| 29 | GLD | -14.37 | -14.37 |
| 30 | SLV | -24.23 | -24.23 |

Rank changes versus the price basis are concentrated in the income sleeves: XLP 7 to 6 and XLB 6 to 7 (tied at 18.07 on total return — a live tie-break case, RV-2c), EFA 16 to 13, XLRE 17 to 14, HYG 23 to 21, XLC 22 to 25. The level differences are pure distributions: XLP +3.15 pp, HYG +5.75 pp, SHY +3.57 pp, XLU +2.74 pp; GLD and SLV are unchanged because they pay none.

### 6.3 The trailing test is also price-return

Recorded in `momentum_test_10y_parent.json`: 107 months (2018-02 to 2026-12), top-3 CAGR 12.54%, equal-weight benchmark CAGR 7.89%, paired t 1.26, excess 0.477 pp/month.

| Construction (107 months, monthly close-to-close, no costs) | Top-3 CAGR | EW benchmark CAGR | Excess pp/yr | Mean diff pp/mo | t |
|---|---|---|---|---|---|
| **Price, 12-month ending at D (engine reading, RV-1)** | 13.02 | **7.89** | +5.13 | 0.505 | 1.30 |
| Price, 12-1 gap | 12.69 | **7.89** | +4.80 | 0.474 | 1.17 |
| Total return, 12-month ending at D | 16.09 | 9.96 | +6.13 | 0.562 | 1.42 |
| Total return, 12-1 gap | 12.59 | 9.96 | +2.62 | 0.307 | 0.74 |

The benchmark CAGR of **7.89% reproduces exactly on price returns** and is **9.96% on total returns**. That is conclusive for AD-1: the registered motivation was computed on price returns. The four constructions also show the size of RV-1's ambiguity: excess moves from +6.13 to +2.62 pp/yr and t from 1.42 to 0.74 with a one-month window shift.

### 6.4 A one-month window shift changes the holdings

Top-3 on the 2026-11-30 snapshot under three readings (price closes):

| Reading | Top-3 selection |
|---|---|
| 12 monthly returns ending 2026-11 (adopted, RV-1) | XLE 37.58, XBI 30.12, SMH 27.52 |
| 12 monthly returns ending 2026-10 (gap variant) | XLE 54.83, SMH 48.32, XBI 26.65 |
| 11 monthly returns 2025-12 to 2026-11 | XLE 39.16, XBI 31.44, **IBB 30.65** (SMH 24.74 drops out) |

The set is stable under the two 12-month readings by luck, not by construction, and it changes under the 11-month variant. IBB replaces SMH — a different holding, a different return stream, a different backtest.

### 6.5 Power, exact non-central t

Two-sided alpha = 0.05 unless stated. Effect sd = 3.9 pp/month.

| Effect | d | Power at n=24 | n for 50% | n for 70% | n for 80% | n for 80% at alpha=.10 |
|---|---|---|---|---|---|---|
| 0.39 pp/mo | 0.100 | 7.6% | 387 | 620 | 787 | 620 |
| 0.477 pp/mo | 0.122 | 8.9% | 259 | 415 | 527 | 415 |

Minimum detectable mean at n=24 with 80% power: **2.33 pp/month (27.9 pp/yr)**. The mean that just reaches |t|=2 at n=24 is 1.65 pp/month (19.8 pp/yr). Both are 3.5-5x the effect the strategy is actually hypothesised to have.

### 6.6 Code

```python
import math, statistics, json, urllib.request, datetime
from scipy import stats

def chart(sym, rng="11y"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1mo&range={rng}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    res = json.loads(urllib.request.urlopen(req, timeout=25).read())["chart"]["result"][0]
    return {datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m"): (c, a)
            for t, c, a in zip(res["timestamp"],
                               res["indicators"]["quote"][0]["close"],
                               res["indicators"]["adjclose"][0]["adjclose"])}

# 107-month paired test; k=0 price close, k=1 adjusted close;
# gap=0 -> window D-12..D (adopted); gap=1 -> window D-13..D-1
def paired(data, months, uni, k=0, gap=0, start="2018-02", end="2026-12"):
    idx = {m: i for i, m in enumerate(months)}
    rets, bench = [], []
    for m in months:
        i = idx[m]
        if not (start <= m <= end):
            continue
        d = months[i - 1]
        s0 = months[i - (13 + gap)]
        sig = [(s, data[s][d][k] / data[s][s0][k] - 1) for s in uni
               if data[s].get(d) and data[s].get(s0)]
        held = [s for s, _ in sorted(sig, key=lambda x: (-x[1], x[0]))[:3]] if len(sig) >= 8 else []
        rets.append(sum(data[s][m][k] / data[s][d][k] - 1 for s in held) / 3 if held else 0.0)
        b = [data[s][m][k] / data[s][d][k] - 1 for s in uni if data[s].get(m) and data[s].get(d)]
        bench.append(sum(b) / len(b))
    diffs = [r - b for r, b in zip(rets, bench)]
    cagr = lambda xs: ((math.prod(1 + x for x in xs)) ** (12 / len(xs)) - 1) * 100
    t = statistics.mean(diffs) / (statistics.stdev(diffs) / math.sqrt(len(diffs)))
    return dict(n=len(rets), cagr=round(cagr(rets), 2), ew=round(cagr(bench), 2),
                excess_pp_yr=round(cagr(rets) - cagr(bench), 2),
                mean_pp_mo=round(statistics.mean(diffs) * 100, 3), t=round(t, 2))

# power, exact non-central t
def pw(N, d, alpha=0.05):
    c = stats.t.ppf(1 - alpha / 2, N - 1); nc = d * math.sqrt(N)
    return 1 - stats.nct.cdf(c, N - 1, nc) + stats.nct.cdf(-c, N - 1, nc)
```

---

## 7. What the amendment may not touch

These are frozen numeric parameters. A clarification that pins their *definition* is not a change; a change to any of these values is `OVERFIT_DISQUALIFIED` by the spec's own terms, and this adjudication does not authorise one:

- universe: the same 30 symbols, no additions or removals;
- signal: 12 monthly total returns, one-month execution lag (the window definition in RV-1, not a different lookback);
- selection: top 3, equal weight 1/3;
- costs: 10 bps round trip, and the 2x (20 bps) stress in F4;
- hurdle: ^IRX, 4.235% recorded at registration (the *vintage rule* for F3 is AD-5; the value is unchanged);
- minimum run: 24 months (RV-5 keeps it);
- significance: two-sided |t| > 2;
- the four falsifiers' meaning: F1 significance, F2 net-positive excess, F3 beating cash, F4 surviving 2x cost. AD-3 corrects F3's units; it does not change what F3 asks.

The amendment must also record `revision` and an `amendment_log` with one line per finding id, so the diff is auditable, and must not touch `registered_at` (the re-stamp is a separate, verified step in the parent task).

---

## 8. Handoff notes

1. **Amendment order.** RV-1/AD-1 first (the signal definition and series), then RV-2b/2c/2d, then AD-2/AD-4/AD-6, then AD-3/AD-5/AD-7/AD-8, then the reporting fields (RV-3/RV-5/RV-6/AD-9). The later fields quote values produced by the earlier definitions.
2. **Corrected snapshot.** Install §6.2 as the total-return snapshot and keep §6.1 as `snapshot_superseded`. Do not delete the price-return record: it is the evidence that the defect was found and fixed before the first scored month.
3. **Re-stamp before 2026-12-31.** The first eligible decision is the 2026-12-31 month end; an amendment after the first scored month is disqualified by the spec's own terms. The parent task owns the re-stamp.
4. **One judgment call the owner may reverse:** RV-5 keeps `minimum_run_months=24` and fixes the interpretation instead of raising the minimum to 527/787. The arithmetic for raising it is in §6.5; the reasons for not raising it are in RV-5. If the owner prefers a longer minimum, it must be decided and stamped before 2026-12-31, and it must be recorded as a deliberate parameter change in `amendment_log` — not quietly.
5. **Known gap in this adjudication:** the engine that produced `momentum_test_10y_parent.json` was not located in the repo, so §6.3 is a reproduction, not an exact rerun (top-3 CAGR 13.02 vs recorded 12.54 at the adopted reading). The exact benchmark match (7.89%) and the exact snapshot match (8/8 at 0.00 pp) are sufficient to establish the price-return defect, but the trailing numbers should be regenerated by the engine before any of them is cited again.
