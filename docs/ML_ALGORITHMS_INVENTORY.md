# ML Algorithms Inventory — every model tried in the eltonaguiar research repos

**Purpose.** One place that answers "what machine-learning algorithms were actually tried, with what
hyperparameters, against what target, and what happened" — with an exact `repo@branch:path` for each so a
reviewer can open the file and check the claim.

**Verification method.** Every entry below was read out of the source on disk at the commit listed in §2.
Nothing here is inferred from a README. Where a model exists in code but no run artifact was found, it is
labelled `UNRUN` rather than given a made-up score. Where a number appears, it was read from a committed
JSON artifact and the artifact is named.

**Headline.** 11 implementation sites, 7 distinct algorithms, 3 distinct target definitions, 0 survivors.
`ml_edge_search` ran 60 configurations (4 models × 5 horizons × 3 cost tiers) and **0/60** cleared
`hit_rate > 0.55 AND return > buy-and-hold AND Sharpe > 1`. The single ML model that reached a sealed live
comparison (`gbm`, BTCUSDT 4h) scored 51.31% hit rate — 1.3 points above a coin flip, **1.9 points below the
52–53% unconditional up-rate of the same bars**, and 3.7 points under the gate — while losing 41.5 points of
return to buy-and-hold at 25bp.

---

## 1. Scope — what counts as "tried"

| included | excluded |
|---|---|
| Any fitted estimator instantiated in code (sklearn or hand-rolled) | Champion rules C1–C7 (§8) — these are baselines, not ML |
| Learned weight selection over signal sources (gx10 `ensemble.py`) | Candlestick pattern tests — those are hypothesis tests, not models (`docs/METHODOLOGY.md`) |
| Both classification and regression targets | LLM usage — the LLM is the explainer, never the predictor (`docs/ML_VS_AI.md`) |

---

## 2. Repository / branch / commit / path table

All five repos are on `main`. Working trees are clean of source edits; `edge-ml-research` carries four
untracked result CSVs (`SPY/QQQ/EURUSD=X/GC=F_daily.csv`) and `antigravity_review_Nov192026` carries untracked
working directories from earlier sessions — neither affects the code cited here. Nothing was pushed.

| # | repo | branch | commit | files cited in this doc |
|---|---|---|---|---|
| R1 | `github.com/eltonaguiar/edge-ml-research` | `main` | `34e056b` | `shared/harness.py`, `champions_alpha.py`, `docs/PLAN.md`, `docs/METHODOLOGY.md`, `docs/PREDICTION_PROTOCOL.md`, `docs/ML_VS_AI.md`, `docs/CONSOLIDATED_NULL_FINDING_2026-11-29.md`, `results/champions_alpha.json`, `results/live/smoke_picks.jsonl` |
| R2 | `github.com/eltonaguiar/edge-ml-research_gx10` | `main` | `0618488` | `shared/ensemble.py`, `shared/harness.py`, `shared/benchmarks.py`, `shared/improve.py`, `scripts/run_real.py`, `docs/real_weights.md`, `docs/deoverlap.md`, `docs/self_improvement.md`, `requirements.txt` |
| R3 | `github.com/eltonaguiar/antigravity_review_Nov192026` | `main` | `2fa157e` | this document (`docs/ML_ALGORITHMS_INVENTORY.md`) |
| R4 | `github.com/eltonaguiar/STOCKSUNIFY2` | `main` | `60180fb` | `STOCK_ALGORITHMS.md`, `STOCK_ALGORITHM_SUMMARY.md` (prose only — no model code) |
| R5 | `github.com/eltonaguiar/CLAWSOFDOOM` | `main` | `bc9f8a0` | `systems/claws_engine.py` — verified **no** ML code (§9) |

**Not in any repo (local working copies, unpushed):**

