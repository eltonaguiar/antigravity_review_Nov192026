# Own-universe benchmark gate

Generated 2026-12-07 from `C:/Users/zerou/diag/tournament/investigation/deepdive_v2/ledgers`.

## Headline

- Rows tested: **163**
- Fail their own buy-and-hold: **123 (75.5%)**
- Median excess: **-12.84 pp/yr**
- Beat it by more than +10 pp/yr: 24

## By asset class

| Class | Rows | Pass | Fail | Median excess pp/yr |
|---|---|---|---|---|
| EQUITY | 32 | 2 | 30 | -50.20 |
| CRYPTO | 28 | 3 | 25 | -787.32 |
| ETF | 28 | 6 | 22 | -19.10 |
| BOND | 20 | 5 | 15 | -0.70 |
| FOREX | 18 | 5 | 13 | -0.45 |
| COMMODITY | 14 | 7 | 7 | -2.73 |
| FUTURES | 9 | 4 | 5 | -9.22 |
| PENNY | 6 | 4 | 2 | +38.44 |
| MEMECOIN | 5 | 1 | 4 | -117.92 |
| OPTIONS | 3 | 3 | 0 | +33.15 |

## Coverage

- Loaded: 163
- Skipped, older pair-trade schema (entry_date/exit_date, no entry_ts): 26
- Skipped, no usable prices: 23
- Skipped, too short or too few trades: 25

Old-schema ids are excluded from this test and must be assessed separately; they are listed in `census.old_schema_ids` in the JSON.

## Method warning

Returns are **additive** (sum of `net_pct` / years). They are deliberately not compounded: compounding a 4,412-trade sequence produces +204,848 %/yr, an artefact that makes every high-turnover strategy appear to win by construction.
