# R7-01 MAX lottery effect - RESULT (2026-12-25)

Verdict: **NO-IMPROVEMENT**. Every kill rule fired. Program multiplicity N=268, Bonferroni z=3.7365.

Walk-forward (5 expanding folds, variant chosen on train only; `low_L21_q20` picked in all 5), OOS net of 5bp:
- Net Sharpe 0.817 vs equal-weight benchmark 0.985. Difference -0.168, 95% CI [-0.475, +0.139], z = -1.07.
- Annualised return 9.01% vs 14.86%. Max drawdown -20.4% vs -32.0% (lower risk, lower return).
- Positive excess in 2 of 5 folds. At 2x cost: Sharpe 0.757, return 8.28% vs 14.86%.
- Kill rules: Sharpe diff < +0.10 (fired), CI lower bound <= 0 (fired), folds < 3/5 (fired), 2x return below EW (fired).

Full-window per variant (net Sharpe vs EW on the same days, annual return, max drawdown):
| Variant | Sharpe | vs EW | Ann return | MaxDD |
|---|---|---|---|---|
| low L21 q20 | 0.773 | -0.026 | 8.7% | -27.7% |
| low L21 q33 | 0.745 | -0.054 | 9.2% | -33.8% |
| low L63 q20 | 0.639 | -0.160 | 6.9% | -31.5% |
| low L63 q33 | 0.740 | -0.059 | 9.0% | -31.3% |
| high L21 q20 | 0.683 | -0.116 | 16.0% | -74.1% |
| long-low / short-high | -0.538 | -1.337 | -6.1% | -78.6% |

Reading: the lottery effect shows up as RISK, not as an exploitable long-only edge. The high-MAX bucket has the highest return (16%) but a -74% drawdown, and the long-short version loses on both sides. Avoiding high-MAX stocks lowers drawdown but costs more return than it saves (same pattern as KF-2026-040). Nothing here is a candidate and nothing is registered forward.

Caveats: 38 fixed 2026-hindsight large caps (survivorship, inflates EW and strategy alike); drift between rebalances ignored in turnover (applied equally to both); 5bp per side, 50bp/yr borrow on the short leg.
