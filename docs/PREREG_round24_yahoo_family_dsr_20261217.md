# Pre-registration — Round 24: cross-dataset family DSR for crypto on Yahoo 5y panels

Date: 2026-12-17 (EST). Paper only, zero capital, no trade recommendation.

## Item from the honest backlog
Rounds 7 and 21 ran only the *promotion gate* on the restored Yahoo 5y crypto panels
(gate = OOS beats base + both disjoint halves + 5000-draw bootstrap CI + n_OOS>=100 → NOT_PROVEN).
The *family-level deflated Sharpe* (DSR) was never computed on the Yahoo panel: rounds 8/10/13
measured per-class DSR only on the Binance `multi_ohlcv.json` panel (1000 daily bars). The Yahoo
panels (1827 daily bars, restored in round 21) are the only independent, longer source on disk, so
this is the cheapest unrun panel-based item that adds new data rather than re-reading the same panel.

## Hypothesis (pre-registered)
The crypto family-DSR verdict is dataset-robust: on the independent Yahoo 5y panel the crypto
accumulated trial family's DSR remains below the 0.95 promotion bar (NOT_PROVEN), consistent with
the Binance-panel verdict (round 10: DSR 0.0057; round 13 exact full-grid: DSR 0.0000).

## Pass rule (standing, unchanged)
Per class PROVEN only if ALL of: DSR >= 0.95 AND N >= 12 AND T >= 100; else NOT_PROVEN. This is a
multiplicity correction and can only DEMOTE; it is not a promotion gate.

## Fixed definitions (identical machinery to rounds 8/10/13)
- Universe: 8 crypto symbols (BTC/ETH/SOL/XRP/NEAR/BNB/ADA/DOGE), Yahoo 5y daily closes
  (scratch/yf2/<SYM>-USD.json, 1827 bars, 2021-12-16..2026-12-16).
- Family: rank_multi.GRID discovery sweep (6 families), IS-select per (symbol,family) by IS Sharpe,
  measure OOS on the out-of-sample window, uniform 5.0 bps/side in BOTH IS selection and OOS
  measurement (matches round 10/13 convention). 70/30 split, MIN_ACTIVE=25.
- Statistic: Bailey/Lopez de Prado DSR, Euler-Mascheroni sr0, annualisation sqrt(365), identical
  code path to rounds 3/5/8/9/10/13.

## Validation (abort to NOT_TESTED on failure)
1. Reproduction: the same harness on the Binance `multi_ohlcv.json` crypto panel must reproduce
   round-10 crypto numbers (DSR 0.0057, N=48, obs 1.595, sr0 2.3513, champion XRPUSDT
   trend_pullback 10/50/50) within tolerance.
2. Yahoo panels must load (8 symbols, 1827 bars each).
3. N >= 12 and T >= 100 on the measured family.

## Pre-registered expectation
NOT_PROVEN (family DSR far below 0.95), consistent with the lane-wide NO_CLASS_PROVEN verdict.
