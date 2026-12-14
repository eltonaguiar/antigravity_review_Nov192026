# Round progress log — December 2026

Paper only, zero capital, no trade recommendations. Newest section on top.
Each section: item taken from the honest backlog, the pre-registered rule, the measured numbers,
the verdict. Pre-registrations are committed before results and are never edited after the fact.

---

## 2026-12-14 00:36:00 EST — Round 6: full promotion gate for the 20/50 champion, portfolio definition

### Item taken from backlog (cheapest unrun)
Backlog item 1 from round 5: the champion had only ever been bootstrapped at the trade-concatenation
definition (which yields SR 1.087 and is not the configuration that reproduces round 3), so the standing
promotion gate — OOS better than base, both disjoint halves better, 5000-draw bootstrap 95% CI of the mean
difference excluding zero, n_OOS >= 100 — had never been applied to the equal-weight portfolio stream that
reproduces 1.566. Pure measurement: no parameter re-estimated, no OOS data used for any choice.

### Pre-registration (committed before computing: `docs/PREREG_champion_gate_portfolio_20261214.md`)
- Primary spec: equal-weight 8-name portfolio of per-symbol net OOS returns; signal = mean of
  sign(c[i]/c[i-L]-1) over L in the leg set; no vol target, no cap; 6 bps/side on |w[i]-w[i-1]|;
  flat start; OOS = bars [0.70n, n-2] = 299 bars. Base legs {20,50,100}; champion legs {20,50}.
- Pass rule: PROVEN only if (1) full-OOS SR_champ > SR_base, (2) SR_champ > SR_base in both disjoint
  halves (149 / 150 bars), (3) 5000-draw iid bootstrap (seed 20261214) 95% CI of mean paired daily
  difference excludes zero, (4) n_OOS >= 100. Any failure => NOT_PROVEN.
- Abort clause: champion full-OOS SR must reproduce 1.566 +- 0.02.
- Secondary diagnostics (no verdict authority): live form (15% vol target, 2x cap), moving-block
  bootstrap (block 10), per-symbol deltas, turnover.

### Measured (n_OOS = 299 bars, 8 names, 2026 panel)
| | full OOS | half 1 (149) | half 2 (150) |
|---|---|---|---|
| base 20/50/100 | 0.803 | -0.601 | 1.950 |
| champion 20/50 | **1.560** | **-0.544** | **3.069** |
| difference | +0.757 | +0.057 | +1.119 |

Reproduction: 1.560 vs 1.566 (|diff| 0.006, inside the +-0.02 tolerance); base 0.803 vs the stored
0.809 — the same harness-granularity deviation noted in round 5. All 8 symbols improve:
BTC +1.029, ETH +0.951, SOL +0.603, XRP +0.459, NEAR +0.382, BNB +0.522, ADA +0.073, DOGE +0.605.

Paired daily difference: mean 9.32e-4, sd 7.43e-3, t = 2.17 (two-sided p = 0.030).
5000-draw iid bootstrap 95% CI of the mean difference: **[+1.41e-4, +1.77e-3]**, excludes zero
(SR units: +0.36 to +4.55). Moving-block bootstrap (block 10): [+4.9e-5, +2.01e-3], also excludes
zero. Turnover rises 0.1106 -> 0.1446 per bar (+31%), already charged at 6 bps/side.
Secondary live form (15% vol target, 2x cap): base 0.679, champion 1.712 (diff +1.033), halves
-0.590/-0.380 and 1.861/3.380, iid CI [+5.1e-5, +6.4e-4] — same direction, diagnostic only.

### Verdict: PROVEN (relative claim only)
All four pre-registered conditions pass, so the lane's config question is settled on this panel:
**dropping the 100-bar leg beats keeping it** at the equal-weight portfolio definition. That is the
entire content of the verdict. It is not a claim of an absolute edge: round 5's full-family DSR
(0.0093 at N=106, 0.0000 at N=263) still says the 1.566 level is not distinguishable from best-of-N.
The two statements answer different questions — "is this better than the incumbent config?" (yes) and
"is the resulting SR better than the best a null search of this family would produce?" (no).

### Notes and limits (stated because they matter)
- The half-1 pass is thin: both configs lose money in that half and the champion is better by only
  +0.057 SR. The gate is met as written, but the evidence is concentrated in half 2.
- The iid CI excludes zero by a narrow margin in daily units (lower bound 1.4e-4 vs mean 9.3e-4);
  t = 2.17 is not a large effect. The block bootstrap agrees, so the result is not an artefact of
  iid resampling, but it is not a robust-looking margin either.
- One panel only (1000-bar 8-name crypto). Round 4's trade-level version of this comparison on the
  independent Yahoo-5y panel had a CI that included zero, so the cross-dataset gate is the real test
  of whether this PROVEN generalises. It is unrun at the portfolio definition.
- The pre-registration file's timestamp was corrected from a typo (00:45 -> 00:35) before this
  commit; the commit `ed4f43a` predates any computation and no hypothesis or rule text changed.

### Backlog after this run
1. Same gate at the portfolio definition on the independent Yahoo-5y panel (SPY-free crypto 5y
   cache), to test whether the 20/50 promotion is dataset-specific — round 4's trade-level CI
   included zero there.
2. Per-class DSR with one trial family per class (equities/ETF/FX/commodity/futures), never pooled.
3. FUTURES baseline 1.2858 (n=101, live intrabar ledger) still has no challenger; needs live data.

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