| # | local path | what it is | sha256 (first 16) |
|---|---|---|---|
| L1 | `C:/Users/zerou/ml_predict.py` | 394-line predictor: RF/LogReg classifiers, RF/Ridge regressors, 4 tickers | `c6e7cadf62d3a8b2` |
| L2 | `C:/Users/zerou/ml_edge_search.py` | 360-line systematic search: 4 models × 5 horizons × 3 cost tiers | `b22d1fdb292b4942` |
| L3 | `C:/Users/zerou/ml_edge_results.json` | 60-row result grid produced by L2 (dataset `btcusdt_4h` only) | — |
| L4 | `C:/Users/zerou/ml_predict_results.json` | 4-row result set produced by L1 (`rf`, `classify`, h=1) | — |

Both L1 and L2 are candidates for promotion into R1; neither is committed there yet, and neither is
referenced by any R1 document. Treat their results as **pre-registration-free exploratory work**: the
search grid in L2 was not declared before the run, so its 60 cells carry no multiplicity correction.

---

## 3. Target definitions — three, not one

The repos do not share a single label. This matters because comparisons across files are not like-for-like.

| target id | definition | used by | classes |
|---|---|---|---|
| **T1 — bucketed 1-bar direction** | `fut = close[t+h]/close[t] − 1`; `y = 1 if fut > +0.001 else 0` | R1 `shared/harness.py:140-160` | binary; the "flat" bucket `(−0.001, +0.001)` is **silently folded into class 0 (DOWN)** |
| **T2 — sign of forward return** | `target_dir = 1 if close[t+h]/close[t] − 1 > 0 else 0` | L1 `ml_predict.py:114-118`, L2 `ml_edge_search.py:174-179` | binary; strict `> 0`, so exactly-flat bars become 0 |
| **T3 — raw forward return** | `target_ret = close[t+h]/close[t] − 1` | L1 regression path `ml_predict.py:117`, `walk_forward_regress` | continuous, scored by MSE + sign accuracy |

Consequences worth stating plainly:

- **T1 collapses 3 buckets into 2.** `np.where(yraw > hi, 1, np.where(yraw < lo, 0, 0))` maps flat to DOWN.
  The model is therefore trained to call every quiet bar a decline, and a DOWN call earns a "hit" in
  `score_log` while the strategy takes no position. Hit rate is measured on calls the strategy never trades.
- **T3 is defined but never scored on a saved artifact.** Both regressors were written and never run to a
  committed JSON (§6.9, §6.10) — which is consistent with `docs/PLAN.md:60-62`: "on daily returns the
  signal-to-noise ratio is so low that a regression predicts the mean and nothing else."

---

## 4. Feature sets (measured, not estimated)

| file | count | columns |
|---|---:|---|
| R1 `shared/harness.py:79-108` | 13 | `ret1, ret3, vol20, sma20_d, sma50_d, ema200_d, rsi14, macd, macd_sig, bb_pos, donchian, atr_pct, agree` |
| L2 `ml_edge_search.py:62-112` | 24 | the 13 above plus `ret5, ret10, vol60, sma200_d, ema12_d, ema26_d, rsi2, mom5, mom20, vol_chg, vol_ma20` |
| L1 `ml_predict.py:54-61` | 13 | `ret_1, ret_3, ret_5, ret_10, vol_5, vol_20, rsi_14, macd, macd_signal, macd_hist, bb_pos, vol_chg, dow` |

All three build strictly causal features (`pct_change`, `rolling`, `ewm` only) — the look-ahead risk in these
files is in the **split**, not the features (§5). `agree` is a hand-built 0–6 count of indicators pointing up;
it is the only feature that encodes the "indicator agreement" layering hypothesis, and no dossier below shows
it carrying the result.

---

## 5. Validation machinery — four different contracts, only one of them strict

| harness | purge | embargo | seal | where |
|---|---|---|---|---|
| **R1 `shared/harness.py`** | yes — `train_i = idx[k−window : k−horizon]` | no explicit embargo | yes — SHA-256 hash chain before scoring (`Pick.seal`) | R1 |
| **R2 `shared/harness.py` + `shared/guard.py`** | yes, by calendar date | yes — `purge_days` | yes, with `verify_chain()` and a `LookaheadError` guard | R2 |
| **L1 `ml_predict.py`** | **no** — expanding train window is cut at the block boundary with no `−horizon` offset | no | no | L1 |
| **L2 `ml_edge_search.py`** | yes — same `k−horizon` cut as R1 | no | no | L2 |

