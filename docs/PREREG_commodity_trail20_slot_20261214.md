# PREREG — COMMODITY forward slot 3: parameter-free trailing-20d volatility

**2026-12-14** · paper only · written BEFORE the forward mark series exists (first mark recorded at
registration, no forward outcome has been observed).

## What changes and what does not

Slot 2 (`docs/risk_product_spec_commodity.json`, registered 2026-12-13) already registers
COMMODITY exposure `0.20/predicted_vol` with cap 1.5, floor 0.0, where `predicted_vol` is the
5-feature OLS fitted on data through 2019-12-31. It is **not edited**; its ledger continues.

Slot 3 (`docs/risk_product_spec_commodity_trail20.json`, registered today) is the SAME sizing rule
(cap 1.5, target 0.20, floor 0.0, same two panels GLD+SLV) with ONE change: `predicted_vol` is the
20-day trailing realised volatility of daily log returns, annualised by sqrt(252), with zero fitted
parameters. Rationale (from the 2026-12-14 critique round and ablation): the naive 20-day scaler
matched the 5-feature OLS on COMMODITY (Sharpe 0.712 vs 0.717) and beat it in FUTURES, so the
forward slot should test the simpler model.

## Sample evidence motivating the registration (already known, not a new test)

On the 2020-01-02..2026-11-18 OOS window, real FRED T-bill cash rate, class cost 6 bps round-trip,
leverage at rf+100bps:

- trail20 cap 1.5 / target 0.20 / floor 0.0: CAGR 13.20%, max drawdown -30.7%, Sharpe 0.712
- equal-weight hold GLD+SLV: CAGR 14.18%, max drawdown -48.6%, Sharpe 0.631
- drawdown improvement 36.8%; mean daily return difference vs hold -0.0097%/day, t -0.58
- paired stationary block bootstrap (10k, mean block 20d): P(strategy drawdown smaller) 0.935,
  P(dominates on both CAGR and drawdown) 0.402, drawdown-diff 95% CI [-2.16, +20.21]pp

## Claim as registered

Exposure = 0.20 / 20-day trailing realised vol, capped at 1.5, on GLD+SLV equal weight reduces max
drawdown by >= 25% vs equal-weight buy-and-hold while the mean daily return difference vs holding
stays above -0.10%/day.

- Promotion (at n >= 60 marks): drawdown improvement >= 25% AND mean daily return difference vs
  hold > -0.10%/day with |z| >= 2.5.
- Kill: forward drawdown improvement < 10% at n >= 60 marks.
- One mark per calendar date, idempotent append; every row carries the code fingerprint.

## Limits stated up front

- Two instruments (GLD, SLV) — a thin test of a class; USO is not in the panel set.
- Both slots are selected configurations from a grid; the forward series decides.
- pv at the mark date is computed from the full close history through the latest bar (the trailing
  window is the last 20 returns); no future information is used.
