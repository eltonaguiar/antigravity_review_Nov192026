# Pre-registration — Round 9: ETF per-asset-class Deflated Sharpe (ETF trial family)

Written 2026-12-14 09:46:00 EST, committed before any computation.

Paper only, zero capital, no trade recommendations. Measurement only: no parameter is re-estimated
after the fact and nothing is tuned on OOS data.

## Item taken from the honest backlog
Round 8 backlog item 2: ETF was the only asset class NOT_TESTED (its only accumulated Sharpe artifact,
`hyp_etf_xs_momentum_20261214.json`, had N=5 trials, below the N>=12 floor). This run builds the ETF
per-class discovery-sweep family (same construction as round 8's other seven classes, one family,
never pooled with another class) and deflates its best OOS result against that family.

## Data
`etf_daily_20261214.json` — 24 US ETFs, close-only daily bars, 1506 bars each
(2020-12-14 .. 2026-12-11), common date axis. No high/low fields exist in this file.

## Trial family (pre-registered, deterministic)
For each of the 24 ETFs and each of the four close-only signal families in `discover.py`'s `GRID`:
`ema_cross` (12 configs), `rsi_mr` (6), `bollinger` (6), `momentum` (4).
`donchian` and `trend_pullback` are excluded by construction because they require high/low, which
this dataset does not have. 24 x 4 = 96 instance slots.

Per (symbol, family): IS = first 70% of bars (1054), OOS = last 30% (452). Parameters are selected
on IS only (max IS ann_sharpe, IS active_bars >= 25); the selected config is then measured ONCE on
OOS with `discover.backtest` (next-bar execution) at **6 bps/side** (the lane's ETF protocol cost)
and `discover.stats` (annualisation sqrt(365), same code path as round 8). One trial = the OOS
ann_sharpe of one successfully IS-selected instance. Instances with no config reaching 25 IS active
bars are dropped and counted.

## Statistic and pass rule
- observed SR = max OOS ann_sharpe across the ETF family; T = bars in that champion's OOS return
  stream; skew/kurt from that same stream.
- sr0 = family trial-SR std (ddof=1) x expected-max-of-N factor; DSR = Bailey/Lopez de Prado,
  identical code path to round 8 (`compute_round8_perclass_dsr.py`), validated by reproducing the
  stored round-8 equities DSR 0.7593 to 1e-4 before the ETF numbers are accepted.
- Pass rule: ETF PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100. Otherwise NOT_PROVEN.
  N < 12 => NOT_TESTED. Abort and report NOT_TESTED if the family has fewer than 12 instances.
- This test can only DEMOTE. It is not a promotion gate and changes no champion.

## Secondary diagnostics (no verdict authority)
1. DSR with the 5 prior ETF hypothesis-test trials (primaries + disclosed sensitivities in
   `hyp_etf_xs_momentum_20261214.json`, `hyp_etf_tsmom_longflat_20261214.json`,
   `hyp_etf_dual_momentum_20261214.json`) appended to the 96 sweep trials.
2. Equal-weight portfolio of the top-5 instances' OOS streams.
3. Family breakdown of the champion and the top-5 count.
