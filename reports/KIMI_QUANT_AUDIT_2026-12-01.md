# Kimi docs + quant-code audit — 2026-12-01

Read-only audit of Kimi documentation and trading Python. 4,840 Kimi `.md` paths were found; after content hashing, **5,450 copies collapse to 337 unique documents**. This is triage, not a claim that every flagged doc is wrong.

## Inventory

```
Kimi .md paths                 4,840
unique documents                  337
duplicate copies skipped        5,450
unique docs risk >= 8              32
unique docs risk >= 5             201
```

Risk is a review priority, not a verdict. It rises for random train/test splits, look-ahead language, impossible claims, and missing costs/OOS/data specs.

## Highest-risk unique documents

| Risk | Document |
|---:|---|
| 12 | `tools/kimi_research_2026_05_20/ML_PM_CT_SYNTHESIS_REPORT.md` |
| 11 | `.scratch/reports_backup_pre_h266patch/kimi_riseoftheclaw_promotion_diagnosis_2026_04_29.md` |
| 11 | `Kimi_Agent_From Coin Flip to Hedge Fund Picks/hedge_fund_quality_framework.md` |
| 11 | `research/NB98_KIMI_DOCS_2026-12-01.md` |
| 11 | `swarm_runs/kimi_audit_2026_05_03/info_other_tools.md` |
| 10 | `KIMI_CLAW_RESEARCH_FEB162026/strategies/high_sharpe_ratio_momentum_strategy.md` |
| 10 | `.scratch/.../KIMI_VS_MAIN_COMPARISON_2026_05_02.md` |
| 10 | `.scratch/.../kimi_review_gear_integration_2026_05_04.md` |
| 10 | `.scratch/.../kimi_swarm_2026_05_02_v3/HEDGE_FUND_AUDIT_REPORT_2026_05_02.md` |
| 10 | `swarm_runs/kimi_prediction_edge_audit_2026_05_03/quant_audit_sec03.md` |

The biggest file is a worktree duplicate; use the canonical path above for review.

## Existing Kimi doc audit — five mismatches, one correction

`research/NB98_KIMI_DOCS_2026-12-01.md` already records:

1. `docs/kimi_audit/kimi_quant_audit.md` claims static thresholds **72/78/85**; no such numeric thresholds exist in code. The live config uses win-rate warnings 0.70/0.65 and drawdown -0.10/-0.15.
2. The same doc claims every signal publishes TP1/TP2/TP3; only a subset of strategies implement multi-TP. Most output a single TP.
3. `docs/plans/2026-03-02-signal-consensus-engine-plan.md` says `EnsembleStacker` uses a random split; the actual ranker uses temporal splits, but the claim that **no** random split exists is false: `KIMI_RISEOFTHECLAW/ml_signal_ranker.py:424` uses a random/stratified `train_test_split` for SHAP/permutation analysis.
4. `docs/kimi_audit/FRAMEWORK_ACTION_ITEMS.md` claims a 0-100 scorecard with 72/78/85; no scorecard exists.
5. Data source/frequency/universe/costs are not explicit in the audit doc; frequency is mentioned but cost tables are absent.

The correction matters: the random split is **diagnostic-only** (SHAP/permutation), not the model CV path. It is still a documentation mismatch and a potential selection leak if SHAP importance drives feature choices.

## Code scan

```
python files scanned     6,491
shift(-1)                  188
pct_change               1,075
bfill/backfill             892
np.std without ddof        734
sqrt(252)                  507
sqrt(365)                  112
sqrt(8760)                  34
fit_transform               73
accuracy_score              47
std(ddof=0)                 43
TimeSeriesSplit             25
center=True                 17
shuffle=True                16
train_test_split             8
roc_auc_score(...predict)     2
```

### High-confidence findings

**1. Scaler fitted before CV — real leakage**

`copy_trader_intel/symbol_analysis_btc.py:640`

```python
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X_np)
cv_scores = cross_val_score(rf, X_scaled, y_np, cv=...)
```

The scaler sees every row, including each fold's test rows. Use a `Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(...))])` so scaling is fitted inside each fold.

**2. Random split in a label-shuffle diagnostic**

`predictability_atlas/labels.py:495,512`

```python
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.3, random_state=42, stratify=y)
```

This is a shuffle-null diagnostic, not the main model, but a random split on time-series rows is the wrong null construction. Use a chronological split or block permutation, and say so in the artifact.

**3. Random/stratified split for SHAP**

`KIMI_RISEOFTHECLAW/ml_signal_ranker.py:423-425`

```python
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y if wins >= 5 else None)
model.fit(X, y, sample_weight=sample_weights)  # final model trained on ALL data
```

The model CV uses `TimeSeriesSplit`, so this is not the validation split. But the doc that says “never random split” is wrong, and SHAP/permutation importances computed on a random holdout are not a time-ordered explanation. Either label it diagnostic-only or use the temporal holdout.

**4. Drift scaler fitted on combined history + current**

`model_health_agent.py:659`

```python
all_data = np.vstack([historical_features, current_features])
all_data_scaled = self.scaler.fit_transform(all_data)
```

This is drift detection, not model training, but the scaling statistics include the current window. Fit on historical data and transform current separately, or use a robust univariate statistic.

**5. Correct patterns worth preserving**

- `ml_crypto_predictor/researchers/sequence_researcher.py:269` uses `train_test_split(..., shuffle=False)` and fits the scaler on train only. This is the pattern to copy.
- `ml_ranker_fixed.py:225` uses a chronological 80/20 split and fits the scaler on train only.
- The `roc_auc_score(..., predict(...))` pattern appears only in documentation/tools, not in production model scoring.

### Math-unit risks

- **507 `sqrt(252)` sites**, **112 `sqrt(365)`**, **34 `sqrt(8760)`**. `sqrt(252)` is only correct for daily equity bars; crypto 24/7 hourly needs `sqrt(8760)`, and FX/metals calendars differ. Treat every site as a unit test, not a global find/replace.
- **734 `np.std` without `ddof=1`**. NumPy defaults to population std; for a Sharpe on a small sample this biases the denominator. It is negligible at large N but must be declared, not accidental.
- **188 `shift(-1)`** sites. Many are legitimate labels; each needs an assertion that the feature matrix ends at `t` and the target starts at `t+1`. A `shift(-1)` in a feature column is a leak; in a target column it is correct.

## Required fixes

1. Add a pipeline/scaler test: no `fit_transform` before the split; use `Pipeline` in CV.
2. Replace random splits in time-series diagnostics with `TimeSeriesSplit` or block permutation.
3. Reconcile the Kimi docs with code: thresholds, TP structure, scorecard, data source, costs, and the random-split correction.
4. Add an annualization unit test per asset class/frequency: 252 daily equity, 365 crypto daily, 8760 hourly crypto.
5. Add `ddof=1` where a sample standard deviation is intended, and record it in the metric definition.
6. Require a trial ledger and DSR/White Reality Check for any Kimi strategy claim; a high win rate is not an edge.

## Tooling

- `tools/kimi_docs_audit.py` — inventory and risk flags for every Kimi `.md`.
- `tools/quant_code_scan.py` — regex triage for leakage/math patterns with file:line examples.
- `reports/kimi_docs_audit.csv` — generated inventory (run on gx10; copy into the repo if publishing).

No production file was changed by this audit.
