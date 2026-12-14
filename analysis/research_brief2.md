Quant research review, be concrete and brief. Five questions on a backtest repo.

Setup: 7 asset classes (CRYPTO, FOREX, FUTURES, ETF, COMMODITY, BOND, EQUITY), daily bars 2012-2026,
2-9 symbols per class, OOS window 2020-01-01..2026-11. Strategy: exposure = target_vol / predicted_vol
(OLS on 5 features, fit on data <= 2019-12-31 only), OOS only, costs 1-10 bps per side. Benchmark:
equal-weight buy-and-hold of the same panels. Leverage allowed up to 2.0, cash earns rf, borrowing at
rf+100bps. We just replaced a flat 4%/yr cash rate with FRED DGS3MO daily 3-month T-bill yields.

Q1. Direction of bias from using a flat 4%/yr cash rate over 2020-2026 instead of actual T-bills
(2020-21 near 0%, 2023-26 ~5%, average 2.9%): for a strategy that averages ~0.8x exposure, is the
flat 4% flattering or penalising, and roughly how many cumulative percentage points over 7 years?

Q2. Exact free endpoints, currently working, for: (a) futures term structure / carry (front vs second
month settlement or continuous series) - give URL patterns; (b) perpetual funding rate history
(Binance, Bybit) - exact REST paths and limits; (c) Treasury yield curve / roll-down; (d) CFTC COT.
Rate limits where you know them.

Q3. Our cross-section has 2-9 symbols per class. Is a cross-sectional market-neutral book
(rank momentum / low-vol, long top / short bottom) worth running on 7 classes with this few names?
Minimum N per class and per universe? If not, what is the smallest addition that would make it valid?

Q4. Our dominance criterion is CAGR > hold AND max drawdown > hold, on point estimates. We have one
class (COMMODITY) where the best config gives CAGR 14.23% vs 14.18% hold and DD -33.8% vs -48.6%,
paired t on the daily return difference -0.34. What single statistical test should we attach to the
drawdown claim, and what one-sentence verdict would you write for that result?

Q5. With this data only (no new feeds yet), what is the single most informative analysis you would run
next, and why? One item, concrete.

Bullet answers, no preamble.