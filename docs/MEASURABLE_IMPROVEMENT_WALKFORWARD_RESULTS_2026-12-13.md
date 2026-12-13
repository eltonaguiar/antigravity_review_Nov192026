# Measurable improvement results — purged walk-forward BTC/ETH short-horizon ML

Date: 2026-12-13. Branch: `kilo/measurable-improvement-20261213` (off `main` @ `5cc4435`).
Status: **research only, paper-only. No orders, no paper positions, no forward
registration.** This document records measured results, including a clean negative
on tradability. Forecast skill and profitability are reported separately throughout,
because conflating them is how the earlier 51% hit-rate model lost 41.5 points.

## TL;DR

1. The prior exploratory baseline (`docs/research/intraday-forecast-study/`, landed
   today on `main`) **reproduces exactly**: re-running `forecast.py --offline`
   changed only the two `csv_sha256` fields (CRLF checkout bytes); every numeric
   result is identical.
2. Its own "next falsifiable steps" and the landed plan in
   `docs/CONTINUAL_IMPROVEMENT_PER_ASSET_CLASS_AND_SHORT_HORIZON_PREDICTION_2026-12-13.md`
   were then executed: 11.2× more data (99,648 vs 8,928 bars/symbol), 5 expanding
   walk-forward folds with purge+embargo = horizon, non-overlapping decisions,
   5 model families + 3 baselines, cost tiers 11/20/25 bp round-trip.
3. **Prediction measurably improved.** Classifier AUC beats the prior Ridge model
   in **32/32** symbol×horizon cells; best cells are fold-stable (ETH 15m HGB fold
   AUCs 0.536–0.554). Two 15m cells clear the plan's AUC ≥ 0.53 bar.
4. **Profitability did not improve at all. 0/40 ML cells pass the pre-registered
   bar** (AUC ≥ 0.53 AND net@25bp > 0 pooled AND > 0 in ≥ 3/5 folds). Best gross
   edge at 5–60m horizons is +0.39 bp/decision — break-even requires a ≤0.39 bp
   round trip, i.e. the edge is ~28× below perp costs (11 bp) and ~64× below the
   house 25 bp tier. No forward test is registered from this experiment.

## Protocol (fixed before the run, in the script docstring)

- Data: Binance spot 5m klines, BTCUSDT + ETHUSDT, 2026-01-01 → 2026-12-13 (excl.),
  99,648 consecutive validated bars each. Cached as
  `walkforward_<SYM>_5m.csv` in this study directory (SHA-256 in
  `results_walkforward.json`: BTC `58a1a2f5…`, ETH `3db141ae…`).
- Horizons: 1/3/12/36 bars = 5m / 15m / 1h / 3h. Decisions stepped once per
  horizon, so labels never overlap (pooled OOS decisions: 59,725 @5m … 1,659 @3h
  per symbol).
- Validation: expanding-window walk-forward, 5 chronological folds (test blocks at
  decision-count fractions 0.40/0.52/0.64/0.76/0.88/1.00); training rows must end
  (target_time) at least H bars before test start — purge H + embargo H, per
  López de Prado (AFML ch.7; Quantt explainer read via BrowserOS neo 2026-12-13).
  Partition published here in advance-of-analysis form (script-fixed), per audit
  rule 15.
- Features (14, all causal — unit-tested): r1/r3/r12/r36/r72, vol12/vol36,
  volume_ratio, Cutler RSI14, EMA12–26 spread, Bollinger position, Donchian
  position, hour sin/cos. No funding/OI/order-flow (see Limitations).
