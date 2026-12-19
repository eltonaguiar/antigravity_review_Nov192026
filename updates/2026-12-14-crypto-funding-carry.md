# Crypto perp funding carry (delta-neutral): pre-registered test, FAIL — net carry loses to T-bills

**2026-12-14** · paper only · branch `feat/crypto-funding-carry`.

## What was done

- Pulled raw Binance USD-M funding (`data/binance_funding/*.csv`: 12 symbols, 8-hourly fundingRate
  + markPrice, 2021-01-01..2026-12-14, 6,522 rows each) and daily spot + perp klines for the same
  12 symbols (`data/binance_klines/{SYM}_{spot,perp}.csv`, 2,174 bars each).
- Pre-registered the family before any backtest: `docs/PREREG_crypto_funding_carry_20261214.md`
  (10 configs, IS 2021-2022..2023-12-31, single OOS look 2024-01-01..2026-12-03, pass rule).
- Implemented `tools/crypto_funding_carry.py`: delta-neutral long spot / short perp; daily return =
  funding received + (spot return − perp return), 15 bps one-way per unit pair turnover, unused
  capital earns FRED DGS3MO.
- Unit checks `tests/test_crypto_funding_carry.py` (5 checks, 0 failed): funding sign, basis P&L,
  top-k selection, turnover-only cost.

## Results (net of 15 bps one-way; SR / CAGR / maxDD)

| config | IS 2021-2023 | OOS 2024-2026 |
|---|---|---|
| C1 all 12, monthly | 3.08 / 7.80% / -7.78% | 5.71 / 3.30% / -0.99% |
| **C2 top4 weekly (IS champion)** | **6.16 / 11.14% / -1.07%** | **4.13 / 3.24% / -0.56%** |
| C2 top4 monthly | 6.02 / 10.72% / -1.14% | 5.09 / 3.86% / -0.76% |
| C2 top6 monthly | 2.07 / 8.14% / -9.07% | 6.60 / 4.37% / -0.50% |
| C3 mean-7d funding > 0, weekly | 3.04 / 7.61% / -5.90% | 5.42 / 3.56% / -0.97% |
| C4 bottom4 weekly (sign check) | 0.26 / 0.43% / -19.37% | -1.51 / -1.18% / -8.05% |

Cash (FRED DGS3MO) over OOS: 4.44%/yr. Champion OOS 3.24% → **pass rule fails** (needs >= cash +
2pp = 6.44%; also >= 1.0 Sharpe and worst year > -5%). Cost sensitivity of champion OOS: 0 bps
5.40% CAGR (SR 8.57), 15 bps 3.24% (SR 4.13), 30 bps 1.13% (SR 1.01). By year net: 2024 +11.19%,
2025 +1.54%, 2026 +1.53%.

Raw mean funding per year: 2021 35.9%, 2022 −5.8%, 2023 4.95%, 2024 10.9%, 2025 2.65%, 2026 0.62%
— the carry existed (and the sign check C4 losing confirms the mechanism) but decayed to ~0 after
2024; OOS net return never beat T-bills.

## Verdict

**FAIL / no forward slot.** Funding carry on the 12 largest USDT perps is real gross but does not
beat risk-free cash net of a realistic 15 bps one-way cost in 2024-2026; at 30 bps it is 1.1%/yr.
High Sharpe (4.1) is an artefact of near-zero volatility (maxDD -0.56%), not of a large return.
Recorded with N = 10 pre-registered configs; no promotion, no trade recommendation.

## Caveats

- funding history starts 2021-01-01 (Binance USD-M); IS is only 3 years.
- Delta-neutral assumes both legs execute at daily close; slippage approximated by 15 bps one-way;
  USDT treated as cash (no depeg), spot leg lend-free, short-perp margin earns nothing.
- Basis P&L uses UTC daily kline closes; funding is summed over the 3 settlements per day.

## Correction note - 2026-12-19 (appended; 2026-12-14 verdict unchanged)

The slot-5 forward registration (2026-12-15, PR #103) carried excess-vs-cash figures (IS +103.4bps/mo n=47, DSR 1.000 at N=45/60 / OOS +26.4bps/mo n=35) that are inconsistent with this document's family FAIL verdict and have now been **refuted by independent replication** (`child_structural_premia.md`, 2026-12-19): @20bp RT, prereg split, IS +74.3bps/mo (n=36), OOS -4.3bps/mo (n=36), DSR 0.56/0.007 at N=45/60; by year 2021 +229.8, 2025 -16.5, 2026 -20.3bps/mo. Claim strings corrected in `docs/risk_product_spec_crypto_funding_carry.json` and `tools/risk_product_ledger.py` (sandbox diff slot5_correction_20261219); frozen rules unchanged.
