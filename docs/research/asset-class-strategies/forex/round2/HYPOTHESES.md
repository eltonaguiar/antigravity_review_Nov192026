# FOREX ROUND 2 - CARRY: pre-registration (written BEFORE any run)

Follows ../../PROTOCOL.md. Round-1 files untouched; round-1 FRED spot CSVs are read from ../data/.

## Data
- Spot: FRED DEXUSEU/UK/USAL/USNZ/JPUS/CAUS/SZUS (round-1 cached CSVs, SHA-256 in results.json). Foreign value in USD:
  EUR,GBP,AUD,NZD = quote as is; JPY,CAD,CHF = 1/quote (quote is foreign per USD).
- Rates: FRED OECD 3m interbank, monthly, one source per currency: IR3TIB01{US,EZ,GB,JP,AU,NZ,CA,CH}M156N
  (cached in round2/data, SHA-256 recorded). Fetched with 2 tries max per series; all 8 succeeded on first try.
  Coverage: JPY from 2002-04; EZ and GB end 2026-01; others 2026-10. Study window therefore 2002-07..2026-02-27
  (no stale forward-fill of EZ/GB beyond their last obs).
- Lag: monthly value for month m (stamped m-01) is usable from the first day of month m+2 (one full month after
  month end). Daily forward-fill uses only values already available.

## Return convention
Long-foreign daily excess return over USD cash = spot_ret(foreign value in USD) + (r_foreign - r_USD)/100/252.
Short = negative of that. All strategy and benchmark returns are EXCESS over USD cash (cash = 0 in this unit).
Unit tests: long high-rate currency with flat spot earns positive carry; short earns negative; inverted quotes (JPY).

## Execution
Signal at last trading day close of month t, weights applied from t+1 close (one extra day lag). Monthly rebalance.
Weights are held fixed between rebalances (no drift). Cost = turnover x bp per side on weight changes.
Cost cases: 2bp (base), 4bp (2x), 5bp.

## Variants (N = 11 total, grids fixed now)
1. CARRY_LS: long top-k / short bottom-k of 7 foreign ccys by rate differential vs USD; weight 1/(2k) each; k in {2,3}. (2)
2. CARRY_TF: as 1 with k=3, skip a ccy (weight 0) if its 63d spot return opposes its carry side; lookback in {42,63,126}. (3)
3. CARRY_VS: as 1 with k=3, scaled by target_vol / realised 60d vol of the carry portfolio (leverage cap 3x);
   target in {5%,10%}. (2)
4. LONG_EW_POS: long-only EW of ccys with differential > thr (1/7 each, rest cash); thr in {0, 1pp}. (2)
5. TILT_EW: EW tilted by carry z-score: w_i = max(0, 1+k*z_i)/sum, k in {0.25,0.5}; long-only, fully invested. (2)
No variants will be added after results; if any are, N is incremented and stated.

## Benchmark (decides)
Equal-weight long basket of the same 7 ccys vs USD, 1/7 each, rebalanced monthly, INCLUDING carry accrual
(excess over USD cash). Also report spot-only EW and cash (=0).

## Validation
Expanding-window walk-forward, OOS from 2010-01, 5 folds, purge 21d + embargo 21d, variant chosen per fold on train
net(2bp) Sharpe only. Block bootstrap (21d blocks, 2000 resamples) of Sharpe difference vs benchmark. DSR with N=11,
Bonferroni alpha=0.05/11. Causality tests (truncate and recompute) for features, weights, rate availability.

## Pass bar (all; from PROTOCOL)
net Sharpe diff CI95 excludes 0 (lower>0); net return >= benchmark net return; maxDD <= benchmark DD + 5pp;
survives 2x cost; positive excess in >=3 of 5 folds; >=100 independent decisions.
Carry-crash reporting (required, not a pass criterion by itself): max drawdown, worst 20d return, skew, kurtosis,
worst-year; a high Sharpe with large negative skew is not a pass by itself.