`ml_predict.py` is the weakest of the four: at `horizon > 1` the last training labels overlap the first test
bars, so its accuracy figures are mildly optimistic. Its `live_predict()` also refits on **all** data including
the test period — correct for a live forecast, but the confidence printed beside the backtest invites the
reader to treat an in-sample fit as a live result.

---

## 6. Algorithm dossiers

Format per dossier: estimator, library, exact hyperparameters, `repo@branch:path:lines`, target, result.
Hit rate is the fraction of calls whose sign matched; the gate is `hit > 0.55 AND return > B&H AND Sharpe > 1`.

### 6.1 GradientBoostingClassifier — sealed harness (the only model with a live-comparable result)

| field | value |
|---|---|
| estimator | `sklearn.ensemble.GradientBoostingClassifier` |
| hyperparameters | `n_estimators=120, max_depth=3, learning_rate=0.05, subsample=0.8, random_state=0` |
| code | `edge-ml-research@main:shared/harness.py:114-118` (`_make_model("gbm")`), driven by `walk_forward(...)` at `:130-199` |
| window | `train_window=500`, `label_buckets=(-0.001, +0.001)`, purge = last `horizon` rows of each training window |
| target | **T1**, 1 bar (4h) |
| data | BTCUSDT 4h, 2024-01-28 → 2024-05-15, 649 sealed picks |
| result | **hit 51.31%** (vs 50% coin, 55% gate); long/flat **+46.96% gross**, **+5.39% @25bp**, **−24.48% @50bp**; Sharpe 0.753 (C1 buy-and-hold 2.749); max DD 13.67%; 133 trades; Newey-West alpha +13.44%/yr at **t = 0.27** |
| verdict | **FAIL.** Beats a coin by 1.3pt, loses 41.5pt of net return to buy-and-hold at 25bp, and dies at 50bp. Sub-period alpha `[+32.4, +18.0, −26.6]`%/yr — the sign flips in the last third. |

Artifacts: `results/live/smoke_picks.jsonl` (649 chained entries), `results/champions_alpha.json`
(`strategies.ML_gbm_longflat`, `meta.ml_hit_rate = 0.5131`), produced by `champions_alpha.py` which also
re-verifies the hit rate against the bars at `:292-300`.

The sealed picks carry real evidence of intent: `model_version: "gbm-h1"`, per-pick
`feature_snapshot_hash`, and `prev_entry_hash` chaining from `"genesis"`. That is the only place in either
repo where a prediction provably predates its outcome.

### 6.2 GradientBoostingClassifier — edge-search variant

| field | value |
|---|---|
| hyperparameters | `n_estimators=100, max_depth=3, learning_rate=0.05, subsample=0.8, random_state=42` (unscaled) |
| code | `ml_edge_search.py:132-136` (`make_model("gbm")`) — **local, unpushed** |
| target | **T2**, horizons `{1, 3, 5, 10, 20}` bars |
| result | 15 configs (5 horizons × 3 cost tiers); best hit **53.91%** @h1/0bp; mean hit 51.11%; best return +31.72% @h20 (Sharpe 3.00, B&H +0.80%) |
| verdict | **FAIL** — 0/15. Highest hit rate of any model in the grid, still 1.1pt under the gate. |

### 6.3 RidgeClassifier — sealed harness

| field | value |
|---|---|
| estimator | `sklearn.linear_model.RidgeClassifier` |
| hyperparameters | `alpha=1.0`, **no scaler** |
| code | `edge-ml-research@main:shared/harness.py:119-121` |
| target | **T1** |
| result | **UNRUN.** Selectable via `model="ridge"` but the committed smoke log contains only `gbm-h1` entries; no ridge artifact exists. No scaling in front of a ridge fit on raw ATR-relative and return-scale features is a second reason not to trust it if it is ever run. |

### 6.4 RidgeClassifier — edge-search variant

