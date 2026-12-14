# Round progress log — December 2026

Paper only, zero capital, no trade recommendations. Newest section on top.
Each section: item taken from the honest backlog, the pre-registered rule, the measured numbers,
the verdict. Pre-registrations are committed before results and are never edited after the fact.

---

## 2026-12-13 21:55:00 EST — Round 5: DSR against the FULL accumulated trial family

### Item taken from backlog (cheapest unrun)
The lane's champion (crypto TS-momentum 20/50, pooled OOS SR 1.542) had only ever been deflated against a
12-trial sub-family (round 3: DSR 0.788). Every other backlog item was already run:
round 2 covered the FOREX 10d min-hold second window (NOT_REPLICATED, window A negative at every hold
length) and the HAR sizing gate (only 2/8 symbols improved — REJECT). So the unrun item was the full-family
deflation, which is pure measurement: no parameter changes, no OOS tuning.

### Pre-registration (committed before computing: `docs/PREREG_dsr_family_full_20261213.md`)
- Family: every numeric OOS Sharpe under keys {ann_sharpe, sharpe, sr, oos_sharpe} in the lane's
  `hyp_*.json` / `round*.json` / `results_*.json`, restricted to entries whose sibling `n` is 299-300
  (per-symbol OOS) or 2392-2400 (pooled OOS) on the 8-name daily crypto panel; replays of the same
  config deduped; every kept and dropped entry written to an audit ledger.
- Statistic: Bailey/López de Prado DSR, annualisation sqrt(365), identical code path to rounds 3-4
  (verified by reproducing the stored round-3 DSR exactly).
- Pass rule: **PROVEN only if DSR >= 0.95 at the full N**. Abort and report if N < 12 or if the champion
  does not reproduce at 1.542 +- 0.01.
- Explicitly stated in the pre-registration: this test can only DEMOTE. DSR is a multiplicity correction,
  not a promotion gate; the standing gate (OOS beats base, both disjoint halves better, 5000-draw bootstrap
  95% CI of the mean difference excluding zero, n_OOS >= 100) is untouched.

### Measured
Harvest: 286 raw entries, 263 kept, 23 dropped as config replays.
106 pooled-portfolio trials (n 2392-2400), 157 per-symbol trials (n 299-300).
Trial SR: mean 0.479, std 1.788, min -19.20 (1h orderflow z24, SOLUSDT), max 2.215
(volscale momentum DOGEUSDT per-symbol). Pooled-only trial SR: mean 0.615, std 0.747.

Champion harness reproduction (equal-weight 8-name portfolio, 20/50 sign vote, 6 bps/side, flat-start OOS):
pooled SR **1.566** @ n=299, skew 0.785, kurt 11.51, PSR vs zero 1.000.
Cross-check against round 3 on the same code path: base(20/50/100) 0.809 vs 0.816; only120 -0.612 vs -0.484.

| deflation scope | observed SR | N | trial-SR std | expected max under null | DSR |
|---|---|---|---|---|---|
| full family (pooled + per-symbol) | 1.566 | 263 | 1.788 | 5.104 | **0.0000** |
| pooled portfolio trials only | 1.566 | 106 | 0.747 | 1.905 | **0.0093** |
| best per-symbol trial vs per-symbol family | 2.215 | 157 | 2.230 | 5.990 | **0.0000** |
| round-3 sub-family (reproduction check) | 1.096 | 12 | - | 1.0526 | 0.7884 (stored 0.7884) |

### Verdict: NOT_PROVEN
- The pre-registered abort clause fired on the narrow reading: reproduction is 1.566 vs 1.542,
  |diff| 0.024 > 0.01. The deviation is harness granularity (base reproduces to 0.007, only120 to 0.128),
  not a different strategy, so the DSRs are reported as diagnostics rather than as the formal test.
- Even taken at face value, no scope reaches 0.95. The cleanest comparison — same-aggregation trials only,
  N=106 — puts the expected best-of-N at SR 1.905 against the champion's 1.566, i.e. the champion is
  *below* what the family's own dispersion says a null run would produce. DSR 0.0093.
- What survives: the champion is robustly positive versus zero (PSR 1.000). What does not survive is
  distinguishability from best-of-N. That is a weaker claim than round 3's DSR 0.788 implied, and it
  matches the direction the lane has been heading: the 20/50 improvement was never separable from noise.

### Notes and limits (stated because they matter)
- Mixing per-symbol and pooled trials in one family inflates the trial-SR std (1.788 vs 0.747) and pushes
  sr0 to 5.10, which is not a meaningful null. The N=106 pooled-only figure is the better-conditioned one and
  is the number to trust; both agree on the verdict.
- The champion reproduction needed a harness re-derivation (concatenated per-symbol streams give SR 1.087,
  the equal-weight portfolio gives 1.566). The round-3 numbers are only reproducible as a portfolio, so
  "pooled" in earlier artifacts means cross-sectional equal weight, not pooled trade concatenation. That
  ambiguity should be written into the protocol doc.
- Not tested here: cross-class DSR (equities/ETF/FX/commodity/futures). Mixing evaluation streams would
  bias the deflation downward for reasons unrelated to multiplicity, so it is deliberately left open.

### Backlog after this run
1. Both-halves + bootstrap test for the 20/50 champion at the portfolio definition used to reproduce 1.566 —
   the earlier bootstrap used concatenated streams and cannot be reused.
2. Cross-class DSR on each class's own trial family (one family per class, never pooled across classes).
3. FUTURES baseline 1.2858 (n=101, live intrabar ledger) still has no challenger; that requires live-data
   work, not panel work.
