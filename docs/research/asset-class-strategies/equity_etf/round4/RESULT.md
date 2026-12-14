# ROUND 4 equity_etf: R4-01 / R4-02 / R4-03 RESULT (paper only, N=226, Bonferroni z=3.6934)
Common window (latest first date = SPY 2010-01-04): 2010-01-05..2026-12-11, 4261 days; OOS 2015-12-07..2026-12-11 (5 expanding folds, 21d embargo).
Adjustment: factor=adjclose/close; adjopen=open*factor; on=adjopen/adjclose[t-1]-1; id=adjclose/adjopen-1 ((1+on)(1+id)=1+cc, unit-tested exact). Ex-dividend drop lands in overnight leg.
Tests: 11/11 pass (decomposition identity, truncate-recompute, cash accrual+lag, cost charge, calendar causality). Costs 5bp/side, 2x=10bp, 1bp sensitivity separate.

## R4-01 overnight vs intraday (verdict per ETF; walk-forward-selected variant vs same-ETF buy&hold)  -> NO-IMPROVEMENT (all 3)
| ETF | sel Sharpe | B&H Sharpe | dSharpe [95% CI] | z | folds+ | 2x-cost ret (B&H ret) |
| SPY | -1.50 | 0.80 | -2.30 [-2.96,-1.67] | -6.90 | 0/5 | -99.3% (302%) |
| QQQ | -0.87 | 0.84 | -1.71 [-2.24,-1.26] | -7.04 | 0/5 | -99.2% (502%) |
| IWM | -1.37 | 0.49 | -1.86 [-2.34,-1.42] | -7.96 | 0/5 | -99.5% (157%) |
Kill rules all fired (diff<0.10, folds<3, 2x ret<B&H). Strategy = 2 sides/day (~504 sides/yr).
Gross (0 cost) fixed OOS Sharpe, overnight / intraday: SPY 0.91/0.46, QQQ 0.94/0.46, IWM 1.11/-0.12 (B&H 0.80/0.84/0.49): the gross overnight premium exists.
Break-even per-side cost, overnight leg, OOS net return = B&H return: SPY none (gross return already below B&H), QQQ none, IWM 1.21bp.
  Sharpe diff = +0.10: SPY 0.012bp, QQQ 0.008bp, IWM 1.45bp. Intraday: never beats B&H even gross.
1bp OPTIMISTIC sensitivity (not a pass route): SPY dSh -0.60 [-1.00,-0.20] z -2.90 0/5; QQQ -0.26 [-0.72,0.19] z -1.13 0/5; IWM +0.26 [-0.22,0.73] z 1.07 2/5. None passes even at 1bp.

## R4-02 turn-of-the-month (5-ETF EW, vs monthly-rebalanced EW) -> NO-IMPROVEMENT
Selected L2K3 in all folds. Sharpe 0.628 vs EW 0.670: dSharpe -0.042 [-0.692, 0.580], z -0.13 (needs 3.69). Ret 72.5% vs 223.7%; maxDD -12.2% vs -33.3% (ok).
Folds+ 2/5 (ex-ret -0.47,+0.12,0.00,-0.38,-0.06). 2x-cost: dSharpe -0.184, ret 51.0%. DSR 0.960 (N=3). Fixed OOS Sharpe L1K3 0.50, L2K3 0.63, L1K4 0.41.
Kill: diff<0.10 and folds<3 fired. Low exposure (~25% of days) gives lower drawdown, not better risk-adjusted return.

## R4-03 Halloween -> NO-IMPROVEMENT
Selected Nov-Apr/Oct-May mix. Sharpe 0.472 vs EW 0.670: dSharpe -0.198 [-0.470, 0.106], z -1.32. Ret 97.0% vs 223.7%; maxDD -33.3% = EW (no protection). Folds+ 0/5. 2x-cost dSharpe -0.204. DSR 0.933.
Fixed OOS: Nov-Apr 0.51, Oct-May 0.55. Kill: diff<0.10 and folds<3 fired.

## Caveats
Cash share of day for leg strategies (0.27 overnight / 0.73 intraday) is an assumption. TOM rule reading: entry at close of last-day minus L; month end taken from the data calendar. EW rebalance cost charged only while held.
Strategy gets no entry cost at the first OOS day if already held (<=5bp, immaterial). Prints/JSON: results.json (all folds/variants/costs, SHA-256 of data). Blockers: none.