| field | value |
|---|---|
| hyperparameters | `Pipeline([StandardScaler(), RidgeClassifier(alpha=1.0, random_state=42)])` |
| code | `ml_edge_search.py:146-150` |
| target | **T2**, horizons `{1,3,5,10,20}` |
| result | best hit **52.15%** (lowest of the four models); mean hit 51.32%; best return **+42.24%** @h20 (Sharpe 3.41 — highest in the grid), B&H +0.80% |
| verdict | **FAIL** — 0/15. Instructive split: the best *return* of the 60 cells comes from the model with the worst *hit rate*, i.e. the return is coming from position clustering in a trending window, not from directional skill. |
| quirk | `RidgeClassifier` has no `predict_proba`, so `proba = float(pred)` (`:185-188`) — confidence collapses to hard 0/1, which silently disables any `min_conf` filter. |

### 6.5 RandomForestClassifier — ml_predict (4 asset classes)

| field | value |
|---|---|
| estimator | `sklearn.ensemble.RandomForestClassifier` |
| hyperparameters | `n_estimators=200, max_depth=6, class_weight="balanced", random_state=42` |
| code | `ml_predict.py:42-47` (`MODELS["rf"]`), driven by `walk_forward_classify` `:125-163` |
| target | **T2**, h=1 day |
| result | see table; `ml_predict_results.json`, 2018-01 → 2026-11 |

| ticker | class | bars | accuracy | strategy ret | buy & hold | Sharpe | max DD | entries | win rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SPY | equity ETF | 2,218 | 51.13% | **+65.48%** | +190.32% | 0.758 | −14.28% | 520 | 55.8% |
| BTC-USD | crypto | 3,234 | 51.47% | **+96.37%** | +411.39% | 0.411 | −42.87% | 495 | 52.1% |
| EURUSD=X | forex | 2,299 | 51.85% | **+5.53%** | −11.71% | 0.212 | −6.23% | 460 | 48.7% |
| GC=F | gold futures | 2,195 | 50.34% | **+17.08%** | +170.74% | 0.226 | −34.19% | 490 | 54.3% |

| verdict | **FAIL 4/4.** Accuracy 50.3–51.9% across every class — indistinguishable from the unconditional up-rate. The one "win" (EURUSD) is cash preservation on a pair that fell 11.7%; a Sharpe of 0.21 is not an edge. |

### 6.6 RandomForestClassifier — edge-search variant

| field | value |
|---|---|
| hyperparameters | `n_estimators=200, max_depth=5, min_samples_leaf=10, n_jobs=1, random_state=42` |
| code | `ml_edge_search.py:137-140` |
| target | **T2** |
| result | best hit **53.63%** @h3/0bp; mean hit **50.42%** (lowest mean of all four — below a coin); best return +18.33% @h20 (Sharpe 2.59) |
| verdict | **FAIL** — 0/15. The shallower trees plus `min_samples_leaf=10` did not help; this is the only model whose *average* cell is worse than random. |

### 6.7 LogisticRegression — edge-search variant

| field | value |
|---|---|
| estimator | `sklearn.linear_model.LogisticRegression` |
| hyperparameters | `Pipeline([StandardScaler(), LogisticRegression(max_iter=1000, C=1.0, random_state=42)])` |
| code | `ml_edge_search.py:141-145` |
| target | **T2** |
| result | best hit **53.52%** @h1/0bp; mean hit **51.80%** (best mean in the grid); best return +30.53% @h20 (Sharpe 3.09); 0/15 pass |
| verdict | **FAIL**, but the most stable of the four: highest mean hit rate and a well-conditioned fit (scaled). Consistent with the prior in `docs/ML_VS_AI.md` that a regularised linear model is the right instrument for 10²-parameter problems. |

### 6.8 LogisticRegression — ml_predict variant

| field | value |
|---|---|
| hyperparameters | `max_iter=2000, class_weight="balanced", random_state=42`, **no scaler** |
| code | `ml_predict.py:45-46` (`MODELS["logreg"]`) |
| target | **T2** |
| result | **UNRUN.** `ml_predict_results.json` holds only `rf`/`classify` rows. No saved artifact. |

### 6.9 RandomForestRegressor — ml_predict

