# HYPOTHESES - ROUND 5 CROSS-ASSET (written BEFORE any run). ROUND5_PREREG.md is binding.

## Verbatim from ROUND5_PREREG.md
- R_T = Faber trend filter: hold each constituent at weight 1/n (EW) only when its adjclose > its 210-trading-day simple moving average at the previous close, else that slot is T-bill; signal at close t, earn from t+1; evaluate monthly.
- R_V = volatility target: scale the EW portfolio's exposure by min(1, 15% / (annualised 20-day realised vol of the EW portfolio, lagged one day)); remainder T-bill; rebalance daily with cost on |change in exposure|.
- CROSS-ASSET = SPY,EFA,EEM,TLT,IEF,LQD,GLD,DBC,VNQ,FXE (10 ETFs). 2 rules x 2 weightings (EW, inverse-vol) = 4 studies. Program N = 242; Bonferroni two-sided z = 3.7108.
- (B1) base portfolio monthly-rebalanced WITH 5bp cost, T-bill cash. (B2, DECIDES) matched-vol static blend: constant w in B1 + (1-w) T-bill, w = overlay realised vol / B1 realised vol over the TRAIN portion of each expanding fold, applied to test.
- OBJ-S: net Sharpe diff vs B2, bootstrap CI and z; PASS only if full-period z >= 3.7108 AND CI excludes 0 in BOTH (a),(b) AND >=3/5 folds positive AND survives 2x cost; protocol bar only = CANDIDATE-EXPLORATORY. Kill: diff < 0 in either period.
- OBJ-R: RISK-OVERLAY-CANDIDATE only if in BOTH (a),(b): P(maxDD shallower than B2) >= 0.95 (paired bootstrap), overlay CAGR >= 0.95 x B2 CAGR, and survives 2x cost. Kill: overlay maxDD deeper than B2 in either period.
- Never alpha, never promoted. Cash = DTB3 lagged one business day. Local files only.

## Implementation details (fixed now)
- Data: data_ohlcv\<SYM>_ohlcv.csv adjclose daily returns; all 10 files present (VNQ, FXE included; nothing dropped). Common start = FXE/DBC era (DBC 2006-02-06). Rows begin at the first common date; SMA210 / vol60 need warm-up, so the evaluated sample starts at common-start + 228 rows (210 SMA + 20 vol window for R_V), i.e. late 2006/early 2007; this is >= 2004-01-02.
- Timing: decision at close t uses data through close t, trade at close t, earn from t+1. Cost 5bp per side on sum|target - drifted weights| of risky legs (no cost on cash); stress 2x = 10bp.
- Base weights (month-end): EW = 1/10; IV = (1/std of last 60 daily returns), normalised to sum 1. B1 = base weights set at month-end, drifting between. R_T target = base_w * 1[adj > SMA210] at month-end (rest cash). R_V target = exposure * (B1 weights post-rebalance, drifting) each day; exposure = min(1, 0.15/(std20 of B1 gross daily returns * sqrt(252))), cost on all resulting trades.
- B2: 5 expanding folds (35% initial train, 5 equal test blocks, 21-day embargo); per fold w = std(overlay train)/std(B1 train) (cap 1), test = w*B1 + (1-w)*cash. No extra cost on the daily blend (favours B2).
- (c) = concatenated OOS test folds. Sub-periods (a),(b) = sample split at the midpoint (whole-period metrics, 20-day block bootstrap, 2000). B2 weight for (b) is from (a) (train only). B2 for (a) has no earlier data, so w is estimated in-sample on (a): this favours B2 (conservative against the overlay) and is flagged. Also side tables: pre-2010 / 2010+ split and 2007-2009 crisis window (2007-10-09..2009-03-09). Pre-2010 coverage is short (~3 years).
- P(dd shallower) = fraction of paired 20-day block bootstrap resamples where overlay maxDD > B2 maxDD. Folds positive = fold Sharpe(overlay) > fold Sharpe(B2).
- Side benchmark: 60% SPY / 40% IEF monthly rebalanced, 5bp (not a trial).
- Trials: 4 (EW-T, EW-V, IV-T, IV-V). Helpers reused (copied patterns, imported unmodified) from commodity_futures\round4\lowvol_lib.py.
