# HYPOTHESES (Round 5, equity_bond lane) - written BEFORE any run
Binding spec: ../../ROUND5_PREREG.md (copied by reference; rules R_T, R_V fixed, no grid, no retuning). Amendments of ROUND3 (1,3,5,7), ROUND4, PROTOCOL apply.
Studies (6, each one fixed config): {EQUITY: SPY QQQ IWM EFA EEM; EQUITY_SECT: XLF XLE XLK XLV XLU XLP XLY XLI XLB; BOND: TLT IEF LQD AGG TIP} x {R_T, R_V}.
Program N=242, Bonferroni two-sided z=3.7108. Costs/side: equity 5bp, bond 3bp; 2x stress. Cash = DTB3 (rate/100/252, lagged 1 business day).
R_T = Faber: slot i weight 1/n iff adjclose_i > SMA210(adjclose_i) at the decision close, else T-bill; decision on last trading day of month, effective next day; weights drift between decisions.
R_V = exposure e_d = min(1, 0.15/(sqrt(252)*std20(EW-portfolio daily return through d-1))); asset weights = e_d x (B1 monthly-rebalanced EW composition at start of day d); remainder T-bill; retargeted daily, cost on risky |dw|.
  The "EW portfolio" whose vol is measured = daily-return of B1 gross (monthly rebalanced EW).
## Implementation details (fixed now)
- Returns from adjclose pct_change. Study start = max(first common date, 2004-01-02), then the first date where all SMA210 / vol20 inputs exist (indicators are computed on the full prior history; the evaluation window begins at the first date every study series is defined - stated per study).
- Timing: weight for day d uses only data through close d-1 (signal at close t, earn from t+1). Trading cost charged on day d: cost * sum|target_risky - drifted_risky|; cash leg switches cost nothing.
- B1: monthly-rebalanced EW, class cost, T-bill cash (always 100% invested in risky).
- B2 (decides): static blend w*B1 + (1-w)*T-bill. w = std(overlay)/std(B1) on TRAIN data only, capped to [0,1], cost c*|dw| on w changes.
  (c) full period: w re-estimated each month from all data through the prior month-end (expanding train, min 252 obs); evaluation starts after 252-day burn-in.
  (a),(b): same causal B2, sliced to the period (identical date set for overlay, B1, B2).
  Folds (protocol): 5 expanding folds on the 35%-65% test part, 21d embargo; per fold w from the train portion [start, fold_start-21d], applied on the test portion; folds-positive = per-fold Sharpe(overlay) > Sharpe(B2).
- Metrics: Sharpe (mean/sd*sqrt252 of net daily returns, protocol convention), CAGR, maxDD, Calmar, turnover/yr, cost drag (CAGR gross - net), time in market (sum risky weight), worst 20d return, skew; bear windows 2007-2009 (2007-10-01..2009-06-30 maxDD) separately; 2000-2002 impossible (study start 2004: DTB3) -> reported n/a.
- Bootstrap: circular 20-day block, 2000 resamples, paired. OBJ-S: Sharpe diff vs B2, CI, z=diff/SE.
  OBJ-S PASS iff full z>=3.7108 AND CI excludes 0 in (a) and (b) AND >=3/5 folds positive AND at 2x cost the full-period CI lower bound >0; else CANDIDATE-EXPLORATORY if all but z>=3.7108 hold, else NO-IMPROVEMENT (killed if diff<0 in either period).
  OBJ-R label RISK-OVERLAY-CANDIDATE iff in (a) and (b): P(maxDD overlay shallower than B2)>=0.95 (paired block bootstrap, same indices) AND CAGR_o>=0.95 CAGR_B2; and the same at 2x cost. Killed if overlay maxDD deeper than B2 in either period.
- Honest caveats up front: (a) is only 2004-2009 (~6y) so a 0.95 bootstrap on a single crisis is weak; the B2 weight in (a) rests on a short train.
