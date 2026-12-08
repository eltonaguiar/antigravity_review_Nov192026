# Regime filter: transaction-cost survivability

Task `t_c342bca3` · generated 2026-12-08T00:20:09Z · schema `regime_filter_cost_survivability/v1`

## Answer

Transaction costs do not erase the filter's OOS edge over the unfiltered 3-asset portfolio: actual turnover averages 11.3%/month (not 80%), 10 bps/side costs 0.15%/yr, and breakeven is ~364 bps/side. The edge is therefore not cost-fragile, but it is regime-conditional (in-sample it lagged) and still trails SPY buy & hold, so no tradable alpha is established — for the prior regime reason, not for costs.

## Question

The filed regime-filter test (t_e977f189) concluded the filter is regime-conditional, not genuine, and its 3-asset OOS Sharpe (0.74) was **gross**. TLT is held out in 80% of OOS months, so this card asks whether the filter's edge survives transaction costs. The premise to test is not taken on faith: actual month-to-month traded notional is measured, not assumed.

## Reconstruction and cost model

- Panel: SPY, TLT, IEF, GLD, 2005-01-03 → 2026-12-03, 5515 daily bars / 262 monthly returns. Basis: back-adjusted close from the local panel; the series reproduces SPY's ~10.7%/yr total-return CAGR over 2005-2026, so dividends/coupons are capitalised, consistent with the filed 'adjusted closes'.
- monthly close-to-close; inverse-vol weights from trailing 12 monthly returns; 40% cap with iterative renormalisation; no leverage; 70/30 chronological split (IS 2005-02..2020-04, OOS 2020-05..2026-11); Sharpe rf=4%/yr.
- drop TLT when TLT close < 200d SMA OR TLT 12m return < 0 at the prior month-end; the dropped TLT weight is redistributed equally across the remaining assets (the filed method's convention).
- Costs: per-side cost charged on actual month-end traded notional sum_i |w_target,i - w_drift,i|, where w_drift is the within-month drifted weight; net monthly return = gross - traded_notional * bps/1e4. Sells and later buys are each charged, so a round trip costs 2x the per-side bps.
- Reproduction: the in-scope portfolio (filtered 3-asset) is reproduced to the filed fingerprint: stub-inclusive OOS Sharpe 0.736 vs filed 0.74 (CAGR 12.7 vs 13.1). The 4-asset rows are not reproduced exactly (filed 0.40 / -0.02; this rebuild 0.27 / 0.01) and are shown only for context. Primary analysis drops the 3-day December 2026 stub.

### Gross baseline (primary window, 2020-05 → 2026-11)

| portfolio | IS Sharpe (2005-04..2020-04) | OOS Sharpe | OOS CAGR % | OOS vol % | max DD % |
|---|---|---|---|---|---|
| flat 4-asset | 0.64 | 0.01 | 3.7 | 9.2 | -20.6 |
| filtered 4-asset | 0.63 | 0.27 | 6.2 | 8.7 | -16.3 |
| flat 3-asset | 0.63 | 0.31 | 7.0 | 11.2 | -23.0 |
| filtered 3-asset | 0.59 | 0.72 | 12.6 | 11.9 | -17.0 |
| SPY buy & hold | 0.34 | 0.83 | 16.7 | 15.2 | -23.9 |

The filter's IS record is the tell: on the 2005–2020 bond bull it **lagged** the unfiltered portfolio (0.59 vs 0.63 Sharpe). Its OOS advantage is a change of regime, not a persistent effect.

TLT is dropped in 63/79 OOS months (79.7%), across 11 exit/re-entry transitions. Actual traded notional averages 11.33%/month (136.0% annualised, 68.0% conventional half-sum turnover), peaks at 78.18% in transition months, and averages 55.22% in the transition months themselves. The 80% figure is the share of months TLT is *held out*, not 80% notional turnover every month.

## Cost sweep (OOS)

| cost (bps/side) | filt_3 Sharpe | filt_3 CAGR % | drag %/yr | flat_3 Sharpe | filter ΔSharpe | filt_3 − SPY |
|---|---|---|---|---|---|---|
| 0 | 0.72 | 12.6 | 0.00 | 0.31 | +0.41 | -0.11 |
| 1 | 0.72 | 12.5 | 0.02 | 0.31 | +0.41 | -0.11 |
| 2 | 0.72 | 12.5 | 0.03 | 0.31 | +0.41 | -0.11 |
| 5 | 0.72 | 12.5 | 0.08 | 0.30 | +0.41 | -0.11 |
| 10 | 0.71 | 12.4 | 0.15 | 0.30 | +0.41 | -0.12 |
| 15 | 0.71 | 12.3 | 0.23 | 0.30 | +0.41 | -0.12 |
| 25 | 0.69 | 12.2 | 0.38 | 0.30 | +0.40 | -0.14 |
| 40 | 0.68 | 12.0 | 0.60 | 0.29 | +0.39 | -0.15 |
| 50 | 0.67 | 11.8 | 0.75 | 0.28 | +0.38 | -0.16 |
| 75 | 0.64 | 11.4 | 1.13 | 0.27 | +0.37 | -0.19 |
| 100 | 0.61 | 11.1 | 1.50 | 0.26 | +0.35 | -0.22 |
| 150 | 0.56 | 10.3 | 2.24 | 0.23 | +0.32 | -0.28 |
| 250 | 0.44 | 8.8 | 3.72 | 0.18 | +0.26 | -0.39 |
| 400 | 0.27 | 6.6 | 5.92 | 0.11 | +0.15 | -0.57 |

## Breakeven

- Filter's incremental OOS Sharpe vs the unfiltered portfolio reaches zero at **363.5 bps/side** (economic breakeven on the return advantage: 377.0 bps/side). Liquid SPY/TLT/GLD ETF spreads are ~1–3 bps; 10 bps is a conservative all-in assumption and 25–50 bps a stressed one.
- SPY buy & hold is never matched, at any non-negative cost: gross filt_3 Sharpe already trails SPY (0.72 vs 0.83).

### Task-premise stress: fixed 80%/month turnover

| assumed turnover | cost (bps/side) | filt_3 net Sharpe | filt_3 net CAGR % | drag %/yr |
|---|---|---|---|---|
| 40%/month | 10 | 0.68 | 12.0 | 0.48 |
| 40%/month | 25 | 0.62 | 11.2 | 1.20 |
| 40%/month | 50 | 0.52 | 9.9 | 2.40 |
| 80%/month | 10 | 0.64 | 11.5 | 0.96 |
| 80%/month | 25 | 0.52 | 9.9 | 2.40 |
| 80%/month | 50 | 0.32 | 7.3 | 4.80 |

Even the pessimistic 80%/month reading does not reverse the ordering: costs are a drag, not the killer.

## Reconstruction robustness

| rebuild variant | OOS gross Sharpe | OOS gross CAGR % | OOS net Sharpe @10bps | OOS net CAGR % @10bps |
|---|---|---|---|---|
| filed_basis_monthly_vol_equal_redistribution | 0.72 | 12.6 | 0.71 | 12.4 |
| cap_respecting_recomputed_on_remaining | 0.61 | 10.6 | 0.60 | 10.4 |
| daily_252d_vol_equal_redistribution | 0.70 | 12.3 | 0.69 | 12.1 |
| no_cap_monthly_vol_equal_redistribution | 0.72 | 12.5 | 0.71 | 12.4 |

### Execution lag (10 bps, daily simulation)

| signal → execution | OOS net Sharpe | OOS net CAGR % |
|---|---|---|
| first-session close (+0d) | 0.70 | 12.7 |
| +1 trading day(s) | 0.68 | 12.4 |
| +2 trading day(s) | 0.66 | 12.2 |

A one- to two-day implementation delay costs ~0.02–0.04 Sharpe; it does not change the answer.

### Year-by-year gross return advantage of filt_3 over flat_3 (pp)

| year | advantage pp |
|---|---|
| 2020 | +3.1 |
| 2021 | +5.9 |
| 2022 | +10.6 |
| 2023 | +4.8 |
| 2024 | +4.3 |
| 2025 | +6.8 |
| 2026 | -1.3 |

## Bootstrap (12-month blocks, 4,000 resamples)

- 0 bps: filt_3 net Sharpe 95% CI [0.101, 1.869]; flat_3 CI [-0.462, 1.374].
- 5 bps: filt_3 net Sharpe 95% CI [0.096, 1.855]; flat_3 CI [-0.464, 1.371].
- 10 bps: filt_3 net Sharpe 95% CI [0.091, 1.843]; flat_3 CI [-0.467, 1.368].
- 25 bps: filt_3 net Sharpe 95% CI [0.077, 1.816]; flat_3 CI [-0.475, 1.359].
- 50 bps: filt_3 net Sharpe 95% CI [0.061, 1.773]; flat_3 CI [-0.488, 1.344].
- filt_3 − flat_3 at 10 bps: mean 0.42%/month, t(iid) = 2.92, t(NW lag 3) = 3.0, mean 95% CI [0.149, 0.699]%/month, Sharpe-difference 95% CI [0.268, 0.689].

## Verdict

**The card's conditional is not triggered: the edge does not disappear after transaction costs.** Actual traded notional averages 11.33%/month, not 80%; at a conservative 10 bps/side the cost drag is 0.15%/yr and filt_3 still nets Sharpe 0.71 / CAGR 12.4%. The filter's incremental Sharpe over the unfiltered portfolio moves only from +0.41 to +0.41, and breakeven is ~363.5 bps/side. Even the literal 80%/month turnover premise needs ~50 bps/side before net Sharpe (0.32) falls back to the unfiltered portfolio's gross level. Execution lags of 1–2 days cost ~0.02–0.04 Sharpe. Cost is not the killer here.

What the cost test does establish is narrower than 'alpha': the filter's OOS advantage over the unfiltered portfolio is real inside this window (+0.41 Sharpe; mean +0.42%/month, NW t = 3.0; Sharpe-difference 95% CI [0.268, 0.689]) and it survives ordinary costs. But it is a regime effect, not a persistent edge: in-sample (2005–2020, bond bull) the same filter **lagged** the unfiltered portfolio (0.59 vs 0.63 Sharpe), TLT is held out in 79.7% of OOS months, and the portfolio still trails SPY buy & hold on Sharpe (0.72 vs 0.83) and CAGR (12.6% vs 16.7%).

**Verdict: costs do not disqualify the filter, so do not record a cost-driven failure. No tradable alpha is established for the prior reason, which survives the cost check: the filter is a TLT trend-timing overlay whose OOS advantage is earned while TLT is below trend (80% of months), and it does not beat the passive SPY benchmark. Cost survivability is a necessary condition it passes; it is not positive evidence of alpha.**
