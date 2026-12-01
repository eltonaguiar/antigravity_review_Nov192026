# M-108 — Cross-asset predictability mission (2026-12-01)

**Status:** assigned, not started. No paper trades until the gates below pass.
**Source:** Mercury (FreeLLMAPI) draft, reviewed and corrected by the operator.

## What Mercury got right (keep verbatim)

- Pre-registration of every hypothesis before results, with an explicit decision rule.
- Purged walk-forward with purge ≥ 1 bar and embargo ~ 1 bar to kill label overlap.
- Block permutation (blocks ~20 bars) with N ≥ 1000, not i.i.d. shuffles.
- Family-wide multiple-testing correction (Bonferroni/BH), reporting raw and corrected p.
- Per-class execution realism: mutual funds at next NAV, options need Greeks, futures need roll,
  forex in pips, crypto in slippage bands.
- Paper trading only **after** validation, with TP/SL written before entry.
- Mandatory self-critique sprint (lookahead, survivorship, cost, OOS reuse, regime sensitivity,
  ±10% hyperparameter stability).

## Three corrections that must be applied before execution

### 1. A naive baseline is mandatory for every target

Mercury's acceptance rule is absolute: `OOS IC > 0.03 OR R² > 0.05 OR Sharpe > 1.0`. That is exactly
how H-272 was falsely validated: its level R² of 0.62–0.87 looked strong until compared with
“tomorrow's vol = today's vol,” which scores 0.958–0.984. Absolute fit on a persistent target measures
persistence, not skill.

Every model must be scored on the **same folds** against a declared naive baseline:

| Target | Mandatory baseline |
|---|---|
| Vol level (rv20 next day) | today's rv20 (persistence) |
| Vol direction (up/down) | persistence of the last change sign; 0.50 |
| Price direction (next bar/day) | base rate / always-long |
| Strategy net return | buy-and-hold, same costs |
| Cross-sectional rank | equal-weight class |

Report **ΔIC** and **ΔR²** versus that baseline. A model that does not beat it is `NO EDGE` or
`OVERLAY ONLY` and cannot be called validated.

### 2. Acceptance is conjunctive, not a disjunction

Replace `IC > 0.03 OR R² > 0.05 OR Sharpe > 1.0` with:

```
PASS = ΔIC > 0.01 vs naive baseline            (or ΔR² > 0 for a level target)
   AND after-cost net Sharpe > 1.0             (or net return > buy-and-hold, same costs)
   AND block-permutation p < 0.05 (N >= 1000)
   AND BH-FDR q < 0.05 across the whole family
```

Anything failing any clause is `REJECTED`, logged with the failing number, not revived silently.
For an overlay, the equivalent gate is a positive lower bound on ΔR²/ΔIC versus trailing vol; if it
is not positive, use trailing vol directly and record `NO INCREMENTAL SKILL`.

### 3. The paper ledger must contain the baseline leg

A paper trade without a same-period baseline leg cannot distinguish alpha from beta or persistence.
Each `ft_paper_trade` needs a paired baseline observation (buy-and-hold or trailing-vol-sized
exposure) and a `prediction_note` naming the trigger rule and the model version/seed. Seed the ledger
only after clauses 1 and 2 pass. Today that means **zero** new paper trades from H-272.

## Mission (corrected, condensed)

**Objective:** determine which asset class is most predictable by ML, quantify the edge, and convert
only surviving signals into paper trades. Final report: `reports/METHODOLOGY_CROSS_ASSET_2026-12-01.md`.

**Phase 0 — data matrix.** class | proxy tickers | history start | bar frequency | source | costs |
execution constraints. Log every download (function, cache path, date range, rows, NaN count).
Options with no historical OI are `BLOCKED-DATA`; do not impute.

**Phase 1 — pre-registration.** For every hypothesis: `{ID, family, asset_class, features, target,
horizon, model, eval protocol, baseline, acceptance criteria, decision}`. The baseline field is
required. Register before any result is seen.

