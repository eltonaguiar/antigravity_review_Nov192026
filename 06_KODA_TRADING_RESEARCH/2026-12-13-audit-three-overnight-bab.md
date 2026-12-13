# Koda-Trader — three queued checks, 2026-12-13 02:45Z

All on the Local VM, data_deep daily OHLC (dividend-adjusted), SPY/QQQ/IWM 2004-01-05..2026-12-11, n=5,772 bars.

## 1. Overnight close-to-open: the exact break-even

Gross overnight (close_t -> open_t+1), annualised, vs close-to-close buy-and-hold:

| ticker | gross ann | gross SR | B&H SR | break-even bps/side | OOS break-even |
|---|---|---|---|---|---|
| SPY | 8.53% | 0.76 | 0.62 | 1.69 | 2.09 |
| QQQ | 11.78% | 0.94 | 0.72 | 2.34 | 2.77 |
| IWM | 12.55% | 0.94 | 0.46 | 2.49 | 1.96 |

Net of cost, per side (2 sides/day):

| ticker | 1bp | 2bp | 3bp |
|---|---|---|---|
| SPY | SR 0.31 | -0.14 | -0.59 |
| QQQ | SR 0.54 | 0.14 | -0.27 |
| IWM | SR 0.56 | 0.19 | -0.19 |

At 2 bps/side every one is below buy-and-hold (0.62 / 0.72 / 0.46). Confirms H7.

New nuance worth recording: the GROSS overnight Sharpe difference vs buy-and-hold is
statistically positive for IWM only - +0.483, 90% block-bootstrap CI [+0.191, +0.770]
(SPY +0.141 [-0.132,+0.438]; QQQ +0.219 [-0.066,+0.526]). The effect is strongest in
small caps, which is exactly where the spread is widest. Direction real, edge still not.

## 2. Identity check (validates the decomposition)

(1+overnight_t)*(1+intraday_t) must equal (1+close-to-close_t) exactly.
SPY max abs error 2.220e-16, QQQ 2.220e-16 - floating-point noise. PASS.
So the overnight/intraday split is arithmetically sound and any failure is purely cost,
not a bookkeeping artefact.

## 3. Betting Against Beta (Frazzini-Pedersen) on the reachable equity cross-section

17 equity ETFs (IWM, EEM, EFA, VGK, EWJ, XLB-XLY sectors, VNQ), 2018-06-19..2026-12-11,
2,133 bars. 60-day rolling beta vs equal-weight market, monthly rebalance, tercile
long/short, each leg weighted 1/beta (beta-neutralised), 5 bps/side.

| series | ann% | SR | cum% | MaxDD% |
|---|---|---|---|---|
| BAB net 5bp | 9.95 | 0.37 | 70.3 | -40.3 |
| BAB gross | 11.07 | 0.41 | 86.9 | -39.0 |
| EW buy-hold | 11.42 | 0.65 | 130.1 | -35.7 |

OOS after 2024-12-31 (488 bars): BAB net SR 0.45 vs EW 0.96. Sharpe diff -0.512,
90% CI [-2.223, +0.838]. Full-period diff -0.279.

FAIL on this universe. Caveat stated plainly: 17 ETFs is not the stock-level
cross-section Frazzini-Pedersen used, and the window starts 2018 so it misses the
anomaly's strongest years. This is "cannot reach it with free data", not a refutation.

## Trial counter
+3 registered (overnight break-even was already H7; BAB is new; identity is a control).

Script: tools/audit_three.py