| field | value |
|---|---|
| hyperparameters | `n_estimators=200, max_depth=6, random_state=42` |
| code | `ml_predict.py:49-50` (`REGRESSORS["rf_reg"]`), `walk_forward_regress` `:166-199` |
| target | **T3** (raw forward return), scored by MSE + sign accuracy |
| result | **UNRUN.** Reachable only via `--task regress`; no artifact on disk. |

### 6.10 Ridge regressor — ml_predict

| field | value |
|---|---|
| hyperparameters | `Ridge(random_state=42)` → `alpha=1.0` default, no scaler |
| code | `ml_predict.py:51` (`REGRESSORS["ridge"]`) |
| target | **T3** |
| result | **UNRUN.** Same path as 6.9. Unscaled ridge on raw MACD-in-dollars features would be dominated by scale. |

### 6.11 Grid-search weight learner — gx10 ensemble (not sklearn)

| field | value |
|---|---|
| estimator | hand-rolled simplex grid search over signal-source weights; **not** a sklearn model |
| hyperparameters | `step=0.05` → **231 weight configs** over 3 sources (`momentum`, `rsi2_reversal`, `candlestick_fade`); objective `net Sharpe`; `n_folds=5`, `purge_days=8` calendar, `cost_bps=10`, `oos_start_frac=0.5` |
| code | `edge-ml-research_gx10@main:shared/ensemble.py` — `fit_weights:333-371`, `walk_forward_learned_weights:416-501`, `best_in_sample_holdout:565-599` (overfit control), `cscv_pbo:601-663` |
| target | forward return over `(t, t+h]`, `h=5` bars, non-overlapping per symbol |
| data | 79 symbols / 20,627 pooled rows, 2022-01-19 → 2026-11-14; OOS 10,313 rows across 567 dates |
| result | equal weights 2.289 bp/row, Sharpe 0.066, hit 0.509 · inverse-vol 3.288, 0.100, 0.510 · **learned 7.931, 0.160, 0.513**; delta vs equal **+5.6 bp**; DM **p = 0.103**; date-clustered 95% CI **[−5.16, +16.66] bp** (p 0.315); **PBO = 0.345** |
| verdict | **REJECTED / not proven.** `docs/real_weights.md:79` states it directly: learned weights improve the OOS point estimate but DM and the CI do not clear the gate. Folds 1–4 all select `(0.000, 0.000, 1.000)` — the "learned" solution is "turn off two of three signals", and the 60/40 holdout control picks `(0.000, 0.700, 0.300)` instead, so the winner is not stable. |

Supporting statistics — `diebold_mariano:49`, `paired_bootstrap_ci:90`, `additive_drawdown:206` — are also
hand-rolled. `shared/improve.py` wraps them into a 4-gate promotion test (`PASS_MIN_N=200`, DM p<0.05,
bootstrap CI excluding zero, no MDD regression); no model version cleared it.

For completeness: `scripts/run_real.py:194` defines `momentum_model` (SMA20-vs-SMA50 direction with `|z_20|`
scaled confidence). It is a **rule**, not ML, but it is the default `model_fn` the gx10 sealed harness is
exercised with — the harness is model-agnostic by design (`shared/harness.py:88`).

---

## 7. Summary matrix

| # | algorithm | repo@branch:path | target | best hit | gate |
|---:|---|---|---|---:|---|
| 1 | GradientBoostingClassifier (120 trees) | `edge-ml-research@main:shared/harness.py:114-118` | T1 / 4h | 51.31% | FAIL |
| 2 | GradientBoostingClassifier (100 trees) | `ml_edge_search.py:132-136` (local) | T2 | 53.91% | 0/15 |
| 3 | RidgeClassifier (sealed harness) | `edge-ml-research@main:shared/harness.py:119-121` | T1 / 4h | — | UNRUN |
| 4 | RidgeClassifier + StandardScaler | `ml_edge_search.py:146-150` (local) | T2 | 52.15% | 0/15 |
| 5 | RandomForestClassifier (200/6, balanced) | `ml_predict.py:42-47` (local) | T2 / 1d | 51.85% | FAIL 4/4 |
| 6 | RandomForestClassifier (200/5, leaf 10) | `ml_edge_search.py:137-140` (local) | T2 | 53.63% | 0/15 |
| 7 | LogisticRegression (C=1.0, scaled) | `ml_edge_search.py:141-145` (local) | T2 | 53.52% | 0/15 |
| 8 | LogisticRegression (C=1.0, unscaled) | `ml_predict.py:45-46` (local) | T2 / 1d | — | UNRUN |
| 9 | RandomForestRegressor | `ml_predict.py:49-50` (local) | T3 | — | UNRUN |
| 10 | Ridge regressor | `ml_predict.py:51` (local) | T3 | — | UNRUN |
| 11 | Simplex grid weight learner | `edge-ml-research_gx10@main:shared/ensemble.py:416-501` | fwd 5-bar | 51.30% | REJECTED (DM p=0.10, PBO 0.345) |

