# Pre-first-scored-month verification — PR-2026-12-07-MOM121 (v5)

**Verified:** 2026-12-07, against `origin/main` of `eltonaguiar/antigravity_review_Nov192026`.
**Artifact:** `docs/strategy_hub/prereg_momentum_12_1.json` — version 5, revision 5, `frozen_params = true`,
`status = PRE_REGISTERED_NOT_STARTED`, `registered_at = 2026-12-07T20:03:32Z`.
**Spec blob:** sha256 `1a4310f50b5a5ec0ef5311cb7a9a70be91b5eeb90eefca1aafba47c36020e0cd`, 32,471 bytes.

This is the root verification for the review task. The four child tasks (adjudication, power analysis, v3
amendment, v4 restamp) are on `origin/main`. This pass re-read the registered spec against its own v1 frozen
values, the review adjudication, and the task's frozen list. It found one defect v4 still carried, fixed it in
v5, and re-stamped.

## 1. Defect found in v4: the frozen significance gate had been replaced

- v1 (`0fb2bd1`) registered F1 as `|t| > 2 on paired monthly excess after >= 24 months`, with
  `scoring.significance = "two-sided t on the paired monthly differences; require |t| > 2"`.
- v2 (`f1304cd`) replaced that gate with a 90% CI-replication decision rule and moved `|t| > 2` to an
  informational statistic. v3 (`ab43bf3`) and v4 (`d7382dc`) carried the replacement while their handoffs and
  amendment logs recorded "F1 semantics unchanged" / "F1_semantics_unchanged: true".
- The review adjudication — the document v3 cites as its basis — states in section 7 that
  `significance: two-sided |t| > 2` is a frozen parameter the amendment "may not touch", and RV-5's decision is
  to keep the gate, keep 24 months, and add disclosure plus an underpowered reading. v3/v4 implemented the
  disclosure but not the gate.
- The spec's own `disqualifiers[0]` says `any parameter change after this registration => OVERFIT_DISQUALIFIED`.

So v4 contradicted the registration, the adjudication it cites, and its own disqualifier. The contradiction
matters because the significance threshold is the parameter whose ex-ante fixity makes the forward test credible.

## 2. Resolution (v5)

1. **F1 restored** to `|t| > 2 on the paired monthly excess after >= 24 scored months (two-sided)`;
   `scoring.significance` restored verbatim in meaning from v1. `minimum_run_months` stays 24.
2. **CI reading demoted, not deleted.** The v2–v4 `CONSISTENT / INCONSISTENT / NO_CONCLUSION` reading is now
   `scoring.replication_diagnostic_reported_not_gating`: reported every month, never a pass condition. Its
   anchor (+4.65 pp/yr) is the price-return prior while the scored series is total return, so it cannot be the
   gate without a units mismatch.
3. **Verdict made total.** `scoring.verdict` previously left `F1 the only failure at n >= 628` undefined. It now
   reads: FAILED if F2/F3/F4 fails or if F1 is the only failure at n >= 787 (informative null);
   INCONCLUSIVE-UNDERPOWERED if F1 is the only failure at n < 787.
4. **Artifact paths corrected** from `momentum_test_10y_parent.json` / `momentum_test_parent.json` to the
   `docs/` paths where both files actually exist.

Nothing else moved. Checked field-by-field against v4 (`3b2c3e7`): `rule` (signal, universe, selection,
entry, exit, tie-break, validation, cash), `costs`, `hurdle`, `benchmark`, F2, F3 and F4 are byte-identical.
Against v1: the 30-symbol universe is identical, 10 bps round trip / 5 bps per side, 20 bps F4 stress,
4.235% hurdle, 24-month minimum, and F1's meaning.

## 3. Mechanical checks against `origin/main`

| Check | Result |
|---|---|
| JSON parses | yes (`json.loads`, exit 0) |
| version / revision | 5 / 5 |
| frozen_params | true |
| universe | 30 symbols, identical to v1 |
| F1 | `|t| > 2 after >= 24 scored months` — matches v1 |
| F2 / F3 / F4 | identical to v4 (semantics untouched) |
| costs | 10 bps round trip, 5 bps per side, F4 at 20 bps |
| hurdle | ^IRX, 4.235% at registration, time-weighted in F3 |
| minimum run | 24 months |
| `registered_at` > `amended_at` | 2026-12-07T20:03:32Z > 2026-12-07T20:03:17Z |
| `registered_at` before deadline | 2026-12-07 < 2026-12-31, and before the first scored month (2027-01) |
| amendment commits precede the stamp | `3018188` (v5) then `a9b7af3` (stamp) |
| stamp commit touches only `registered_at` | yes — 1 file, 1 insertion, 1 deletion |
| last commit touching the spec on origin/main | `a9b7af3` (the stamp) |
| artifact paths resolve | `docs/momentum_test_10y_parent.json`, `docs/momentum_test_parent.json` both present |

`docs/fresh_picks.html` section 8 was brought in line with the spec in the same amendment commit: the
"Decision rule (v2)" row is now the frozen significance gate, the power note uses the power report's exact
figures (7.6% / 8.5% at n=24; 787 months for 80%), and the ambiguity note now states the 13-month-end-close
validity rule, the liquidity-then-ticker tie-break, and the total-return series instead of the superseded v2
wording.

## 4. What remains, declared rather than fixed

- **Power.** At the trailing effect size the 24-month test has 7.6% power as a true 5% test (8.5% at the
  literal cutoff); 80% needs 787 months (65.6 years). A |t| <= 2 before 787 scored months is
  INCONCLUSIVE-UNDERPOWERED, never evidence of absence. This is the accepted false-negative bias of keeping a
  registered gate at a reachable horizon.
- **F3 is near-unpassable.** The 4.235% hurdle sits 0.009 sd under the assumed 4.65 pp/yr effect: F3 passes
  51.7% of the time at n=24 even if the edge is exactly as large as the trailing estimate. The threshold is
  not changed, because changing it would change a falsifier's meaning.
- **Universe survivorship** is declared and non-removable: the 30-name list contains only funds still listed
  on 2026-12-07. Membership is fixed before the outcome window, and the scored statistic is a paired excess
  against the same names.
- **The 107-month motivation is price-return and survivorship-selected.** It is preserved in
  `snapshot_superseded`, is a prior rather than evidence, and may not be cited as a finding.

## 5. Reproduction

```
git -C <repo> show origin/main:docs/strategy_hub/prereg_momentum_12_1.json | sha256sum
git -C <repo> log --oneline -3 origin/main -- docs/strategy_hub/prereg_momentum_12_1.json
git -C <repo> show --stat a9b7af3          # stamp commit: registered_at only
python docs/strategy_hub/reports/power_momentum.py   # power figures, scipy 1.18.1
```

The review's original six findings remain in `docs/prereg_review_parent.json`; the 18-finding adjudication is
`docs/strategy_hub/reports/prereg_momentum_review_adjudication.md`; the v4 checklist is
`docs/strategy_hub/reports/prereg_momentum_restamp.md`.
