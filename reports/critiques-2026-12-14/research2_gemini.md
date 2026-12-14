###### Gemini said

- **Q1 — Flat 4% vs. DGS3MO Cash Rate Bias**

  - **Direction:** Flattering.
  - **Magnitude:** At 0.8x average exposure (~0.2x average cash), a flat 4.0% vs. 2.9% average T-bill rate overstates cash yield by +1.1%/yr on the cash sleeve = **+22 bps/yr**, or **~+1.5 to +1.8 percentage points** cumulative over 7 years (compounded).
  - **Timing kicker:** Because vol-targeting cuts exposure (holds *more* cash) during high-vol crashes like 2020–2021 (when T-bills were ~0%) and levers up during calmer 2023–2025 markets (when T-bills were ~5%, making borrowing at rf+100 bps *more* expensive than 5%), the true flattering bias is likely larger—typically **+2.5 to +4.0 pp** cumulative depending on your exposure-to-rate correlation.
- **Q2 — Free Working Endpoints & Rate Limits**

  - **(a) Futures term structure / carry:** Truly free *historical* expired-contract chains are scarce (usually requires Databento/Norgate). For active front vs. second month:

    - Yahoo Finance JSON: `[https://query1.finance.yahoo.com/v8/finance/chart/](https://query1.finance.yahoo.com/v8/finance/chart/){ROOT}{M}{YY}.{EXCH}?interval=1d&range=2y` (e.g., `CLF27.NYM`, `CLG27.NYM`; front continuous is `CL=F`). Unofficial; throttle to ~1–2 req/s to avoid 429s.
    - Stooq CSV (front continuous only): `[https://stooq.com/q/d/l/?s=cl.f&i=d](https://stooq.com/q/d/l/?s=cl.f&i=d)` (strict undocumented daily IP hit limits).
  - **(b) Perpetual funding rate history:**

    - **Binance USDⓈ-M:** `GET [https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=](https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=){ms}&endTime={ms}&limit=1000` — max 1,000 rows/call, full history via `startTime` pagination; limit: **500 req / 5 min / IP** (shared with `/fapi/v1/fundingInfo`).
    - **Bybit V5:** `GET [https://api.bybit.com/v5/market/funding/history?category=linear&symbol=BTCUSDT&endTime=](https://api.bybit.com/v5/market/funding/history?category=linear&symbol=BTCUSDT&endTime=){ms}&limit=200` — max 200 rows/call, paginate backwards via `endTime`; public IP limit ~120 req/s.
  - **(c) Treasury yield curve / roll-down:**

    - **US Treasury XML:** `[https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=){YYYY}` (all tenors 1M–30Y, no key, no strict documented limit).
    - **FRED CSV (no key):** `[https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10](https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10)` (swap `DGS1MO` through `DGS30`; FRED JSON API is 120 req/min with a free key).
  - **(d) CFTC COT:**

    - **Socrata / Tyler API:** `[https://publicreporting.cftc.gov/api/v3/views/](https://publicreporting.cftc.gov/api/v3/views/){DATASET_ID}/query.json` (Legacy Futures-Only: `6dca-aqww`; Disaggregated Futures-Only: `72hh-3qpy`; TFF Futures-Only: `gpe5-46if`). Works without a key on a throttled shared pool; free Socrata App Token gives 1,000 req/hr.
- **Q3 — Cross-Sectional Market-Neutral Book on N = 2–9**

  - **Worth running within-class?** No. With 2–9 names, each leg holds 1–3 assets; idiosyncratic variance swamps the signal, and turnover costs destroy net Sharpe.
  - **Minimum N:** **20–30 symbols per class** for within-class cross-sectional (5–6 names per leg in quintiles), or **30–50+ symbols** for a pooled cross-asset universe.
  - **Smallest valid addition:** Pool all 7 classes into a single **vol-normalized cross-asset** cross-sectional book (if total N≥30), or expand just one liquid class—e.g., add 25–30 liquid US sector/country ETFs (or top 30 liquid crypto perps)—to test cross-sectional signals cleanly there first.
- **Q4 — Drawdown Test & Verdict for COMMODITY**

  - **Statistical test:** **Paired stationary block bootstrap** (Politis & Romano; 5,000–10,000 resamples, mean block length ~20 trading days) resampling (rstrat,t,rhold,t) jointly to preserve autocorrelation and cross-correlation, then computing the empirical one-sided p-value for MaxDDstrat−MaxDDhold>0.
  - **One-sentence verdict:** "COMMODITY delivers no statistically significant return edge over buy-and-hold (14.23% vs. 14.18% CAGR, paired t=−0.34), and its -33.8% vs. -48.6% max-drawdown reduction is a single-path point estimate that should be treated as unverified risk control until confirmed by a paired block-bootstrap test."
- **Q5 — Single Most Informative Next Analysis (Existing Data Only)**

  - **Naive vol-estimator ablation:** Replace the 5-feature OLS `predicted_vol` with a zero-fit **20-day trailing realized vol (or EWMA)** under the exact same `target_vol / vol` sizing, costs, and OOS window.
  - **Why:** It directly isolates whether your OOS Sharpe and drawdown gains come from genuine 5-feature vol-forecasting skill or purely from mechanical volatility targeting—immediately exposing OLS overfitting or post-2019 regime decay before you ingest new feeds.

Gemini is AI and can make mistakes.

Searching the web