**Phase 2 — features.** Blocks: candle, TA, momentum, vol (RV5/RV20/vol level), cross-sectional rank,
time (DOW/hour/month). Causal only: rolling windows over past data, drop leading NaNs, scalers fit on
train folds only.

**Phase 3 — model zoo.** Linear baselines, HistGradientBoosting, RandomForest, LSTM/TCN only where
history supports it, symbolic rules for candlestick combos. Nested tuning on train folds, frozen
before OOS.

**Phase 4 — evaluation (OOS only).** Purged walk-forward (5 splits), per-fold and pooled IC, Spearman
IC, R², AUC, hit rate, after-cost Sharpe. Block permutation N=1000. Diebold-Mariano for model
comparison. Family-wise BH correction. Report Δ versus the naive baseline for every row.

**Phase 5 — paper trading.** Only validated signals. Fields: id, entry_date, ticker, direction,
entry_price, trigger_rule, tp, sl, size_pct, baseline_leg, model_version, created_at, plus
class-specific fields. Max 1R risk; TP/SL before entry; max 1 active trade per universe; kill-switch
at 3 consecutive losses or 20% paper-equity drawdown → halt and COMS broadcast.

**Phase 6 — theory factory.** Falsifiable theories, each pre-registered and evaluated on the second
half of history after building the trigger set on the first half. Report hits, average edge, permuted p.
Examples: candlestick clusters on BTC; engulfing at the 200-day on SPY; VIX term-structure slope
(extends H-272, with the persistence baseline); fund-flow lead/lag if data exists.

**Phase 7 — reporting.** Per phase, COMS status. Final MD sections: objective, data/limitations,
pre-registration, features, models, CV/OOS, Monte Carlo, multiple testing, costs/execution, paper-trade
spec, results per class (best model, metrics, baseline delta, p, verdict), top-3, critique, replication
checklist.

**Phase 8 — critique sprint.** Lookahead, survivorship, cost underestimation, OOS reuse, stale data,
regime stress (2018/2020/2022), ±10% hyperparameter stability. Append to the report.

## Definition of done

- Registry updated with every ID decided (including rejects).
- `reports/METHODOLOGY_CROSS_ASSET_2026-12-01.md` written with the baseline column present.
- Paper ledger seeded only for signals that pass all four clauses, each with a baseline leg.
- COMS final broadcast with per-class best algorithm, overall top-3, and an honest verdict.
- Filing rows written to `ejaguiar1_backtests` (`bt_*`); forward rows to `ejaguiar1_stocks` (`ft_*`).

## Assignment

| Agent | Scope | Filing key |
|---|---|---|
| GitHub Copilot | volatility family, H-266/H-272 re-test against persistence | `2026-12-01-m108` |
| Kilo Code | equities/ETF, hold-times and DSR | `2026-12-01-m108` |
| Zoo Code | cross-asset atlas, finish OOS or report STALLED | `2026-12-01-m108` |
| Antigravity swarm | adversarial audit and gate corrections | `2026-12-01-m108` |
| Buffy / freebuff | ETF/stock forward clocks, PBO | `2026-12-01-m108` |

Paper trading: **none** until a signal passes all four clauses; record `NO_INCREMENTAL_SKILL` where the
baseline wins.

## Mercury follow-up review (2026-12-01)

### Rejected: the H-272 paper-trade seed proposal

Mercury proposed seeding `paper_trade_live.jsonl` for BTC/QQQ/ETH with an H-272 regime overlay
(`forecast > trailing * 1.05` = expansion, halve size, widen stops). Rejected for three reasons:

1. **H-272 has no incremental skill.** It scores R² 0.62–0.87 against a persistence baseline of
   0.958–0.984. The overlay would be trailing vol with extra noise, not a model.
2. **The example numbers are inconsistent with the live seeds.** Mercury's BTC example is
   `forecast 240 bps` vs `trailing 337 bps` (a 29% gap). The actual seeds are BTC 239.7 vs 239.7,
   ETH 337.1 vs 333.6, SPY 211.4 vs 199.5, QQQ 291.9 vs 301.0, GLD 217.0 vs 213.9. A model that
   reproduces trailing vol cannot forecast a 29% drop.
