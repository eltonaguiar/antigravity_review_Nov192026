# HYPOTHESES - R6-01 VIX futures term structure / roll yield (written BEFORE any run)

Binding: ROUND6_PREREG.md (amends ROUND3/4/5_PREREG.md, PROTOCOL.md). Verbatim rows follow.

```Source: reviews/BLOCKERS_NEO.md (neo-unblocked data). Same amendments as ROUND3/4/5_PREREG.md (deciding benchmark with costs, T-bill cash from data_fred\DTB3.csv lagged one business day, expanding folds,
21-day embargo, causality + cash + cost unit tests, block bootstrap >= 2000, report z = Sharpe-diff / bootstrap SE).
PROGRAM MULTIPLICITY: 242 (rounds 1-5) + 16 new = N=258; Bonferroni two-sided z = 3.7270 (per-trial alpha 0.0001938, recomputed).
LABELS (clarified 2026-12-14, see PROMOTED_DEFINITION.md): PASS = protocol bar AND z >= 3.727; protocol-bar-only = CANDIDATE-EXPLORATORY; neither is 'promotion' in the audit team's pipeline. Nothing here is submitted to that pipeline

## R6-01 VIX FUTURES TERM STRUCTURE / ROLL YIELD (6 trials) - the first test on a REAL term structure
Data (fetch through BrowserOS neo from a www.cboe.com tab; non-expiry dates 403 so compute the expiry calendar; one CSV per expiry): https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_<YYYY-MM-DD>.csv, 2013-2026
(~170 expiries); spot VIX = data_fred\VIXCLS.csv; cash = DTB3. Cache under data_cboe\ with SHA-256 and the list of expiries that failed. Build a daily M1..M4 curve (days to expiry known from the expiry date), constant-maturity splice with explicit roll rule
(roll at M1 expiry; no look-ahead: day t signal uses settle at t-1; trade at settle t, i.e. one-day lag; contract settle prices are the executable proxy).
Strategies (long-only exposure to the SHORT-vol carry is the classic one; also the long side as a hedge test): V1 short M1 when (M2-M1)/M1 > 0 else T-bill; V2 short M1 when M1 > spot VIX (contango vs spot) else T-bill; V3 same as V2 with a position cap 50% notional;
V4 short M1 when contango AND VIX < its 252-day median; V5 always short M1 (reference, full tail); V6 long M1 when backwardation (M2-M1)/M1 < -0.03 else T-bill. Cost 1 tick-equivalent: 0.05 vol points per side on M1 (also 2x); margin ignored but report max drawdown and WORST DAY.
Benchmark: T-bill (a vol-carry strategy has no equal-weight analogue) AND SPY buy-and-hold; decide on EXCESS-OVER-CASH Sharpe with CI and z; additionally require maxDD <= 50% (a short-vol strategy that survives only by luck must show its tail: report Feb-2018 and Mar-2020 separately, and the share of total PnL from the best 10 days).
Kill rules (fire when WORSE): excess Sharpe < 0.5, OR CI lower bound <= 0, OR worst single day < -30%, OR maxDD > 50%, OR 2x-cost Sharpe < half of 1x, OR positive in < 3/5 folds. Report the opposite sign only as sensitivity.
```

## Implementation choices (fixed now, before run)
- Data: 168 monthly VX files 2013-01..2026-12 fetched from a www.cboe.com tab via neo (0 failed, 174 requests; 6 expiries sat one day before the Wednesday estimate = holiday shifts). SHA-256 in data_cboe/MANIFEST.json. Spot VIX = data_fred/VIXCLS.csv (ffill past only); cash = DTB3 (rate/100/252, lagged one business day); SPY = data_ohlcv/SPY_ohlcv.csv adjclose.
- Curve on date s: contracts with expiry > s (strictly), sorted by expiry -> M1..M4 settle. Expiry-day final settle is never used as M1. CM30 (30-calendar-day constant maturity from M1/M2 by days to expiry) is built and tested but NOT traded. Sample starts at the first date with M1..M4 all present.
- Timing: signal from curve at s; trade at settle of the NEXT trading date t (s = t-1, as in the pre-reg: day t signal uses settle t-1, trade at settle t); the position earns from settle t to settle t+1. So the weight earning on day d is signal(d-2).
- Held contract: M1 as of the trade date t (first expiry > t), held to t+1 <= its expiry. Roll at M1 expiry: contract change at trade date charges close+open.
- Exposure = fraction of equity as notional of VX futures (short = negative). Day return = w * (F_d - F_t)/F_t on the held contract + cash - cost. Cash accrues on all equity (collateral/margin ignored, per pre-reg). A missing settle for the held contract on either date -> contract return 0, counted and reported. Day return floored at -100%; equity 0 absorbs (ruin flagged).
- Weights: V1 -1 if (M2-M1)/M1>0 else 0. V2 -1 if M1>VIX_s else 0. V3 = 0.5 x V2 (cap 50% notional). V4 -1 if M1>VIX_s and VIX_s < median of the last 252 VIXCLS obs through s else 0. V5 always -1. V6 +1 if (M2-M1)/M1 < -0.03 else 0.
- Cost: 0.05 vol points per side per contract traded, charged as 0.05/F_t x |traded notional weight| (roll = |w_old|+|w_new|); 2x = 0.10. Base cost on turnover only; no cost on cash.
- Decision metric: Sharpe of daily (strategy - cash) x sqrt(252), stationary-free circular block bootstrap (block 20d, 3000 resamples, seed 1): CI = 2.5/97.5 pct of resampled excess Sharpe, SE = bootstrap std, z = Sharpe/SE (excess-over-cash vs zero; also required z >= 3.727). SPY B&H excess Sharpe and strategy minus SPY Sharpe diff reported as secondary.
- Folds: the sample is cut into 6 equal calendar-length-by-days chunks; folds = chunks 2..6 as test, training expanding (no parameter is fitted, so nothing is selected; 21-day embargo is moot and stated). "Positive" = fold excess-over-cash mean daily return > 0.
- maxDD from compounded equity; worst day = min daily total return; Feb-2018 = 2018-01-26..2018-02-28, Mar-2020 = 2020-02-14..2020-03-31 (cumulative return of the window and worst day within); best-10-days share = sum of the 10 largest daily returns / sum of all daily returns (arithmetic, total PnL).
- Verdict: any kill rule fires -> NO-IMPROVEMENT; none fire -> protocol bar met = CANDIDATE-EXPLORATORY; plus z >= 3.727 -> PASS. Kill: excess Sharpe < 0.5, CI lo <= 0, worst day < -30%, maxDD > 50%, 2x Sharpe < 0.5 x 1x Sharpe, folds positive < 3/5. V5 is reference (labelled, still evaluated). N = 6 trials, no selection, none added later.
