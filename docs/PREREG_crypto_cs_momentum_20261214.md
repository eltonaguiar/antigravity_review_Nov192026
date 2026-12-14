# PREREG — Crypto cross-sectional momentum on 25 liquid USD-M perps, 2026-12-14

**Paper only, zero capital.** Written before any momentum/return statistic is computed. Only raw
daily klines were downloaded (`data/binance_perp_daily/*.csv`, 56 symbols, close + quoteVolume,
2021-01-01..2026-12-14).

## Universe (point-in-time, defined before looking at returns)

56 USDT-margined perpetuals on Binance USD-M that were listed before 2021-01-16 and are still
TRADING (list = Binance `exchangeInfo` filtered on `onboardDate <= 2021-01-15`). Rank those 56 by
their **median daily quote volume over the IS window 2021-01-01..2023-12-31** and keep the top 25.
No OOS volume is used for selection.

Known survivorship limit: delisted Binance perps are not in the current exchangeInfo, so the 56 are
survivors. This is an upper-bound universe and is stated as a limitation, not corrected.

## Signal and portfolio

- At each weekly rebalance (Monday close, using data through that close), compute trailing L-day
  return for each of the 25 names; long the top k by that return, equal weight (each 1/k of
  capital), the rest in cash earning the daily FRED 3-month T-bill rate (DGS3MO/252).
- No shorting, no leverage beyond 1.0 total. Long-only cross-sectional momentum.
- Weights decided at t close earn day t+1 return. Costs: 10 bps one-way per unit of perp notional
  traded at rebalance (charged on sum |w_t - w_{t-1}|).
- Funding is NOT modelled (long perp pays funding when positive); results are therefore an upper
  bound for long-perp strategies and the limitation is stated with the numbers.
- Benchmark: equal-weight buy-and-hold of the same 25 names, monthly rebalance, same 10 bps cost.

## Family (IS 2021-01-02..2023-12-31, OOS 2024-01-01..2026-12-03, single OOS look)

- Momentum: L in {30, 60, 90} x k in {3, 5, 8} = 9 configs.
- Sign check (expected to lose if momentum is the mechanism): bottom-k by trailing 30-day return,
  k=5 = 1 config.
Total N = 10 configs. Champion = highest IS net annualised Sharpe.

## Pass rule (binding, decided before computing)

On the OOS window, net of costs, the IS champion passes only if:

1. OOS CAGR > benchmark hold CAGR, AND
2. OOS max drawdown < benchmark hold max drawdown, AND
3. OOS annualised Sharpe > benchmark hold Sharpe, AND
4. the same dominance holds at 2x cost (20 bps one-way).

Even a pass is a candidate, not a promotion; promotion needs >= 60 forward paper marks on a
registered slot. Report every config's IS and OOS return/Sharpe/maxDD regardless.
