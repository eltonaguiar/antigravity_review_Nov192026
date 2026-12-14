# R6-03 HYPOTHESES (written 2026-12-14 BEFORE any run). Binding: ..\ROUND6_PREREG.md. Verbatim row:

## R6-03 MUTUAL-FUND RANK PERSISTENCE (6 trials) - the cheapest of the five proposed tests (reviews/MUTUAL_FUNDS_COMPARISON.md); data_funds\*.csv (81 US mutual funds, Yahoo adjusted-close NAV, 1993+, fetched via neo)
SURVIVORSHIP CAVEAT BY DESIGN: only funds that still exist are present, which inflates persistence. THEREFORE a NULL is informative and a POSITIVE is NOT evidence (label it SURVIVORSHIP-BIASED even if it clears the bar; never PASS).
Monthly rebalance: rank funds on trailing return or trailing Sharpe over L in {12, 36} months (skip the most recent month); hold the top quintile EW for 1 month; variants: {return, Sharpe} x L{12,36} + {return} x L{6} + {Sharpe} x L{6} = 6 trials.
Also report the rank information coefficient (Spearman of past rank vs next-month return) with its t-stat and the top-minus-bottom spread. Benchmark that decides: EW of ALL funds in the universe, monthly-rebalanced, same fee treatment (adjusted-close is net of expense ratios already; no loads modelled - state it).
Kill: top-quintile net Sharpe minus EW Sharpe < 0.10 OR CI lower bound <= 0 OR < 3/5 folds. Report fund-level data quality (funds with < 5 years dropped; style/category mix; family concentration).

## Implementation details fixed now
- Data: data_funds\*.csv (ts,close,adjclose); adjclose -> month-end NAV (last trading day of month); monthly return r_k = P_k/P_{k-1}-1. Funds with < 5 years (60 months) of history dropped.
- Rebalance at end of month m: score uses r_{m-L}..r_{m-1} ONLY (month m, the latest, skipped). Return score = compounded; Sharpe score = mean/std of those monthly returns. Hold top quintile (ceil(n/5), n eligible funds at m,
  eligible = full L-month window available; min 10 eligible, else all cash) EW during month m+1. Weight at m earns r_{m+1}.
- Benchmark EW = all funds with a return in month m+1 and >=1 month history, EW monthly rebalanced, same cost. Cost: adjusted-close is net of expense ratios; NO loads modelled. Switching cost stress: 5bp/side on turnover (1x) and 10bp (2x) applied
  equally to strategy and EW (a modelling assumption, not a real load). Cash (< 10 eligible) earns DTB3 compounded monthly, lagged one business day.
- Walk-forward: 5 expanding folds from 35% of the monthly sample, 1-month embargo (the ~21d), best TRAIN Sharpe of the 6 variants per fold, pooled OOS; paired block bootstrap (6-month blocks, 2000), z = diff/SE vs 3.727 (N=258).
- Rank IC = monthly Spearman(score, next-month return) over eligible funds, mean, t = mean/(sd/sqrt(n)); top-minus-bottom quintile spread (EW, monthly mean). Per variant on the full sample and on the pooled OOS months of the chosen variants.
- Data-quality summary: counts, history lengths, start/end, gaps; style/category/family metadata is NOT in the files (only ticker), so mix/concentration is reported only as ticker-derived share-class suffix and is flagged as not computable otherwise.
- Label: any outcome that clears the protocol bar = SURVIVORSHIP-BIASED (never PASS); otherwise NO-IMPROVEMENT (informative null).
