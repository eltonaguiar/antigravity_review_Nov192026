# PREREG — Crypto perp funding carry (delta-neutral), 2026-12-14

**Paper only, zero capital.** Written BEFORE any backtest of the family is run. Data already
downloaded (raw feeds only, no returns computed): Binance USD-M funding history
(`data/binance_funding/*.csv`, 8-hourly fundingRate + markPrice, 2021-01-01..2026-12-14) and daily
klines for 12 symbols on both legs (`data/binance_klines/{SYM}_{spot,perp}.csv`).

## Hypothesis

Perpetual futures funding is a paid transfer between longs and shorts. A delta-neutral position
(long spot, short perp) receives funding whenever the rate is positive. Hypothesis: a rule that
holds delta-neutral pairs selected by trailing funding, net of fees, beats cash after costs out of
sample.

## Universe

12 Binance USD-M perps with USDT spot pairs: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT,
DOGEUSDT, ADAUSDT, LTCUSDT, LINKUSDT, AVAXUSDT, DOTUSDT, TRXUSDT. Daily bars, UTC.

## Return model (per pair, weight w of capital)

For each day t, with spot close S and perp close P and the sum of that day's funding settlements F
(3 per day; paid on the perp leg, received when short):

    r_t = w * [ (S_t/S_{t-1} - 1) - (P_t/P_{t-1} - 1) + F_t ]

The first two terms are the basis/delta-neutral price P&L; F_t is the funding income in return
terms. Unallocated capital (1 - sum w) earns the daily FRED 3-month T-bill rate (DGS3MO/252).
No leverage beyond w<=1 in total.

Costs: 15 bps per unit of pair notional traded (covers both legs: spot + perp). Charged on
sum_i |w_{i,t} - w_{i,t-1}| at each rebalance. No slippage beyond this, no borrow cost on spot, no
margin interest on the short perp leg. These are generous assumptions and stated as limits.

## Timing

Weights decided on day t close (using data through t) earn day t+1 return. Funding history is only
used up to t. Weekly rebalance = every Monday close; monthly = first trading day of the month.

## Family (all configs enumerated; IS = 2021-01-02..2023-12-31, OOS = 2024-01-01..2026-12-03, evaluated ONCE)

- C1: equal weight all 12 pairs, always on, monthly rebalance. (1 config)
- C2: top-k symbols by trailing 30-day mean funding, equal weight among them, only if trailing mean
  > 0; k in {2, 4, 6} x rebalance in {weekly, monthly}. (6 configs)
- C3: all 12 pairs held only while the cross-sectional mean of trailing 7-day mean funding > 0;
  weekly rebalance. (1 config)
- C4 (sign check, expected to lose if the mechanism is funding carry): bottom-k by trailing 30-day
  mean funding, k in {2, 4}. (2 configs)

Total N = 10 configs. The champion is the config with the highest IS net annualised Sharpe.

## Pass rule (binding, decided before computing)

The IS champion passes only if, on the OOS window net of costs:

1. annualised Sharpe >= 1.0;
2. annualised return >= cash (mean FRED DGS3MO over OOS) + 2.0 pp;
3. worst OOS calendar-year net return > -5%;
4. no config in the family has a higher IS Sharpe than the champion (definition),
5. and although a pass is a candidate, promotion requires >= 60 forward paper marks (the
   forward-ledger slot discipline), not the backtest.

Reported regardless: every config's IS and OOS annualised return, Sharpe, max drawdown; N = 10
trials noted as multiplicity; sensitivity to 30 bps vs 15 bps cost.

## Known limits stated up front

- Funding history starts 2021-01-01 (Binance USD-M data); 3 years IS + ~3 years OOS.
- Delta-neutral assumes both legs can be traded at the daily close prices; two-leg execution
  slippage is only approximated by the 15 bps one-way cost.
- USDT is treated as cash (no USDT depeg risk modelled); spot leg is assumed lend-free.
- Selection across 10 pre-registered configs is a small grid; OOS is a single look, no re-tuning
  allowed after seeing it.

## Correction note - 2026-12-19 (appended; preregistration above unchanged)

Independent replication (`child_structural_premia.md`, 2026-12-19) of the frozen slot-5 crypto_funding_carry rule from raw repo CSVs **refuted the slot-5 claim figures** registered 2026-12-15 (IS +103.4bps/mo n=47, DSR 1.000 at N=45/60 / OOS +26.4bps/mo n=35) - those figures do not appear in this preregistration and are corrected in `docs/risk_product_spec_crypto_funding_carry.json` and `tools/risk_product_ledger.py`. Replication @20bp RT, excess-vs-cash, prereg split 2023-12-31/2024-01-01: IS **+74.3bps/mo (n=36)**, OOS **-4.3bps/mo (n=36)**; DSR **0.56/0.007** at N=45/60 (IS 0.559/0.472, OOS 0.007/0.005). Year anatomy (bps/mo): 2021 +229.8, 2022 -4.1, 2023 -2.9, 2024 +24.0, 2025 -16.5, 2026 -20.3. This is consistent with this family's 2026-12-14 FAIL verdict (see `updates/2026-12-14-crypto-funding-carry.md`): OOS does not beat T-bills net of costs. Frozen rule text (universe, gate, costs, pass rule) is unchanged; only claim/evidence numbers corrected.
