### Cluster repair (n_clusters and t move)

| id | n | distinct entry dates | n_clusters | t | t_source | status (unchanged) |
|---|---|---|---|---|---|---|
| `FX_CARRY_LONG_HIGH_YIELD` | 414 | 207 | 1 -> 207 | - -> -0.20 | entry-date clustered (entry_date) | ELIMINATED |
| `HERMES-CRYPTO-ALT-CROSS-MOM` | 361 | 361 | 1 -> 361 | - -> 1.53 | entry-date clustered (entry_date) | ELIMINATED |
| `HNB4-PENNY-DIPBUY` | 347 | 296 | 296 -> 296 | -1.08 -> -1.08 | entry-date clustered (entry_utc) | ELIMINATED |
| `CR_BTC_DOMINANCE_ROTATION` | 335 | 335 | 1 -> 335 | - -> 2.19 | entry-date clustered (entry_date) | OBSERVE |
| `BOND_CREDIT_MOMENTUM` | 254 | 254 | 1 -> 254 | - -> 0.89 | entry-date clustered (entry_date) | ELIMINATED |
| `COMMODITY_USO_RSI2_MR` | 254 | 254 | 1 -> 254 | - -> -0.15 | entry-date clustered (entry_date) | ELIMINATED |
| `FOREX_ZSCORE_REVERSION` | 244 | 219 | 1 -> 219 | - -> 0.29 | entry-date clustered (entry_date) | ELIMINATED |
| `HNB4-FUT-GAP-REV` | 234 | 234 | 234 -> 234 | -0.46 -> -0.46 | entry-date clustered (entry_utc) | ELIMINATED |
| `BOND_TIPS_BREAKEVEN_MOMENTUM` | 195 | 195 | 1 -> 195 | - -> 0.42 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_RATE_ANTICIPATION` | 156 | 156 | 1 -> 156 | - -> -0.43 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_YIELD_TREND` | 139 | 139 | 1 -> 139 | - -> -0.58 | entry-date clustered (entry_date) | ELIMINATED |
| `OPTIONS_VXX_CONTANGO_TREND` | 136 | 136 | 1 -> 136 | - -> 2.11 | entry-date clustered (entry_date) | OBSERVE |
| `BOND_AGGREGATE_CREDIT_MOMENTUM` | 125 | 125 | 1 -> 125 | - -> 1.30 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_DUAL_MOM_ABS` | 92 | 92 | 1 -> 92 | - -> 1.23 | entry-date clustered (entry_date) | ELIMINATED |
| `COMMODITY_CROSS_SECTIONAL_MOMENTUM` | 79 | 79 | 1 -> 79 | - -> -0.32 | entry-date clustered (entry_date) | ELIMINATED |
| `HERMES-CRYPTO-ETHBTC-RATIO-MR` | 75 | 75 | 1 -> 75 | - -> -1.59 | entry-date clustered (entry_date) | ELIMINATED |
| `BD-CREDIT-SPREAD-V2` | 72 | 72 | 1 -> 72 | - -> 1.76 | entry-date clustered (entry_date) | OBSERVE |
| `BOND_FOMC_POSTMEETING_DRIFT` | 56 | 56 | 1 -> 56 | - -> -0.70 | entry-date clustered (entry_date) | ELIMINATED |
| `PC-01` | 43 | 42 | 1 -> 42 | - -> 0.58 | entry-date clustered (entry_date) | BLOCKED_ON_DATA |
| `OPTIONS_PC_CONTRARIAN` | 40 | 40 | 1 -> 40 | - -> -0.21 | entry-date clustered (entry_date) | ELIMINATED |
| `BOND_FOMC_RATE_DIRECTION_DRIFT` | 39 | 39 | 1 -> 39 | - -> 1.25 | entry-date clustered (entry_date) | OBSERVE |
| `VIX_MEAN_REVERSION_SPY` | 16 | 16 | 1 -> 16 | - -> 1.49 | entry-date clustered (entry_date) | OBSERVE |
| `PC_JANUARY_MICROCAP` | 11 | 11 | 1 -> 11 | - -> 0.25 | entry-date clustered (entry_date) | OBSERVE |
| `FX_TRIANGULAR_RELATIVE_VALUE` | 5 | 5 | 1 -> 5 | - -> 1.21 | entry-date clustered (entry_date) | RETIRED |
| `COPPER_GOLD_RATIO_MR` | 2 | 2 | 1 -> 2 | - -> 0.31 | entry-date clustered (entry_date) | RETIRED |
| `TREASURY_DURATION_MOMENTUM` | 2 | 2 | 1 -> 2 | - -> -1.04 | entry-date clustered (entry_date) | RETIRED |

### Trade-level t withheld (n < 30; t and status unchanged)

| id | n | t | t_iid | status (unchanged) |
|---|---|---|---|---|
| `CM-03` | 27 | 2.98 | 2.98 -> - (withheld) | ACCUMULATING |
| `EQUITY_BB_BREAKOUT` | 27 | 0.87 | 0.87 -> - (withheld) | ACCUMULATING |
| `BH-TLT` | 25 | 0.40 | 0.40 -> - (withheld) | ACCUMULATING |
| `BH-ES` | 25 | 2.59 | 2.59 -> - (withheld) | ACCUMULATING |
| `BH-IEF` | 25 | 0.55 | 0.55 -> - (withheld) | ACCUMULATING |
| `CH-C2` | 25 | 4.23 | 4.23 -> - (withheld) | ELIMINATED |
| `FU-02` | 22 | -5.59 | -5.62 -> - (withheld) | ACCUMULATING |
| `CH-B4` | 22 | 2.44 | 2.44 -> - (withheld) | ELIMINATED |
| `BOND_TLT_TREND` | 21 | 1.03 | 1.03 -> - (withheld) | ACCUMULATING |
| `CH-C1` | 17 | 1.03 | 1.03 -> - (withheld) | ELIMINATED |
| `HERMES-08` | 15 | 1.47 | 2.69 -> - (withheld) | ACCUMULATING |
| `OP-02-PROXY` | 15 | -0.81 | -0.81 -> - (withheld) | OBSERVE |
| `FU_NQ_TREND` | 14 | 3.23 | 3.23 -> - (withheld) | ACCUMULATING |
| `CR-02` | 13 | 0.71 | 0.75 -> - (withheld) | ACCUMULATING |
| `BH-SPY` | 12 | 3.16 | 3.16 -> - (withheld) | ACCUMULATING |
| `BH-QQQ` | 12 | 2.77 | 2.77 -> - (withheld) | ACCUMULATING |
| `BH-NVDA` | 12 | 2.84 | 2.84 -> - (withheld) | ACCUMULATING |
| `BH-MSFT` | 12 | 3.18 | 3.18 -> - (withheld) | ACCUMULATING |
| `BH-GLD` | 12 | 1.99 | 1.99 -> - (withheld) | ACCUMULATING |
| `BH-BTC` | 12 | 1.52 | 1.52 -> - (withheld) | ACCUMULATING |
| `FU_ES_TREND` | 11 | 2.85 | 2.85 -> - (withheld) | ACCUMULATING |
| `EQUITY_EARNINGS_GAP_FADE` | 9 | 0.31 | 0.31 -> - (withheld) | ACCUMULATING |
| `EQUITY_RSI35_HOLD30_SMA` | 8 | 0.88 | 0.88 -> - (withheld) | ACCUMULATING |
| `T-EQUITY-01` | 3 | - | 0.33 -> - (withheld) | OBSERVE |
| `T-ETF-01` | 2 | - | -17.89 -> - (withheld) | OBSERVE |
| `T-FOREX-04` | 2 | - | -3.18 -> - (withheld) | OBSERVE |

237 row(s) also publish `distinct_entry_dates` for the first time (the field the review hub never carried).

