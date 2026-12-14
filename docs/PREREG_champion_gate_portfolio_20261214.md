# Pre-registration — full promotion gate for the crypto 20/50 champion, portfolio definition
written: 2026-12-14 00:35:00 EST, BEFORE any computation
scope: paper only, zero capital, no trade recommendations

## Question
The 20/50 TS-momentum champion (drop the 100-bar leg) has only ever been checked at the
trade-concatenation definition (SR 1.087) or against a 12-trial DSR (0.788). The number that
reproduces round 3 is the equal-weight 8-name PORTFOLIO (SR 1.566, n=299). The standing gate
(OOS better than base, both disjoint halves better, 5000-draw bootstrap 95% CI of the mean
difference excluding zero, n_OOS>=100) has NEVER been applied at that portfolio definition.
This run applies it. Measurement only: no parameter is re-estimated, no OOS data is used to
choose anything.

## Fixed specification (primary)
- Data: C:/Users/zerou/diag/strategy_lane/daily_ohlcv.json, daily closes for the 8-name panel
  BTCUSDT ETHUSDT SOLUSDT XRPUSDT NEARUSDT BNBUSDT ADAUSDT DOGEUSDT (1000 bars each).
- Signal at bar i: mean over L in the leg set of sign(c[i]/c[i-L] - 1). No volatility target,
  no weight cap (this is the configuration that reproduced the round-3 family:
  base(20/50/100)=0.809, champion(20/50)=1.566 on this code path).
- Position applied to the return of bar i (r[i] = c[i]/c[i-1]-1), cost 6 bps per side on
  |w[i]-w[i-1]|, starting flat (prev=0).
- Evaluation window: OOS only, bars i in [int(0.70*n), n-2], per symbol; identical per-symbol
  boundaries, so the 8 streams are bar-aligned over 299 OOS bars.
- Portfolio return at each OOS bar: equal-weight mean of the 8 per-symbol net returns.
- Sharpe annualised with sqrt(365), sample sd (ddof=1).
- Base = legs {20,50,100}. Champion = legs {20,50}.

## Pass rule (fixed, all four required for PROVEN)
1. SR_champion > SR_base over the full OOS window.
2. SR_champion > SR_base in BOTH disjoint halves: first floor(299/2)=149 bars and remaining
   150 bars (chronological split, no overlap).
3. 5000-draw iid bootstrap, seeded numpy default_rng(20261214), resampling paired daily
   differences d[t] = champ[t] - base[t] with replacement; 95% percentile CI of the bootstrap
   mean of d must exclude zero (strictly below 0 or strictly above 0).
4. n_OOS >= 100. (n=299, so this is a formality; recorded explicitly.)
Any failure => verdict NOT_PROVEN. Nothing else can promote.

## Secondary diagnostics (reported, no verdict authority)
- Live-form config: same legs but 15% annualised vol target, weights capped at 2x, 20-bar vol
  with ddof=1 (the form used in rounds 2-4). Reported for both base and champion.
- Moving-block bootstrap (block length 10, 5000 draws) of the same paired difference, to check
  that iid resampling is not manufacturing significance from autocorrelation.
- Per-symbol champion-minus-base deltas (8 numbers, descriptive).
- Turnover of both configs over the OOS window.

## Abort conditions
If the champion's full-OOS portfolio SR does not reproduce 1.566 +- 0.02, or the 8 streams are
not bar-aligned at 299 bars, abort and report the abort as the result.
