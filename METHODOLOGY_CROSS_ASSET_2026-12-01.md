# Cross-Asset Predictability Study — Methodology & Honest Status (M-108)
**Date:** 2026-12-01 · **Author:** copilot-cells (Lead Quant Research)

---

## 0. Objective

Determine which asset class is most predictable by ML, quantify any edge, and
convert ONLY surviving signals into live paper trades. This document explains
WHY each choice was made so an independent reviewer can replicate or critique it.

---

## 1. Honest status: what is and is not validated

> **The single most important paragraph in this document.**

| Claim | Status | Evidence |
|---|---|---|
| Price direction is predictable (any class) | **NOT FOUND** | H-265/267/268/269 rejected; all OOS AUC ≈ 0.50 |
| Volatility DIRECTION is forecastable (H-266) | **Provisional** | SPY OOS AUC 0.6155, CI [0.592,0.639]; baseline = majority class |
| Volatility LEVEL forecast (H-272) beats naive persistence | **NO** | naive R² 0.96–0.98 > model R² 0.62–0.87 on every symbol |
| Any signal has passed TRUE prospective forward testing | **NO** | live tracker is seeded; 0 clean prediction-then-reconcile cycles |

**Why H-272 looked validated and is not:** I reported R² 0.62–0.87 / IC 0.96–0.98.
That was a mistake. Those values are BELOW the naive persistence baseline (forecast
tomorrow's vol = today's vol) on the SAME data. The correct test for a volatility
forecast is **incremental skill over persistence**, not absolute R². H-272 has
negative incremental skill. It must NOT be labeled VALIDATED. See
`reports/H272_PERSISTENCE_BASELINE_CORRECTION_2026-12-01.md`.

**Why no forward validation exists yet:** the live tracker logs were *seeded*
(`as_of` precedes `created_at`), and 5 "resolved" rows were reconciled within
seconds against intraday bars — not genuine commitments made before the outcome.
The vol-level seeded log has no reconciliation field at all. n=5 is far below the
repo's own forward gate (n≥100).

---

## 2. Why the methodology was built this way

### 2.1 Pre-registration (M-107)
Every hypothesis is filed in `reports/hypothesis_registry.json` BEFORE any backtest
touches data. IDs are permanent; a rejected family is never re-tested on the same
data.
**Why:** this is the defense against p-hacking. Without it, the dozens of model/
asset/horizon combinations tested would guarantee false "edge" by chance alone.

### 2.2 Leak-free feature construction
Every feature at time t uses ONLY data strictly before t (trailing windows, lagged
returns, no scaler fit on the full sample). Verified by recomputing each feature on
a truncated series ending at t — 0 mismatches.
**Why:** the most common fatal flaw in ML finance is look-ahead. A feature that
peeks one bar ahead inflates every metric.

### 2.3 Purged walk-forward with embargo
Train on past 750 bars, test next 125, purge the last 125 training rows (so no
training label overlaps the test window), retrain, advance.
**Why:** overlapping label horizons silently leak the future into training. The
purge is non-negotiable.

### 2.4 Out-of-sample only + net-of-cost
All reported metrics are on holdout folds. Strategies charge 5bp round-trip on
realized turnover.
**Why:** a signal that can't survive realistic costs isn't a signal.

### 2.5 Baselines (the lesson learned)
Every claim must be compared to the correct baseline:
- Price direction → majority-class rate
- Strategy → buy-and-hold
- Volatility LEVEL → naive persistence (today's vol)
**Why:** without the right baseline, a model can look predictive while adding
nothing over a trivial rule. H-272 is the cautionary example.

---

## 3. What was tested and eliminated

| ID | Family | Verdict | Baseline used |
|---|---|---|---|
| H-265 | Daily price direction (13 runs) | REJECTED | majority class |
| H-267 | Cross-sectional momentum | REJECTED | equal-weight basket |
| H-268 | Candlestick features | REJECTED | base vol model |
| H-269 | Short-term reversal | REJECTED | majority class |
| H-270 | PEAD | UNTESTED (data gap) | — |
| H-266 | Volatility direction | PROVISIONAL | majority class |
| H-272 | Volatility level | NO INCREMENTAL SKILL | naive persistence |

---

## 4. Where the research stands

- **Verified (provisional):** volatility *direction* (H-266) — SPY AUC 0.6155,
  17/17 folds > 0.5, regime-robust (0.581 hi-vol vs 0.585 lo), beats the majority
  baseline.
- **Rejected:** all price-direction families.
- **Not validated:** H-272 continuous level (beaten by persistence) and anything
  requiring true forward confirmation.

---

## 5. Forward testing: what must happen next

1. Fix the tracker so a prediction is logged BEFORE its target date, and reconciled
   only against a FINALIZED close (not intraday).
2. Accumulate n≥100 clean prospective reconciliations before any promotion.
3. Report incremental skill over persistence for every vol signal.
4. Paper-trade only validated signals with TP/SL written before entry.

---

## 6. Replication checklist

```
# H-266 volatility direction
python tools/ml_vol_forecast.py --ticker SPY --model rf

# H-272 continuous level (MUST compare vs naive persistence)
python tools/ml_vol_level_forecast.py --ticker SPY

# Look-ahead self-check (must print PASS)
# (recompute features on truncated series, compare to full-series value)

# Live tracker (prospective only)
python tools/ml_stock_live_tracker.py predict --ticker SPY --signal vol
python tools/ml_stock_live_tracker.py status
```

Seeds: `random_state=0` / `seed=0` throughout. Data: Yahoo Finance daily bars,
2015-01-01 → 2026-11-29.

---

## 7. Critique & known failure modes

1. **Survivorship/selection bias:** the ticker set is chosen (liquid names), not a
   full universe. Long-only numbers are inflated by beta.
2. **H-272 baseline error (fixed here):** R² without a persistence baseline is
   meaningless for vol.
3. **No true forward test yet:** all "resolved" rows are backfilled.
4. **Multiple-testing:** even pre-registered, 7 families across 9 classes need a
   family-wide correction (BH/max-t) before any claim.
5. **Paper trading not yet live:** no entry/TP/SL ledger has been written.
