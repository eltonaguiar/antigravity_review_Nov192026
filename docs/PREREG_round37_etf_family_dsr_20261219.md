# PREREG Round 37 — ETF sign-vote accumulated-family DSR (pre-registered before computing)

Date: 2026-12-19 07:27:00 EST
Paper only, zero capital, no trade recommendation.

## Item from honest backlog
Round 36 applied the proper config-family DSR (N=configs, not symbols) to crypto.
Cheapest unrun mirror: the same test for the ETF equal-weight sign-vote family
tested in Round 33 (split stability, NOT_ROBUST). Round 29's ETF DSR was the
rank_multi GRID family on a different panel/definition, not this sign-vote
portfolio family. No new data, no tuning.

## Hypothesis
Among the pre-registered sign-vote configurations below, the IS-selected
champion's OOS (30%) performance does NOT survive Bailey/Lopez de Prado
deflated Sharpe correction for this trial family (expectation stated a priori).

## Data (fixed before computing)
- Repo data/cache/hub_scan/<SYM>_1d.csv, adjclose, last 2520 trading bars,
  dates intersected across the 15 ETF symbols (SPY QQQ IWM GLD IEF BIL XLB XLE
  XLF XLI XLK XLP XLU XLV XLY), mirroring Round 29's panel slice.
- Equal-weight portfolio: per-symbol position = sign(sum over legs L of
  sign(close_t - close_{t-L})); zero if sum 0. Portfolio daily return = mean
  across symbols of position_{t-1} * log-return_t, minus 6 bps/side cost on
  position changes (per symbol on |pos_t-pos_{t-1}|, averaged equally, at t).
  Same harness as Round 36, sqrt(365) for reported annualised SR.
- Family: all 1-leg and 2-leg sign-vote configs from legs {10,20,30,50,100,200}
  => N = 6+15 = 21 trials. (20,50) and (20,50,100) from Round 33 as references.

## Procedure (fixed before computing)
- IS = first 70% bars, OOS = last 30% (chronological, no shuffling).
- Champion = max IS daily Sharpe.
- DSR on daily Sharpes: SR0 = sqrt(Var_trial)*((1-gamma)*Phi^-1(1-1/N)+gamma*Phi^-1(1-1/(N*e))),
  Var_trial = variance of 21 IS daily Sharpes, gamma=0.57721.
  DSR = Phi((SR_obs_OOS-SR0)*sqrt(T-1)/sqrt(1-skew*SR_obs+(kurt-1)/4*SR_obs^2)),
  skew/kurt from champion OOS daily returns.
- Also report both OOS halves and 5000-draw bootstrap 95% CI of OOS mean (seed 37).

## Pass rule (pre-registered)
PROVEN only if DSR>=0.95 AND N>=12 AND T>=100; else NOT_PROVEN.
No parameter tuning on OOS data.
