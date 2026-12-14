# Critique round 2: real T-bill rates, the block-bootstrap test, and a research sweep

**2026-12-14** · paper only.

Three follow-ups on the first critique round, all data-free and runnable on the existing panels.

## 1. The flat 4% cash rate was replaced with real T-bill yields

All three models independently said the flat 4%/yr cash yield was the wrong assumption: T-bills paid
near 0% in 2020-21 and ~4-5% in 2023-26, averaging 2.9% over the window (FRED DGS3MO, 2,073 daily
observations, committed as `data/fred_dgs3mo.csv`). They estimated flat 4% flattered a strategy
averaging ~0.8x exposure by +1.5pp cumulative (~+2.5-3.5pp once the exposure-to-rate covariance is
counted).

Result (`docs/leverage_frontier_real_rf.json`): COMMODITY dominance is unchanged — 4 configurations
still dominate, CAGR 14.23-14.61% vs 14.18% holding at drawdown -33.8% vs -48.6%. Mean realised rf
is 2.88%/yr, and the effect of going from flat 4% to real rates is small and in the strategy's
favour, because the strategy spends much of its life above 1.0x leverage and pays rf+100bps on the
borrowed part.

## 2. The missing statistical test: paired stationary block bootstrap

ChatGPT and Gemini both named the same test for a max-drawdown claim: a paired stationary block
bootstrap (Politis-Romano, mean block 20 trading days, 10,000 resamples, one shared index applied
to strategy and hold so the pairing is preserved). Implemented as `tools/mdd_block_bootstrap.py`,
`docs/block_bootstrap.json`.

| class | P(drawdown shallower) | P(CAGR higher) | P(dominates) | drawdown diff pp [95% CI] |
|---|---|---|---|---|
| COMMODITY (cap 1.5, target 0.20) | 0.921 | 0.509 | **0.493** | +6.5 [-2.3, +16.7] |
| FUTURES | 1.000 | 0.071 | 0.071 | +18.8 [+9.9, +31.9] |
| CRYPTO | 1.000 | 0.064 | 0.064 | +56.5 [+41.9, +69.1] |
| EQUITY | 1.000 | 0.018 | 0.018 | +14.7 [+8.6, +22.9] |
| ETF | 1.000 | 0.091 | 0.091 | +19.5 [+7.2, +34.0] |
| FOREX | 0.319 | 0.659 | 0.286 | +0.1 [-0.1, +0.9] |
| BOND | 0.384 | 0.084 | 0.069 | 0.0 [-1.7, +1.5] |

**The honest read of the one dominance result**: the drawdown reduction is positive in 92% of
resamples but its 95% CI includes zero, and the joint probability of dominating is 0.493 — a coin
flip. COMMODITY's dominance is a point-estimate statement that does not survive resampling yet.
This is what the pre-registered forward slot is for.

(A bug worth recording: the first run reported P(dominates) ~0.99 for six classes. Cause: the
pre-2020 zero-padded rows were kept in the series, so the bootstrap resampled 5,400 days instead of
1,730 and blocks of zeros dominated. Fixed by restricting to the OOS window after taking the
per-symbol panel; the frontier numbers reproduced exactly afterwards.)

## 3. Is the 5-feature OLS vol forecast adding anything? (matched-vol static blend)

AI Studio's Q5: comparing a ~0.8x strategy against 1.0x buy-and-hold confounds dilution with timing.
Build `R_static = w~*R_hold + (1-w~)*rf` with `w~ = sd(strategy)/sd(hold)`, zero turnover, and compare
(`tools/static_vol_ablation.py`, `docs/static_vol_ablation.json`).