**Distinct algorithms: 7** (GradientBoosting, RidgeClassifier, RandomForestClassifier, LogisticRegression,
RandomForestRegressor, Ridge regressor, grid-search weight learner). **Implementation sites: 11.**
**Passing the edge gate: 0.**

`ml_edge_search` total: 60 configurations, 0 pass — matching the reported NULL finding exactly
(`ml_edge_results.json`, `len == 60`, models `{gbm:15, rf:15, logreg:15, ridge:15}`).

---

## 8. Champion baselines C1–C7 (non-ML) — measured on the same window

These are not ML, but every ML claim in §6.1 is a claim *against these*, so the numbers belong here.
Source: `results/champions_alpha.json` (BTCUSDT 4h, 649 bars, 2024-01-28 → 2024-05-15, costs 25/50bp
round trip, Newey-West alpha with 3 lags, r_f = 0).

| id | strategy | gross | net @25bp | net @50bp | Sharpe | max DD | trades | β | α@25bp (ann) | t_NW |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C1 | buy & hold | +47.27% | +46.90% | +46.54% | 2.749 | 22.45% | 1 | 0.99 | +109.97% | 1.04 |
| C2 | DCA (weekly) | +6.00% | +5.74% | +5.47% | 2.749 | 11.30% | 24 | 0.99 | +109.97% | 1.04 |
| C3 | SMA200 momentum | +37.31% | +33.25% | +29.29% | 2.422 | 15.66% | 12 | 0.35 | +96.91% | 0.98 |
| C4 | RSI(2) reversion | +15.27% | −2.80% | −18.07% | −0.013 | 21.72% | 68 | 0.22 | −6.14% | −0.09 |
| C5 | Bollinger reversion | +0.11% | −2.60% | −5.24% | −0.214 | 13.63% | 11 | 0.43 | −16.24% | −0.49 |
| C6 | SMA50/200 cross | +39.82% | +39.12% | +38.42% | 2.773 | 17.87% | 2 | 0.44 | +110.41% | 1.06 |
| C7 | risk-managed + ATR stop | −0.09% | −3.05% | −5.93% | −6.009 | 3.29% | 12 | −0.01 | −10.74% | −1.91 |
| — | **ML gbm long/flat** | +46.96% | **+5.39%** | **−24.48%** | 0.753 | 13.67% | 133 | 0.30 | +13.44% | **0.27** |

Read the last two rows together: the ML model's *gross* return nearly matches buy-and-hold (46.96 vs 47.27),
and **133 trades destroy 41.6 points of it**. That is the whole finding in one table — the model's raw signal
is not wrong, it is too expensive to act on. Note also that no champion's alpha is significant at t > 2
either; C1/C6/C2 have the highest alpha and the highest t, which is just betas near 1 in a rising market.

---

## 9. What is NOT in the codebase (evidence of absence)

Searched all four repos plus both local scripts for `sklearn`, `torch`, `tensorflow`, `keras`, `xgboost`,
`lightgbm`, `catboost`, and each estimator class name:

