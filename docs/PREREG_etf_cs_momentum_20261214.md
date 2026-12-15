# PREREG — US ETF cross-sectional momentum (25 liquid ETFs), 2026-12-14

**Paper only, zero capital.** Written before any momentum/return statistic is computed. Raw daily
bars only: `data/etf_daily/*.csv` (49 candidate ETFs, yfinance daily close/adjclose/volume,
2005-01-03..2026-12-14) fetched by `tools/fetch_etf_daily.py`.

## Universe (point-in-time, defined before looking at returns)

All 49 candidate ETFs have daily history starting on/before 2011-01-01 (checked from the first bar
date). Rank them by **median daily dollar volume (adjclose x volume) over the IS window
2011-01-01..2018-12-31** and keep the top 25. No OOS liquidity data is used for selection.

Limit: candidate list is a hand-picked set of today's liquid ETFs (excludes funds closed before
today); delisted ETFs are absent -> survivorship bias, stated as a limit.

## Signal and portfolio

- At each weekly rebalance (Monday close, data through that close), compute trailing L-day return of
  dividend-adjusted close for each of the 25 names; long the top k by that return, equal weight
  (1/k each), the rest in cash at the daily FRED 3-month T-bill rate (DGS3MO/252).
- No shorting, no leverage beyond 1.0 total. Long-only cross-sectional momentum (the classic
  ETF momentum family).
- Weights decided at t close earn day t+1 return. Costs: 5 bps one-way per unit of notional traded
  at rebalance (US equity ETF commissions are ~0; spread/impact ~2-5 bps), charged on sum
  |w_t - w_{t-1}|.
- Benchmark: equal-weight buy-and-hold of the same 25 names, monthly rebalance, same 5 bps cost.

## Family (IS 2011-01-01..2018-12-31, OOS 2019-01-01..2026-12-14, single OOS look)

- Momentum: L in {60, 120, 252} x k in {3, 5, 8} = 9 configs.
- Trend-filter variant T: L=252, k=5, hold the top-5 only while each selected name's trailing
  return > 0 (else that slot is cash) = 1 config.
- Sign check: bottom-5 by trailing 60-day return = 1 config (expected to lose if momentum is the
  mechanism).
Total N = 11 configs. Champion = highest IS net annualised Sharpe.

## Pass rule (binding, decided before computing)

On the OOS window, net of costs, the IS champion passes only if:

1. OOS CAGR > benchmark hold CAGR, AND
2. OOS max drawdown < benchmark hold max drawdown, AND
3. OOS annualised Sharpe > benchmark hold Sharpe, AND
4. the same dominance holds at 2x cost (10 bps one-way).

Even a pass is a candidate, not a promotion; promotion needs >= 60 forward paper marks on a
registered slot. Report every config's IS and OOS return/Sharpe/maxDD regardless.
