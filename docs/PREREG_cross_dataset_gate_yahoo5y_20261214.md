# Pre-registration — cross-dataset promotion gate on the independent Yahoo 5y crypto panel

Written 2026-12-14 03:40:00 EST, before any computation on this panel.
Round 7 of the per-class strategy lane. Paper only, zero capital.

## Why this test
Round 6 (commit d6d7218) found PROVEN, on the 1000-bar Binance-derived panel, that
dropping the 100-bar leg from the 20/50/100 sign-vote (i.e. champion 20/50) beats keeping it:
SR 1.560 vs 0.803, both halves, iid + block bootstrap CI of the paired daily difference
excluding zero. Round 4's *trade-level* version of the same comparison on the independent
Yahoo 5y cache had a CI that included zero. The open question is therefore narrow and already
posed: **does the round-6 promotion replicate at the portfolio definition on independent data?**

## Data (fixed now)
`C:/Users/zerou/AppData/Local/hermes/cache/scratch/yf2/*.json`
Yahoo Finance daily adjusted-ish closes (`chart.result[0].indicators.quote[0].close`), one file per
symbol: BTC-USD, ETH-USD, SOL-USD, XRP-USD, NEAR-USD, BNB-USD, ADA-USD, DOGE-USD.
Verified at write time: 1827 bars each, identical date range 2021-12-13 .. 2026-12-13, zero null closes.

## Definition (identical to round 6, no re-specification)
- Signal: sign vote over trailing legs; base = {20,50,100}, champion = {20,50}.
- Position: w_t = mean of sign(c_t/c_{t-L} - 1); applied to next-day close-to-close return.
- Cost: 6 bps per side on |w_t - w_{t-1}|; flat start (w=0 before the first OOS bar).
- Portfolio: equal weight across the 8 symbols.
- OOS: bars [0.70 n, n-1], n = 1827 => 548 OOS bars. Same 70% cut as round 6.
- 20-bar vol estimate is computed for diagnostics only (live-form variant), never for the primary.

## Pass rule (identical to round 6; any failure => NOT_PROVEN)
1. SR_champ > SR_base over full OOS.
2. SR_champ > SR_base in BOTH disjoint halves (274 / 274 bars).
3. 5000-draw iid bootstrap (seed 20261214) 95% CI of the mean paired daily difference excludes zero.
4. n_OOS >= 100.
Diagnostics with no verdict authority: moving-block bootstrap (block 10), per-symbol deltas, turnover,
live form (15% vol target, 2x cap).

## Abort clause
Abort and report as NOT_TESTED if any symbol has < 1000 bars, or if > 0.1% of closes are null.

## Interpretation, fixed in advance
- PROVEN => the round-6 relative promotion replicates on an independent dataset and may be cited
  as cross-dataset evidence for the config choice (still a relative claim only; the round-5
  best-of-N deflation at N=106, DSR 0.0093, is unaffected by this test and still stands).
- NOT_PROVEN => the round-6 promotion is dataset-specific; the log must say so and the champion
  must not be described as cross-dataset validated.
- This panel is consumed as a test set by this comparison. No parameter search, no leg tuning, no
  re-runs of variants may be done on it afterwards and reported as confirmatory.