| algorithm family | present? | evidence |
|---|---|---|
| XGBoost / LightGBM / CatBoost | **no** | zero matches in any `.py` or `requirements.txt` |
| Neural nets (PyTorch / TF / Keras), LSTM, transformers | **no** | zero matches; R2 `requirements.txt` is `pandas>=2.0, numpy>=1.24, pytest>=7.0` only |
| SVM (`SVC`), `KMeans`, `MLPClassifier`, `DecisionTree`, `ExtraTrees`, `AdaBoost` | **no** | zero matches |
| sklearn in `edge-ml-research_gx10` | **no** | grep returns nothing; the gx10 harness is model-agnostic (`model_fn` injection) and its only models are hand-written numpy statistics |
| `CLAWSOFDOOM` (R5) | **no ML** | `systems/claws_engine.py` is a REST-fetching pick generator with failover; grep for `sklearn|GradientBoost|RandomForest|Logistic|XGBoost` across the repo returns zero files |
| `STOCKSUNIFY2` (R4) | **prose only** | `STOCK_ALGORITHMS.md:98-104` and `STOCK_ALGORITHM_SUMMARY.md:50` *describe* an "ML Ensemble (Random Forest, Gradient Boosting, XGBoost / Neural Networks)" category as background for a comparison page. No estimator, no data, no run. Do not cite R4 as having tried these. |

So the tried-and-measured set is exactly the six sklearn estimators plus the gx10 weight learner — and the
whole programme ran on a tree ensemble, three linear models, and a 231-point grid search. Everything the
design docs *aspire* to (LightGBM, per-class pooling, LLM-in-the-loop) is either unbuilt or is `docs/PLAN.md`
intent rather than code.

---

## 10. Why the null is the result — six measured causes

1. **Hit rate sits at or below the unconditional up-rate.** Measured on the very data used: BTCUSDT 4h rose
   in **52.12%** of bars over the full 1,554-bar series and **53.21%** of the 654 bars in the champions
   window. So the gbm's 51.31% is not merely 1.3 points above a coin — it is **1.9 points *below* the
   "always predict up" base rate in the same window**. A model that signals 51% while the base rate is 53%
   has negative directional information relative to doing nothing but holding. The other estimators' best
   cells (52.2–53.9%) are likewise inside the base-rate band, and `rf`'s 47.61% on its best-return cell is
   well below it.
2. **Cost is the executioner, not the signal.** gbm: +46.96 gross → +5.39 at 25bp → −24.48 at 50bp, with 133
   trades. The signal must be worth ~35bp per trade to survive 25bp and it is worth ~0. The same pattern
   appears in `docs/CONSOLIDATED_NULL_FINDING_2026-11-29.md` for the pattern study: "the reversal is
   real-looking and 20–45bp — and the spread is 25–50bp."
3. **Selection optimism in the 60-cell grid.** The 60 cells were run at **0 / 2.5 / 5 bp**, not the house 25bp
   (`ml_edge_search.py:305` `cost_tiers = [0, 2.5, 5]`, divided by 10,000 at `:313`). So even the "best"
   cells in §6.2–6.7 are quoted under a cost assumption the programme's own gate rejects. Applying 25bp to
   15–45 trades per year would erase the +31% and +42% figures.
4. **`hit_rate` in `ml_edge_search` credits calls the strategy never trades.** `:210-211` counts
   `pred == 0 and actual < 0` as a hit, while `:198` sets `trade = 1 if pred == 1 else 0`. A DOWN call earns
   hit-rate credit and zero P&L. A ~51% hit rate with a long-only book means the informative half of the
   calls is unmonetised — and the bearish half still costs nothing to be wrong about.
5. **Sharpes above 1 in the grid are an overlap artefact.** Every top-return cell sits at h=20 with `n_picks
   = 481` and 156–233 "trades" (`ridge` +42.24%/Sharpe 3.41/hit 50.31%/156 trades; `gbm` +31.72%/3.00/50.31%/
   230; `logreg` +30.53%/3.09/50.52%/177; `rf` +18.33%/2.59/47.61%/233). Consecutive 20-bar forward returns
   overlap by 19 bars, so per-bar returns are ~20× duplicated and `mean/std × sqrt(252)`
   (`ml_edge_search.py:218-221`) overstates the annualised ratio by roughly √20 ≈ 4.5×. Deflate those four
   Sharpes by that factor and they land at 0.57–0.76 — the same neighbourhood as the honest gbm Sharpe of
   0.753. **The `Sharpe > 1` arm of the gate was therefore passing cells that are not tradable, which means
   the true failure is worse than 0/60, not better.** Note also that all four best cells have hit rates at or
   *below* 50%, i.e. they made money while being wrong more often than right — the signature of drift capture
   plus overlap, not prediction.