- Models: baselines `always_up`, `momentum_r3`, `drift`; ML `ridge_reg`
  (StandardScaler+Ridge α=100, the prior study's model), `logreg` (C=1),
  `hgb` (sklearn HistGB), `lgbm`, `xgb`. 5 ML × 2 symbols × 4 horizons = **40 ML
  cells**; Bonferroni |t| crit = 3.227 (α=0.05/40, two-sided) on net@25bp.
- Costs: round-trip charge per decision (position ±1 held one horizon), tiers
  11 bp (perp-like) / 20 bp (spot) / 25 bp (house). Basis stated per audit rule 16:
  figures are **per decision, net tiers as labelled, Binance spot/perp venue class**.
- Code + tests: `walkforward_horizons.py`, `test_walkforward.py` (causality of
  features under truncation, decision non-overlap, purge/embargo gap — 3/3 pass).
  Full per-cell/per-fold results: `results_walkforward.json` (runtime 102.6 s).

## Results — best ML cell per symbol × horizon (pooled OOS, 5 folds)

| Pair | Hor | Best model | AUC | Hit | Base up | Hit−base | Gross bp/dec | Net@11 | Net@25 | Folds AUC range |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| BTCUSDT | 5m | logreg | 0.5219 | .516 | .493 | +2.3pp | +0.03 | −10.97 | −24.97 | .517–.528 |
| BTCUSDT | 15m | logreg | **0.5343** | .524 | .493 | +3.1pp | **+0.39** | −10.61 | −24.61 | .525–.542 |
| BTCUSDT | 60m | logreg | 0.5274 | .523 | .491 | +3.2pp | +0.09 | −10.91 | −24.91 | .516–.579 |
| BTCUSDT | 180m | xgb | 0.5239 | .506 | .501 | +0.5pp | −0.85 | −11.85 | −25.85 | .494–.552 |
| ETHUSDT | 5m | hgb | 0.5373 | .527 | .495 | +3.2pp | +0.12 | −10.88 | −24.88 | .533–.541 |
| ETHUSDT | 15m | hgb | **0.5459** | .532 | .494 | +3.8pp | +0.35 | −10.65 | −24.65 | .536–.554 |
| ETHUSDT | 60m | logreg | 0.5321 | .524 | .495 | +2.9pp | −0.03 | −11.03 | −25.03 | .523–.548 |
| ETHUSDT | 180m | xgb | 0.5454 | .541 | .507 | +3.4pp | +5.42 | −5.58 | −19.58 | .535–.566 |

Baselines (same decisions): `ridge_reg` AUC 0.484–0.513 (≤0.513 everywhere,
<0.50 in 6/8 cells — the prior study's null, now on 11× data); `momentum_r3`
AUC 0.465–0.484 — **anti-predictive at every horizon** (short-term reversal on
5m-stepped decisions; classifiers earn their AUC largely by fading r3);
`always_up` gross ≈ −2.5…0 bp (2026 sample drift ≈ 0). Hit-rate z vs base rate
reaches +15.7 (ETH 5m HGB, n=59,728) — far above the Bonferroni 3.227 — with the
caveat that stepped decisions remove label overlap but not regime clustering,
so treat z as an upper bound on significance, not an exact p-value.

Reading the table honestly:

- **AUC ≠ money.** BTC 180m XGB has the best BTC 3h AUC and *negative* gross:
  direction ranking without magnitude weighting. The 15m cells show the reverse
  lesson: real, fold-stable ranking skill (AUC clears 0.53, z ≫ crit) attached
  to +0.35–0.39 bp/decision of gross expectancy.
- **The fee bar is the finding.** Break-even round-trip = gross edge. At 5–60m
  that is ≤0.39 bp vs 11 bp perp / 20 bp spot / 25 bp house (28–64× gap). At 180m,
  ETH HGB gross is +7.43 bp (n=1,659, per-decision σ≈103 bp derived from its
  t-stat) — still below perp taker 11 bp, and proving even a maker-tier
  (RT≈4 bp) +3.4 bp edge at 80% power needs ≈7,100 stepped decisions ≈ 890 days.
  Not actionable; recorded as a watch cell only.
- This matches the independent experiment journal read via BrowserOS neo
  (`bartox12/perp-forecasting-research`, Dec 2026): H1 funding→8h negative,
  H2 order-flow "predictable, not tradable" (~20× below fees), H3 volatility
  predictable. Our OHLCV-only result lands in the same place with a larger gap.

## Per-asset-class state (current board, quoted with its timestamp)

From `findtorontoevents_antigravity/audit_dashboard/data/validation_gate_by_class.json`,
generated **2026-12-09T13:18:47Z**, ledger `reports/forward_observations.jsonl`
(482 rows), trials policy `estimate` (class trial estimates, so DSR-style bars are
approximate): **overall verdict `reject`**. By class: CRYPTO 461 rows → **`reject`**
(n_trials est. 49; PBO uncomputable — only 1 strategy with ≥30 obs); ETF 19 rows →
`insufficient_data`; COMMODITY 2 rows → `insufficient_data`. No other class has
forward-ledger rows yet.

Continual-improvement reading: the binding constraint per class is now
**forward-evidence accrual**, not backtest count. CRYPTO's single mature strategy
cannot produce a PBO; ETF/commodity cannot produce a verdict. This study therefore
registers **nothing** forward (0 pass-bar cells) — registering a known-below-fee
signal to manufacture rows would corrupt the very board used to judge improvement.
Per the landed plan's gate, a change counts as an improvement only if it moves a
class verdict board; the measurable movement here is in the backtest layer
(reproducible protocol + fold-stable forecast skill), with the forward board
explicitly unchanged and why.

## Next falsifiable steps (pre-register before running)

1. **Magnitude/volatility use, not direction entries** (bartox H3 pattern):
   pre-register one experiment where classifier confidence gates *size* on an
   existing gross-positive rule, or predicts realized vol for position sizing.
   Kill metric: gated net@25bp ≤ ungated net@25bp out-of-sample.
2. **ETH 180m watch cell**: revisit only on pooled multi-year data (2024–2026)
   under a maker-fill simulation (RT≈4 bp, adverse-selection haircut stated).
   Kill metric: pooled gross < 5 bp/decision or fold sign instability.
3. **Close the 5–60m taker-directional direction** for OHLCV features at any
   venue with RT ≥ 1 bp. Reopen only with order-book/funding features *and* a
   pre-registered fee model — the gap is 28–64×, not a tuning problem.
4. Per class: accrue forward rows only from pass-bar cells; report required_n
   (7.85·(σ/μ)²) beside every forward estimate.

## Sources and provenance

- Prior landed work on `main`: `docs/CONTINUAL_IMPROVEMENT_PER_ASSET_CLASS_AND_SHORT_HORIZON_PREDICTION_2026-12-13.md`
  (`5cc4435`), `docs/research/intraday-forecast-study/` (`0c70f2f`),
  `docs/ML_ALGORITHMS_INVENTORY.md` (0/60 ML cells passed its gate; GBM BTC 4h
  51.31% hit vs 52–53% base rate — consistent with the fee-bar finding here).
- BrowserOS neo research (2026-12-13): `bartox12/perp-forecasting-research`
  (H1–H3 experiment journal); Quantt "Purged Cross-Validation for Financial ML"
  (López de Prado AFML ch.7 purge/embargo definitions); Brave result pages for
  short-horizon predictability (AI-summary ranges in the landed plan doc are
  treated there — and here — as ceilings to beat with measurement, not evidence).
- This run: `walkforward_horizons.py` + `results_walkforward.json` in this
  directory; env python 3.14.10, sklearn 1.8.0, lightgbm 4.6.0, xgboost 3.2.0,
  numpy 2.5.5, pandas 3.1.2. Reproduce:
  `python -m unittest test_walkforward` then `python walkforward_horizons.py --offline`
  (uses cached `walkforward_<SYM>_5m.csv`; without `--offline` refetches and
  rewrites CSVs — compare SHA-256 in `results_walkforward.json` first).

## Limitations

Single venue (Binance spot) 5m bars; close-to-close theoretical decisions (no
latency/spread/fill modelling beyond the RT tiers); no funding, open interest,
or order-book features; 2026 regime only; spot bars used for both symbols'
direction tests; binomial z ignores regime clustering (upper-bound significance).
Zero cells pass, so no multiplicity-adjusted discovery is claimed either way —
the pass bar, not post-hoc selection, decides.

## Challenger battery v2 (executed same day, 2026-12-13)

Next-steps 1 and 2 above were pre-registered in `challengers_v2.py` (docstring,
fixed before the run) and executed against the now-verified per-class bars.
Both fail cleanly. Runtime 146.2 s; full numbers in `results_challengers_v2.json`.

**Verified baselines (the bars).** Two distinct ledger surfaces — do not mix:

| Surface (file, generated) | CRYPTO | EQUITY | ETF | FOREX | BOND | COMMODITY | FUTURES |
|---|---|---|---|---|---|---|---|
| Intrabar (`money_ready_verdict.json`, 2026-12-09T13:24:08Z) | PF 0.9772, n=3,952 | PF 1.1507, n=422 | PF 0.0796, n=75 | PF 0.6231, n=702 | PF 0.2925, n=43 | PF 1.0498, n=251 | PF 1.2623, n=100 |
| audit3 classes (`audit3_ledger.json`, 2026-12-09T12:40Z) | PF 0.8118, n=7,525 | PF 1.0418, n=972 | PF 0.9868, n=593 | PF 0.6758, n=217 | PF 0.6434, n=36 | PF 3.872, n=5 | — |

Intrabar `summary`: `money_ready=[]`, `watch=[]`, `n_classes=10` — 0/10
money-ready, exactly as Hermes relayed (their PF/n values drift slightly,
e.g. CRYPTO 1.028/n=3,990 vs file 0.9772/n=3,952: later snapshot; the file
values above are the bar). Gate board re-run 2026-12-13 on the current
482-row forward ledger: **identical to 2026-12-09** (overall REJECT; CRYPTO
H-119 n=439, DSR 0.5905 < 0.95, maxDD 0.5226 > 0.35, Sharpe 0.5221 < 1.0).
No class verdict has moved — the ledger has not grown. (KF-2026-012/013.)

**E1 — confidence-gated entries (top-quartile |p−0.5|, cost per taken decision).**
Pass bar: gated gross > ungated AND gated net@11bp > 0 pooled AND > 0 in ≥3/5 folds.

| Cell | Gated gross bp/dec | vs ungated | Gated net@11 | Folds net@11 > 0 | Pass |
|---|---:|---:|---:|---:|---|
| ETH 15m HGB | +0.71 | +0.35 | −10.29 | 0/5 | ✗ |
| BTC 15m LogReg | +1.09 | +0.39 | −9.91 | 0/5 | ✗ |
| ETH 5m HGB | +0.12 | +0.12 | −10.88 | 0/5 | ✗ |
| BTC 5m LogReg | +0.21 | +0.03 | −10.79 | 0/5 | ✗ |

Gating multiplies 15m gross ~2× but the top confidence decile still earns only
~1.2 bp/decision and decile means are non-monotonic — confidence carries almost
no usable ranking beyond the mean edge. KF-2026-010.

**E2 — ETH 180m pooled multi-year (2024–2026, 310,176 bars).**
Pass bar: gross > 11 bp/decision in both test years (train 2024→2025;
train 2024–25→2026; purge+embargo = 36 bars). CSV SHA-256
`4f18f270…cb9` in the results JSON; the 17 MB CSV is fetch-on-demand, not committed.

| Model | 2025 gross (AUC, n) | 2026 gross (AUC, n) | Pass |
|---|---|---|---|
| HGB | −2.10 bp (0.5076, 2,920) | +0.72 bp (0.5240, 2,767) | ✗ |
| XGB | −4.33 bp (0.4917, 2,920) | −0.03 bp (0.5269, 2,767) | ✗ |

The KF-2026-005 watch cell (+7.43 bp gross on 2026-pooled folds) does not
replicate cross-regime and would fail even at maker RT≈4 bp (net@4 ≤ −1.38 bp
in 3/4 model-years). **Watch closed.** KF-2026-011.

**Consequence for the plan above:** next-steps 1 and 2 are executed and closed
as directional-entry variants; step 3's closure (5–60m taker-directional OHLCV)
stands and now extends to 180m OHLCV at these features. Reopen conditions are
unchanged and specific: order-book/funding features *and* a pre-registered fee
model, or a pass-bar cell on either verified surface above. Still nothing
registered forward — there is still no cell that beats any verified bar.
