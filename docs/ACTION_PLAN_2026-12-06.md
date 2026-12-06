# Action plan — 14 verifiable tasks (2026-12-06)

Reconciles: the 51-item hardening backlog (`docs/feedback/backlog/*.json`), the 17-gate readiness scorecard,
the 18-gate quality-picks page, and the three review rounds. Ordered by information gain, not by size.

Total: **14 tasks · 6 P0 · 16.5 engineer-days**.

Every task carries an acceptance test and a command that fails today. `python tools/verify_action_plan.py` runs all of them.

| # | Pri | Days | Task | Why (measured) |
|---|---|---|---|---|
| T1 | P0 | 1 | Fix forward-ledger filter order so the first forward trade can close | The regression gate runs before the forward_start filter in etf_forward_tracker.py and eq_forward_tracker.py,  |
| T2 | P0 | 0.5 | Remove silent variant truncation (MAX_VARIANTS=20) from round_runner.expand | round_runner.py:255 returns out[:MAX_VARIANTS] with MAX_VARIANTS=20, so any grid over 20 combos is silently cu |
| T3 | P0 | 1 | Canonical ledger: collapse duplicates and quarantine undated rows | 2,306 exact duplicate rows shrink standard errors and 1,752 rows have null entry_ts/exit_ts (all 53 R13_meme_r |
| T4 | P0 | 1 | Cost and fill reconciliation against published prices | Only 31.6% of 434 price-matched trades land within +/-25bps of the close-to-close move; implied cost median 4. |
| T5 | P0 | 1 | Trial registry v2: append-only, hash-chained, counts every variant | Trial counts disagree across artifacts (120/154/362/658) and 11 hub rows advertise sweeps while only 1 records |
| T6 | P0 | 1 | DSR at honest N with N-sensitivity and a power curve | 8 of 164 rows pass at class N, 1 at N=46, 0 at N=100 and N=1000; power for a true annual Sharpe of 0.5 is <0.1 |
| T7 | P1 | 1 | Non-overlap floor and effective sample size on every candidate | Top-5 overlap is 73-98%; non-overlapping counts are 129/94/211/163/169, so n=375 is really ~129 independent be |
| T8 | P1 | 1 | Regime gates: CUSUM break detector and drawdown circuit breaker | Returns concentrate in SPY uptrends (17.9%/trade up-calm vs 0.2% down-stress for CRYPTO_BB_BREAKOUT) and nothi |
| T9 | P1 | 1 | Pre-registration immutability and OVERFIT_DISQUALIFIED | preregistrations.json carries a registration hash but nothing invalidates a run whose parameters or universe c |
| T10 | P1 | 2 | Fail-closed CI: statistical gates block publication | CI runs JS-syntax and anchor checks only; no statistical gate can stop a failing row from rendering as a candi |
| T11 | P2 | 1 | Deterministic readiness and quality pages from artifacts | Readiness shows 1 PASS / 11 FAIL / 5 NOT WIRED and quality picks 0/104 passing; both are generated, but nothin |
| T12 | P2 | 1 | Single ledger of record: hub ladder derives from the audit registry | The hub ladder shows 74 CANDIDATE while the audit page reports 1; two ledgers, no declared system of record. |
| T13 | P2 | 2 | Point-in-time universe with delisted names | data/ holds current symbols only (59 CSVs, no delisted names, MCD absent), so survivorship is unquantified. |
| T14 | P3 | 2 | Execution simulator: next-open fills, stop-first intrabar rule, capacity | No fill model exists; the reconciliation gap (31.6% within 25bps) is consistent with an undocumented fill conv |

## Detail

### T1 — Fix forward-ledger filter order so the first forward trade can close  (P0, 1d)
*Source:* EXEC-01, FWD-01, readiness G1
*Why:* The regression gate runs before the forward_start filter in etf_forward_tracker.py and eq_forward_tracker.py, so the first forward trade is refused; 7 filed tests show 0 closed trades and the runner aborts on a schema mismatch.
*Acceptance:* A synthetic forward row yields one closed trade; docs/forward_progress.json regenerates with generated_at < 24h and at least one test with realized.n > 0.
*Verify:* `python tools/verify_action_plan.py --task T1`

### T2 — Remove silent variant truncation (MAX_VARIANTS=20) from round_runner.expand  (P0, 0.5d)
*Source:* STAT-01, new defect
*Why:* round_runner.py:255 returns out[:MAX_VARIANTS] with MAX_VARIANTS=20, so any grid over 20 combos is silently cut and the discarded variants never enter the trial count that DSR divides by.
*Acceptance:* expand() on a 30-combination grid returns 30 and emits a discarded_variants count; no literal out[:MAX_VARIANTS] remains.
*Verify:* `python tools/verify_action_plan.py --task T2`

### T3 — Canonical ledger: collapse duplicates and quarantine undated rows  (P0, 1d)
*Source:* STAT-03, EXEC-03, G9
*Why:* 2,306 exact duplicate rows shrink standard errors and 1,752 rows have null entry_ts/exit_ts (all 53 R13_meme_rev rows), so they cannot be overlap-checked or walk-forwarded.
*Acceptance:* docs/ledger_reconciliation.json shows undated=0 and duplicates=0, with quarantined rows retained in a separate file.
*Verify:* `python tools/verify_action_plan.py --task T3`

### T4 — Cost and fill reconciliation against published prices  (P0, 1d)
*Source:* STAT-03, review round 3
*Why:* Only 31.6% of 434 price-matched trades land within +/-25bps of the close-to-close move; implied cost median 4.9bps against the 26bps the review calls realistic.
*Acceptance:* Reconciliation report documents the fill convention (next-open, intrabar stop-first) and reaches >=80% within tolerance, or the affected rows are excluded with a reason.
*Verify:* `python tools/verify_action_plan.py --task T4`

### T5 — Trial registry v2: append-only, hash-chained, counts every variant  (P0, 1d)
*Source:* STAT-01, PROC-01
*Why:* Trial counts disagree across artifacts (120/154/362/658) and 11 hub rows advertise sweeps while only 1 records variants_tested, so DSR has no honest denominator.
*Acceptance:* registry.jsonl has one row per (family, variant) with prev_hash; a verifier recomputes the chain and reports N; DSR reads the same N.
*Verify:* `python tools/verify_action_plan.py --task T5`

### T6 — DSR at honest N with N-sensitivity and a power curve  (P0, 1d)
*Source:* STAT-02, PROC-02
*Why:* 8 of 164 rows pass at class N, 1 at N=46, 0 at N=100 and N=1000; power for a true annual Sharpe of 0.5 is <0.1% at n=100-300, so the threshold must be derived from the sample.
*Acceptance:* A published table lists survivors at N=46/100/296/1000 and a power curve computed on the actual sample; the gate threshold cites that curve.
*Verify:* `python tools/verify_action_plan.py --task T6`

### T7 — Non-overlap floor and effective sample size on every candidate  (P1, 1d)
*Source:* G12, STAT-04
*Why:* Top-5 overlap is 73-98%; non-overlapping counts are 129/94/211/163/169, so n=375 is really ~129 independent bets and a 200 floor retires four of five leaders.
*Acceptance:* Every row exposes n_nonoverlap; rows below 200 are rendered INSUFFICIENT_N and cannot be a candidate.
*Verify:* `python tools/verify_action_plan.py --task T7`

### T8 — Regime gates: CUSUM break detector and drawdown circuit breaker  (P1, 1d)
*Source:* G11, review round 3
*Why:* Returns concentrate in SPY uptrends (17.9%/trade up-calm vs 0.2% down-stress for CRYPTO_BB_BREAKOUT) and nothing implements either filter.
*Acceptance:* Per-strategy regime table with n and CI per state; a strategy must be positive in >=2 states with n>=30; breaker fires at min(15%, 0.5 x backtest maxDD) in a fixture test.
*Verify:* `python tools/verify_action_plan.py --task T8`

### T9 — Pre-registration immutability and OVERFIT_DISQUALIFIED  (P1, 1d)
*Source:* PROC-02, G10
*Why:* preregistrations.json carries a registration hash but nothing invalidates a run whose parameters or universe changed after filing.
*Acceptance:* Changing a parameter, universe member, or exit rule flips the row to OVERFIT_DISQUALIFIED in the registry and removes it from rankings.
*Verify:* `python tools/verify_action_plan.py --task T9`

### T10 — Fail-closed CI: statistical gates block publication  (P1, 2d)
*Source:* G5, readiness FAIL
*Why:* CI runs JS-syntax and anchor checks only; no statistical gate can stop a failing row from rendering as a candidate.
*Acceptance:* A PR that worsens any gate (duplicates, undated, overlap, reconciliation, benchmark) fails `ledger_reconcile.py --strict` in CI; the workflow is required.
*Verify:* `python tools/verify_action_plan.py --task T10`

### T11 — Deterministic readiness and quality pages from artifacts  (P2, 1d)
*Source:* readiness, quality picks
*Why:* Readiness shows 1 PASS / 11 FAIL / 5 NOT WIRED and quality picks 0/104 passing; both are generated, but nothing proves regeneration is byte-stable or that no manual number can be typed in.
*Acceptance:* Re-running the generators twice produces identical JSON hashes (timestamp field stripped) and the pages read only those JSON files.
*Verify:* `python tools/verify_action_plan.py --task T11`

### T12 — Single ledger of record: hub ladder derives from the audit registry  (P2, 1d)
*Source:* dual status
*Why:* The hub ladder shows 74 CANDIDATE while the audit page reports 1; two ledgers, no declared system of record.
*Acceptance:* strategies.json statuses are derived from the registry build, and a mismatch test fails when hub and audit disagree.
*Verify:* `python tools/verify_action_plan.py --task T12`

### T13 — Point-in-time universe with delisted names  (P2, 2d)
*Source:* P1, review round 3
*Why:* data/ holds current symbols only (59 CSVs, no delisted names, MCD absent), so survivorship is unquantified.
*Acceptance:* Universe snapshot per decision date with a hash; delisted symbols present; survivorship sensitivity reported.
*Verify:* `python tools/verify_action_plan.py --task T13`

### T14 — Execution simulator: next-open fills, stop-first intrabar rule, capacity  (P3, 2d)
*Source:* P2, CUSUM review
*Why:* No fill model exists; the reconciliation gap (31.6% within 25bps) is consistent with an undocumented fill convention.
*Acceptance:* 100-trade replay within tolerance of recorded fills; both-barriers-touched fixture asserts the stop-first branch; ADV participation cap documented.
*Verify:* `python tools/verify_action_plan.py --task T14`

## Sequence logic

T1 first because no other gate can be measured while forward rows cannot close.
T2 second because every DSR number divides by a trial count that is silently capped at 20.
T3–T4 make the ledger trustworthy (duplicates, undated rows, cost/fill reconciliation).
T5–T6 make the gate honest (append-only registry, DSR at real N with a power curve).
T7–T10 enforce: non-overlap floor, regime breakers, pre-registration immutability, fail-closed CI.
T11–T14 harden the presentation and the data: deterministic pages, one ledger of record, PIT universe, execution simulator.

Deliberately excluded because already done (per `enhance_roadmap.already_done`): portfolio annualisation via non-overlapping leg chaining,
the OOS coverage CI gate, and the trade-date key fallback. Do not re-implement.


## Review corrections folded in (v2 order)

Two of the three reviewers landed; the third route (axforge) returned HTTP 402 "tokens used up", so that
review was written in-parent (same seat, same evidence). Both findings change scheduling, not scope.

**plan_review_1 — acceptance tests were self-reported.** T1–T5 passed by reading generated report files
(`ledger_reconciliation.json`, `forward_progress.json`), which can be edited to claim success. Tightened
checks must import and run the real code: `etf_forward_tracker.run_forward()` on a synthetic forward-dated
row, `round_runner.expand()` on a 30-combination grid asserting `len == 30`, and duplicates/undated
recomputed directly from `docs/all_trades.json` rather than from the report.

**plan_review_3 — ordering defects.** T11 (deterministic pages) must not precede T12 (single ledger of
record): determinism over two disagreeing ledgers just renders the contradiction reliably. And T14 belongs
early, not last — its fill convention is the reference T4 reconciles against, so T4 currently measures
against nothing.

Corrected order (also `order_v2` in `action_plan.json`):

    T1 -> T2 -> T3 -> T14a (fill convention, P0) -> T4 -> T5 -> T12 -> T11
       -> T6 -> T7 -> T8 -> T9 -> T10 -> T13 -> T14b (capacity/impact, P2)

Merges: **T4 + T14a** (simulator defines the fills reconciliation measures) and **T11 + T12** (pages are a
view of the ledger of record, never a second source). T14 splits so the blocking half ships early.