6. **Fold instability.** gbm sub-period alpha `[+32.4, +18.0, −26.6]`%/yr; gx10 learned weights flip from
   `(0.05, 0, 0.95)` to `(0, 0, 1)` across folds and to `(0, 0.70, 0.30)` on holdout. A model whose sign
   depends on which third of the window you look at is measuring regime, not predictability.

Two further defects that would matter if anyone tried to rescue these numbers:

- **Horizon-map key mismatch.** `ml_edge_search.py:294-301` keys horizons on `"BTC-USD_4h"`, but the on-disk
  dataset stem is `btcusdt_4h`, so BTC 4h silently fell through to `default_h = [1, 3, 5, 10, 20]` — a daily
  ladder applied to 4h bars. The intended `[1, 3, 6, 12, 24]` never ran.
- **Buy-and-hold baseline is computed from bar 500**, not from the start of the series
  (`ml_edge_search.py:234` `bh = c.iloc[-1] / c.iloc[train_window] - 1`), while `ml_predict` computes it from
  bar 0 (`:220`). Two files, two different B&H definitions, both called "buy_hold_ret".

---

## 11. Reproduction

```bash
# R1 sealed walk-forward + champion comparison (BTCUSDT 4h, 649 picks)
cd C:/Users/zerou/edgeml_repo
python3 champions_alpha.py            # rewrites results/champions_alpha.json

# R2 learned-weight experiment (79 symbols, local 5y cache needed)
cd C:/Users/zerou/edgeml_gx10_repo
python3 -m pytest -q                  # offline gates: DM, bootstrap, PBO
python3 scripts/run_self_improve.py   # regenerates docs/real_weights.md

# L1 / L2 (unpushed; L2 needs the CSVs under edgeml_repo/results/)
python3 C:/Users/zerou/ml_predict.py --all --horizon 1 --model rf --task classify
python3 C:/Users/zerou/ml_edge_search.py   # writes C:/Users/zerou/ml_edge_results.json
```

PowerShell 5.1 equivalent (no `&&`): `cd C:/Users/zerou/edgeml_repo; python champions_alpha.py`.

---

## 12. Provenance and caveats a reviewer should hold

- **Committed vs local.** Entries 1, 3, 11 are in git. Entries 2, 4, 5, 6, 7, 8, 9, 10 are in two untracked
  local files. The 60-cell grid that produced the reported NULL is therefore **not reproducible from a
  clone** — that is a finding about the record, not about the models.
- **Every committed ML number traces to one artifact pair:** `results/live/smoke_picks.jsonl` (649 chained
  picks) and `results/champions_alpha.json`. If those two files are sound, §6.1 stands; if the chain is
  broken, every ML claim in R1 is void. **Checked 2026-11-30: all 649 entries recompute to their stored
  `entry_hash` and link to the previous entry — 0 broken**, using the `verify_chain` routine at
  `edge-ml-research@main:shared/diag_failure_analysis.py:49-60`.
- **No cross-validation, no seed sweep, no hyperparameter search.** Every hyperparameter above was chosen once
  and never varied — so the 60 cells are 60 *configurations of horizon and cost*, not 60 tuned models.
- **The design documents disagree with the code in one place worth knowing:** `docs/PLAN.md:59` says
  "GradientBoosting + Ridge, per class" and `docs/ML_VS_AI.md:106` says "GradientBoosting / Ridge, per asset
  class". The code (`shared/harness.py:114-122`) implements exactly those two and no others. The four extra
  estimators exist only in `ml_predict.py` / `ml_edge_search.py`, which no R1 document mentions.
- **A model that predicts better in-sample has demonstrated nothing** — `docs/ML_VS_AI.md:114-126` sets the
  Bonferroni bar for ~500 comparisons at t ≈ 3.9. The best ML t-statistic anywhere in this inventory is
  **0.27** (gbm alpha) and **0.103 p-value** (gx10 DM). Nothing is within an order of magnitude of the bar.