3. **Paper without a baseline leg is not evidence.** A regime overlay on a persistent series is
   beta/persistence wearing a model costume.

If an overlay is papered at all, it uses **trailing rv20** directly, records `NO_INCREMENTAL_SKILL`,
and carries a paired baseline leg. No H-272 trades.

### Accepted: the multiple-testing stack

- BH-FDR pooled across all registered tests, with the planned family size fixed at pre-registration.
- Max-t block permutation (blocks ~20 bars, N ≥ 1000) to control family-wise error under
  cross-asset dependence.
- Deflated Sharpe (Bailey–López de Prado) for any strategy claim, with N = registered trials.
- Promotion: `REJECTED` → `PROVISIONAL` → `VALIDATED`.

One correction to the promotion rule: **30 days is not enough**. A daily signal has ~20 observations in
30 days, which cannot separate an edge from noise. `VALIDATED` requires forward n ≥ 100 closed rows and
a CI lower bound on net return above the baseline; otherwise the status stays `PROVISIONAL`.

### Corrected: cost assumptions

Mercury's equity cost of 1–2 bp contradicts the estate's measured 12.0749 bp round trip and would
resurrect families already killed at cost. Use the measured bands only: equity 12.0749, ETF 6.7122,
bond ETF 0.6144, FOREX 7.533 (upper bound), crypto 20–52 bp. Options and forex data sources are noted
for a future procurement decision; no paid data is purchased under this mission.

### Implemented

`tools/multiple_testing.py` (stdlib only) with 9 passing tests:

- `bh_fdr(pvals, alpha)` — Benjamini–Hochberg, returns reject and adjusted p.
- `max_t_permutation(observed, null_matrix)` — family-wise p under dependence.
- `deflated_sharpe(sr, n_trials, n_obs, skew, kurt)` — DSR probability.
- `survives(...)` — conjunctive BH + DSR gate.

Gate order for every claim: beat the naive baseline → BH q < 0.05 → max-t p < 0.05 → DSR ≥ 0.95 →
forward n ≥ 100 with CI-LB above baseline.

## Result — H-273 volatility change → direction (2026-12-01)

Tested the one novel theory left (Mercury's Theory C): does a change in realized volatility predict
next-day or next-5-day direction?

- Design: 5 assets × 2 horizons × 7 variants × 2 sides = **140 tests**; features `d_rv20`,
  `d_logrv20`, `d_rv5`, `d_logrv5`, acceleration, z-score, lags, and the H-272 forecast delta;
  walk-forward 750d/125d with purge = horizon; 70/30 split; last 30% untouched OOS; 5/10/12 bp per
  side; 200 blocked-label permutations with full refit.
- Result: **0/140 survive BH-FDR**; minimum BH p = **0.697**; 7 raw p < 0.05, exactly the 7 expected
  under a global null. Mean AUC 0.5000, max 0.555.
- The one test above net Sharpe 1.0 at 12 bp is QQQ h=1 logistic: **Sharpe 1.22, BH p 0.697**.
  It is long 93.2% of days, hit 0.5503 vs always-long 0.5485 (+0.18 pp), per-year AUC ~0.503. A
  bull-market beta curve with vol timing, not a direction signal.
- Inverse (reversal) rejected too: mean Sharpe −0.99 inverted vs −0.63 direct; the negative mean is
  the OOS bull tape, not skill.
- H-272 reproduced as non-incremental: HGB vol-level R² 0.686–0.914 vs persistence 0.956–0.983.
- Artifacts: `results/voldelta_2026-12-01/`, report `results/VOLDELTA_RESULT_2026-12-01.md`.

Verdict: **NO**. This is the sixth rejection of price-direction prediction. Volatility remains a
risk-sizing input (trailing `rv20`), not a directional trade signal.


