# Crypto cross-sectional momentum on 25 liquid perps — pre-registered, FAIL

**2026-12-14** · paper only · branch `feat/crypto-cs-momentum`.

## What was done

- Universe defined before looking at returns: 56 USDT perps on Binance USD-M listed on/before
  2021-01-15 and still TRADING (exchangeInfo onboardDate filter); top 25 by **median IS daily
  quote volume (2021-2023)**. Delisted perps absent -> survivorship bias stated as a limit.
- Raw data: `data/binance_perp_daily/*.csv` (56 symbols, 2,174 daily bars each, close + quoteVolume).
- Pre-registered 10 configs in `docs/PREREG_crypto_cs_momentum_20261214.md`: long-only
  cross-sectional momentum, weekly rebalance, trailing lookback L in {30,60,90} x top-k in {3,5,8},
  remainder in cash at FRED DGS3MO, 10 bps one-way turnover cost; sign check = bottom-5 by 30d
  return. IS 2021-2023, single OOS look 2024-2026. Funding not modelled (flatters long perps).
- Tool: `tools/crypto_cs_momentum.py` -> `docs/crypto_cs_momentum.json`.

## Results (net of 10 bps one-way; SR / CAGR / maxDD)

| config | IS 2021-2023 | OOS 2024-2026 |
|---|---|---|
| benchmark hold 25 equal weight | 0.93 / 49.64% / -82.26% | -0.01 / -15.43% / -80.43% |
| **M_L30_k5 (IS champion, SR 1.01)** | 1.01 / 62.28% / -77.29% | **-0.30 / -28.43% / -89.00%** |
| M_L30_k3 | 0.91 / 51.32% / -82.40% | -0.24 / -29.12% / -90.30% |
| M_L60_k8 | 0.48 / 8.36% / -87.58% | -0.12 / -20.53% / -83.88% |
| M_L90_k3 | 0.61 / 17.36% / -87.35% | 0.05 / -15.42% / -79.19% |
| R_L30_k5 bottom-5 (sign check) | 0.30 / -7.44% / -89.92% | -0.01 / -20.19% / -85.49% |

Champion OOS by year: 2024 +49.7%, 2025 -50.9%, 2026 -67.5% (IS had 2021 +748%, 2022 -74.8%,
2023 +282%). At 2x cost champion OOS -30.36% CAGR, SR -0.35, DD -89.8%.

## Verdict

**FAIL / NOT_PROVEN.** The IS-best momentum config loses to the equal-weight hold out of sample on
all three axes (lower CAGR, deeper max drawdown, lower Sharpe); the 2021-2023 momentum returns did
not carry into 2024-2026. No config came close to the pre-registered dominance rule. N = 10 trials.
No forward slot, no promotion, no trade recommendation.

## Limits

- Survivorship: only currently-TRADING perps; delisted names (which would mostly have been losers)
  are missing.
- Funding costs on long perps are ignored (would worsen results), and taker fees in the crossover
  alts may exceed 10 bps one-way.
- 25 names is the small end of the "20-30 names" requirement; a 60+ name version would need a
  historical symbol master to avoid survivorship.
