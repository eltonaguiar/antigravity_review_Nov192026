# PREREG Round 36 — Crypto sign-vote accumulated-family DSR (pre-registered before computing)

Date: 2026-12-19 04:25:00 EST
Paper only, zero capital, no trade recommendation.

## Item from honest backlog
Round 35 backlog: futures baseline needs live data; no further non-live DSR/split work
without new data/rank_multi. Cheapest unrun item remaining on existing panels:
DSR across the accumulated trial family for the crypto equal-weight sign-vote
champion family tested in Rounds 34-35. Round 34 used the 8 symbols as "trials"
(N=8, DSR=1.8721 > 1, impossible for a probability) — that construction is invalid
as a trial family and is superseded by this run. This run defines the trial family
properly as distinct strategy configurations, not symbols.

## Hypothesis
Among the pre-registered sign-vote configurations below, the IS-selected champion's
OOS (30%) performance survives Bailey/Lopez de Prado deflated Sharpe correction for
the size of this trial family.

## Data (fixed before computing)
- C:/Users/zerou/diag/strategy_lane/daily_ohlcv.json, 8 symbols
  (BTCUSDT ETHUSDT BNBUSDT ADAUSDT DOTUSDT DOGEUSDT SOLUSDT XRPUSDT), 1000 daily bars.
- Equal-weight portfolio: per-symbol position = sign(sum over legs L of sign(close_t - close_{t-L}));
  zero if sum is 0. Portfolio daily return = mean across symbols of
  position_{t-1} * log-return_t, minus 6 bps/side cost on position changes
  (cost charged per symbol on |pos_t - pos_{t-1}|, averaged equally, applied at t).
- Family (fixed grid, not tuned on OOS): all 1-leg and 2-leg sign-vote configs from
  leg lookbacks {10, 20, 30, 50, 100, 200} => N = 6 + 15 = 21 trials.
  (20,50) and (20,50,100) from Round 35: (20,50) is in-family; (20,50,100) is a
  3-leg config outside this family and is reported only as a Round-35 reference line.

## Procedure (fixed before computing)
- IS = first 700 bars, OOS = last 300 bars (chronological 70/30, no shuffling).
- Champion = config with highest IS Sharpe (daily Sharpe, sqrt(365) annualised for reporting).
- DSR (Bailey & Lopez de Prado): computed on daily (non-annualised) Sharpes.
  SR0 = sqrt(Var_trial) * ((1-gamma)*Phi^-1(1-1/N) + gamma*Phi^-1(1-1/(N*e))),
  Var_trial = variance of the 21 IS daily Sharpes, gamma = Euler-Mascheroni 0.57721.
  DSR = Phi( (SR_obs_OOS - SR0) * sqrt(T-1) / sqrt(1 - skew*SR_obs + (kurt-1)/4*SR_obs^2) ),
  skew/kurt from champion OOS daily returns, T = OOS bars with returns.
- Also report: champion OOS SR, both disjoint OOS halves SR, and 5000-draw bootstrap
  95% CI of champion OOS mean daily return (seed 36).

## Pass rule (pre-registered)
PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100; else NOT_PROVEN.
Pre-registered expectation: NOT_PROVEN (lane-wide pattern rounds 8-35).
No parameter tuning on OOS data is permitted in this run.
