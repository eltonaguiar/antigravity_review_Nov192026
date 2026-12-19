# PREREG Round 38 — Reconcile Round 36 crypto IS Sharpes vs current snapshot (pre-registered before computing)

Date: 2026-12-19 10:29:00 EST
Paper only, zero capital, no trade recommendation.

## Item from honest backlog
Round 37 backlog item 2: "Reconcile Round 36 crypto IS Sharpes vs current
daily_ohlcv.json snapshot (harness/snapshot discrepancy flagged above)."
Round 37's lane variant did not reproduce Round 36's stored crypto IS
Sharpes on the current snapshot (champion (20,) IS daily SR 0.0619 not
reproduced). Round 36 numbers are not re-litigated there; this run checks
whether they are reproducible on the current snapshot under any plausible
harness variant, or whether the snapshot itself must have changed.

## Hypothesis
Expectation stated a priori: NOT_REPRODUCED exactly — no plausible harness
alignment variant on the current daily_ohlcv.json snapshot will match all
21 stored Round 36 trial IS daily Sharpes to <1e-6, pointing to a snapshot
difference (data revised/extended between Round 36 and now) rather than a
pure harness-convention difference. The stored Round 36 JSON
(round36_crypto_family_dsr.json, in strategy_lane and docs/) is the target;
its DSR 0.6324 verdict (NOT_PROVEN) is not assumed wrong either way.

## Target (fixed)
Stored trial_IS_daily_SR list (21 values, configs = 1-leg then 2-leg combos
of {10,20,30,50,100,200} in itertools order), champion IS 0.06186489835092745
for (20,), var_trial 5.916e-04, sr0 0.046751459609180555, OOS ann SR 1.2545,
DSR 0.6324.

## Data (fixed before computing)
- C:/Users/zerou/diag/strategy_lane/daily_ohlcv.json as it exists now
  (report symbols, bar count, first/last timestamps as found).
- No other data source. No tuning on OOS: the fit criterion is closeness
  to the stored IS Sharpes only.

## Variant grid (fixed before computing, exhaustive over these axes)
For each of the 21 configs, single-leg positions are sign(close_t-close_{t-L})
per symbol (identical under sign/mean-sign for 1 leg; for 2-leg configs use
sign(sum of leg signs) per Round 36 prereg). Axes:
- return type: log | simple
- signal lag applied to returns: 0 (contemporaneous), 1, 2 bars
- cost: 0 or 6 bps/side on |position change|, charged either same-bar or
  prior-bar (cost=0 duplicates collapse)
- warmup/IS window: net[0:700]; net[200:700]; net[Lmax:700] (per-config
  max leg); net returns within first 700 closes (699 bars)
- Sharpe ddof: 1 (ddof=0 differs by known factor, checked only if a
  ddof=1 variant matches to <1e-3)

## Procedure
1. Compute IS daily Sharpe for all 21 configs under every variant above;
   score = max abs error and mean abs error vs stored list.
2. Report best 5 variants by max abs error.
3. Also recompute the full Round 36 preregistered harness exactly as written
   (lag-1, log returns, 6 bps/side same-bar, IS first 700, OOS last 300,
   B/L DSR) on the current snapshot and report champion, DSR, halves,
   bootstrap CI (5000 draws, seed 38) for comparison with stored values.

## Pass / verdict rule (pre-registered)
- REPRODUCED_EXACT: some variant has max abs error < 1e-6 across all 21.
- REPRODUCED_APPROX: best variant max abs error < 1e-3 (convention-level
  difference only).
- NOT_REPRODUCED: otherwise; report best variant and whether the
  IS-champion identity ((20,)) changes under the best variant and under
  the as-preregistered harness.
Corrected Round 36 verdict reported separately: if as-preregistered
harness on current snapshot gives DSR>=0.95 & N>=12 & T>=100 it would be
PROVEN, else NOT_PROVEN (same rule as Round 36). No parameter tuning.
