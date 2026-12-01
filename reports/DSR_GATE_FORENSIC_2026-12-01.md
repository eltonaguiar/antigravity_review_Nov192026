# DSR / PBO / forward-gate forensic — 2026-12-01

Verification of the Antigravity audit's load-bearing claims. I re-read the source and re-ran the arithmetic; I am not adopting a claim just because it is dramatic.

## Confirmed

### 1. `spa_ok` is inverted

`alpha_engine/fundamental_macro_gates.py:755`:

```python
spa_ok = spa_pvalue > 0.95
```

A p-value above 0.95 is the *least* significant result. The gate passes non-significance and fails significance. That alone makes the long-term gate unable to certify a real strategy.

### 2. The DSR gate is reading a different object than the current DSR

- `alpha_engine/deflated_sharpe.py:179` returns a **probability in [0,1]** (`_norm_cdf((SR - SR*)/SE)`), and it does use skew and kurtosis.
- `tools/deflated_sharpe.py`'s `_deflated_sharpe()` explicitly says the previous version returned the **z-score** and now returns a probability.
- `tools/deflated_sharpe_results.json` was last written **2026-11-22 23:37** but says `generated: 2026-06-06T06:34:07Z`. Its top row has `dsr: 15.0783` and 29 of 45 strategies "survive". A probability cannot be 15. This artifact is a z-score artifact.
- `fundamental_macro_gates.py:753` still tests `dsr > 2.0`; `portfolio_theories.py:166` still tests `dsr < 1.64`. Those are z-score thresholds, not probability thresholds.

So the exact "never true" claim depends on which artifact feeds the pick. The **semantic mismatch is real**: at least one live gate consumes a stale z-score while the canonical implementation now returns a probability. That is not a safe state.

### 3. PBO is computed on a zero-filled ragged matrix

`tools/per_class_edge_harness.py:849`:

```python
mat = pd.concat(list(ret_series.values()), axis=1).fillna(0.0).to_numpy(dtype=float)
pbo = pbo_cscv(mat)
```

A zero return is not a missing observation. The file's own later text warns against exactly this. The PBO number is therefore method-dependent, not a stable property.

I did not reproduce the 0.58 headline. The methods I ran span roughly **0.08–0.285**; the as-coded fill is around **0.215**. The honest output is **PBO not computable on this ragged board**, with the method stated. The 0.58 claim is retracted; do not use it.

### 4. The quick crypto forward result is void

The 07:32Z score gave `7/10` to the model. Recomputing from the same 10 rows:

```
corr(model - trail, AE advantage) = -1.0000
straddling rows                  = 0 / 10
all 10 realised vols below both forecasts
```

`AE_trail - AE_model` is exactly the negative of the forecast difference when both forecasts are on the same side of the realisation. Zero straddles means zero information. The 7/10 is arithmetic, not skill.

It also read an **unfinished 07:00Z bar**; four fetches of that bar's close moved `60480.39 → 60468.70 → 60477.67 → 60451.72`, and realised values changed between deterministic runs. Earliest honest re-score is **08:05Z** (cutoff + h + 2), with QLIKE/log-vol scoring, a printed straddle count, and a determinism check.

**Verdict: VOID.** The frozen predictions remain valid; the scorer does not.

### 5. `origin/main` still has the NaN bug

`git show origin/main:tools/feature_signals/orchestrator.py` still writes:

```python
json.dumps(payload, indent=2)
```

The `allow_nan=False` / `_json_safe` fix is on the working branch only. The 5/5 CI strict-JSON failure is live. Any "fixed" claim must name the ref; HEAD is not production.

## What I am not adopting

- **"The canonical DSR ignores skew and kurtosis"** — false for `alpha_engine/deflated_sharpe.py`. It passes both into `sharpe_variance` and `deflated_sharpe_ratio`. The stale artifact and the semantic mismatch are the real defects.
- **"PBO 0.58, severely overfit, 2.9× too low"** — retracted. Range is method-dependent; the correct statement is "not computable without a missing-data rule."
- **"Leakage is not your problem"** — overstated. The audit found 1 live leak, 3 needing review, and 12 unreviewed L3 sites. Do not treat the label model as clean.
- **`dsr > 2.0` is always false** — only if the value is a probability. The stale artifact supplies z-scores. The actionable statement is "the gate's units are ambiguous and the artifact is stale," not a one-line universal.

## Required order

1. Decide one DSR unit and write it in the type/docstring: probability or z-score.
2. Regenerate `tools/deflated_sharpe_results.json` from current code; date-gate it and fail closed if older than 7 days.
3. Fix `spa_ok` to `spa_pvalue < 0.05`.
4. Fix PBO to skip or explicitly handle missing cells; print the method and a range.
5. Move `allow_nan=False` to `origin/main`, then rerun CI.
6. Re-run the forward score at 08:05Z with the four checks; do not promote the n=10 result.

Until 1–4 are resolved, **0/66 is not proof of no edge**; it is proof that the certification layer cannot currently certify anything.
