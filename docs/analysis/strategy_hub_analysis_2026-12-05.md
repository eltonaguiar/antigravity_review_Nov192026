# Strategy Hub Analysis — 2026-12-05

## 1. Backtest Performance by Asset Class

Aggregated statistics across **284 strategies** from the per-asset-class backtest.

| Asset Class | Strategies | Backtest Trades | Win % | Mean Net (%) | Net P&L (%) |
|---|---:|---:|---:|---:|---:|
| BOND | 34 | 3 603 | 45.71 | 0.0249 | 89.61 |
| COMMODITY | 24 | 3 934 | 49.21 | 0.5005 | 1 969.14 |
| CRYPTO | 46 | 7 665 | 44.57 | 1.7530 | 13 437.05 |
| EQUITY | 45 | 5 580 | 55.61 | 1.1159 | 6 226.86 |
| ETF | 36 | 7 542 | 57.52 | 0.7988 | 6 024.36 |
| FOREX | 31 | 11 899 | 49.70 | −0.0059 | −69.72 |
| FUTURES | 21 | 26 021 | 46.82 | 0.0674 | 1 754.69 |
| MEMECOIN | 15 | 454 | 52.86 | 2.8945 | 1 314.12 |
| OPTIONS | 16 | 1 098 | 50.82 | 0.1402 | 153.93 |
| PENNY | 16 | 485 | 33.81 | −2.7529 | −1 335.15 |

### Key Findings

- **Positive net P&L (mean and cumulative):** Crypto, Equity, ETF, and Memecoin all show positive mean-net per trade and large positive cumulative net P&L. Crypto leads with a net P&L of **+13 437.05 %** across 46 strategies and 7 665 trades. Equity (+6 226.86 %) and ETF (+6 024.36 %) follow, while Memecoin posts the highest per-trade mean net at **+2.8945 %** (net P&L +1 314.12 % across 15 strategies and 454 trades).
- **Net-negative classes:** Forex and Penny are the two asset classes with negative net P&L. Penny is the worst performer, losing **−1 335.15 %** net with a mean net of **−2.7529 %** per trade and a 33.81 % win rate (the lowest in the set). Forex is marginally negative, with a mean net of **−0.0059 %** and a net P&L of **−69.72 %** across 31 strategies and 11 899 trades.
- **Bond — near breakeven per trade:** Bond has a mean net of **0.0249 %** (essentially zero per trade) and a cumulative net P&L of **+89.61 %**. The gross P&L is **−7.75 %**, indicating that costs (estimated 108.29 %) more than offset the small gross loss, leaving a modest net gain driven by fee structure rather than trade edge.

## 2. Data-Quality Audit Results

Source: `strategies_dashboard_data_quality.json` (generated 2026-12-05 18:00 UTC).

### 2.1 Strategy Count & Row Match

| Check | Result |
|---|---|
| Total strategies (JSON) | **284** |
| HTML strategy rows | **284** |
| Row match (HTML vs JSON) | **OK** — 284 = 284 |
| Duplicate strategy IDs | **OK** — all 284 unique |

### 2.2 Status Distribution

Counts are identical in JSON and HTML (`data-status` attributes).

| Status | Count |
|---|---:|
| ELIMINATED | 82 |
| ACCUMULATING | 69 |
| CANDIDATE | 67 |
| BLOCKED_ON_DATA | 34 |
| OBSERVE | 21 |
| GATE | 4 |
| RETIRED | 7 |
| **Total** | **284** |

All seven statuses are members of the allowed set. `PROVEN` and `FORWARD` are valid enum values but unused in the current dataset.

### 2.3 Hold-Period Backfill Gap

- **70 strategies** are missing the `hold` (holding-period) field.
- Examples flagged: `PC-01`, `PC-11`, `FX-01`.
- Severity: **medium** — the gap impacts horizon classification for the affected strategies.
- All other required fields (28 in total) are present; numeric fields (`evidence.n`, `cost_bps_rt`, gross/net trade values) and ISO-8601 date fields (`last_marked_at`) all pass validation.

### 2.4 Other Checks

| Check | Result |
|---|---|
| Status-value validity | OK |
| Numeric fields | OK |
| ISO-8601 date fields | OK |
| UX elements (pos/neg counters, ext-class, freshness pill, as-of tooltip) | OK |

## 3. Methodology

All backtest statistics in §1 are **aggregated from the `evidence.trades` array** of each strategy entry in `strategies_hub.json`. The per-asset-class rollup in `backtest_by_asset_class.json` sums `total_backtest_trades`, computes `win_rate_pct` from winning/total trades, and derives `mean_net_pct` and `net_pnl_pct` from per-trade net returns. The data-quality figures in §2 come from the dashboard audit in `strategies_dashboard_data_quality.json`, which cross-checks the JSON strategy list against the rendered HTML dashboard.