| class | w* | strategy SR | static blend SR | naive 20d vol SR | strategy DD | static DD |
|---|---|---|---|---|---|---|
| COMMODITY | 0.82 | 0.717 | 0.655 | 0.712 | -33.8 | -40.9 |
| CRYPTO | 0.17 | 1.068 | **1.198** | 1.076 | -18.7 | -18.4 |
| FUTURES | 0.34 | 1.288 | 1.242 | **1.426** | -10.2 | -9.5 |
| EQUITY | 0.51 | 1.210 | **1.227** | 1.204 | -16.8 | -16.5 |
| ETF | 0.43 | 0.812 | **0.898** | 0.862 | -14.6 | -18.0 |
| FOREX | 0.99 | 0.181 | 0.164 | 0.069 | -5.3 | -5.2 |
| BOND | 0.97 | 0.002 | 0.044 | -0.034 | -25.5 | -24.7 |

Two findings: (a) in COMMODITY the timed strategy does beat its matched-vol static blend on both
Sharpe and drawdown — timing adds to dilution there; (b) a parameter-free 20-day trailing-vol scaler
matches the 5-feature OLS almost exactly in COMMODITY (0.712 vs 0.717) and beats it in FUTURES
(1.426 vs 1.288). The OLS forecast is not earning its complexity.

## 4. What the models said about the data gaps

- **Futures term structure / carry** (the highest-value missing signal): no free, maintained source
  remains. CME `/ftp/settle/` retired April 2024; EIA NYMEX RCLC1-4 / RNGC1-4 stopped updating
  April 5 2024; Nasdaq CHRIS is frozen. AI Studio found one live exception: Cboe VIX futures full
  curve at `cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_{YYYY-MM-DD}.csv`
  — a single product, so not a cross-asset carry dataset. Verdict: genuine data gap, not a modelling
  gap.
- **Perp funding history** (free, live): Binance `GET fapi.binance.com/fapi/v1/fundingRate`
  (max 1,000 rows/call, 500 req/5min), Bybit v5 `GET api.bybit.com/v5/market/funding/history`
  (200 rows/call, paginate on both timestamps). These are immediately usable.
- **Treasury curve / roll-down**: official XML feed at
  `home.treasury.gov/.../pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={YYYY}`, no
  key. Caveat: par yields, not zeros — bootstrap the curve before computing roll-down.
- **CFTC COT**: Socrata JSON API, no auth: `publicreporting.cftc.gov/resource/6dca-aqww.json`
  (legacy futures only), `72hh-3qpy` (disaggregated), `gpe5-46if` (financial futures).
- **Cross-sectional book**: not worth running on 2-9 symbols per class; all three put the minimum at
  20-30 names per class (or 30-40 for a vol-normalised pooled book). Smallest valid addition: ~20-25
  liquid ETFs or ~25 liquid USD-M crypto perps on one class first.

## Cross-check against the other lanes

A parallel lane's Round 8 (`notes/2026-12-14/hermes-perclass-dsr-round8`) deflated each class's
best discovery result against that class's own trial family: NO_CLASS_PROVEN, with COMMODITY's
champion DSR 0.21 (N=36, OOS SR 1.953 vs null-max 2.150); KILO's per-class sweep reported 0 PASS
out of ~23 pre-registered studies. Those tests deflate **return** Sharpe against best-of-N; ours
measures **drawdown dominance** and sampling noise conditional on a fixed config. They agree: the
return edge is not proven anywhere, and our own bootstrap now puts the COMMODITY drawdown claim at
P(dominates)=0.493. No contradiction, and our leverage-frontier selection over a grid is the same
multiplicity the DSR lane is designed to catch — so the COMMODITY claim should be read with that in
mind.

## Files added this round

- `data/fred_dgs3mo.csv` (FRED DGS3MO daily 3-month T-bill, 2019-01..2026-12-10)
- `tools/leverage_frontier.py` gains `--rf-mode fred`
- `tools/mdd_block_bootstrap.py`, `docs/block_bootstrap.json`
- `tools/static_vol_ablation.py`, `docs/static_vol_ablation.json`
- `tools/critique_impact.py`, `docs/critique_impact.json`, `docs/critique_impact.html`
- `analysis/critiques/research2_{chatgpt,gemini,aistudio}.md` and `analysis/research_brief2.md`
