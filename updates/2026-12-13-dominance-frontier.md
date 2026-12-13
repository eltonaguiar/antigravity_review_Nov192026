# The dominance frontier: no sizing point beats holding on both axes

**2026-12-13** · paper only.

Sharpe had been the wrong gate. A rule that de-risks has a higher Sharpe and a lower return, so
"beats holding on Sharpe" quietly rewards being paid less. This replaces that question with the
only unambiguous one:

> Does any sizing point deliver a HIGHER CAGR **and** a SMALLER drawdown than buy-and-hold?

Grid per class: exposure floor ∈ {0.0, 0.4, 0.6, 0.8} × target vol ∈ {0.10, 0.15, 0.20}, exposure
`clip(max(floor, target/predicted_vol), floor, 1.0)`, class round-trip cost on every change, model
frozen at 2019-12-31, prove window 2020-2026. 12 points per class, 84 comparisons declared.

## Result: zero dominating points in all seven classes

| class | hold CAGR | hold DD | dominating | best point keeping ~80% of hold CAGR |
|---|---|---|---|---|
| CRYPTO | 48.13% | -76.5% | 0 | floor 0.8 / target 0.10 → 41.18%, -66.8% |
| EQUITY | 23.61% | -30.8% | 0 | floor 0.8 / target 0.10 → 18.93%, -25.3% |
| FUTURES | 15.81% | -26.4% | 0 | floor 0.8 / target 0.10 → 12.71%, -21.6% |
| ETF | 14.16% | -38.1% | 0 | floor 0.0 / target 0.20 → 12.05%, -24.8% |
| COMMODITY | 14.17% | -48.6% | 0 | floor 0.6 / target 0.15 → 11.39%, -33.1% |
| FOREX | 0.36% | -5.3% | 0 | floor 0.0 / target 0.15 → 0.45%, -5.3% |
| BOND | -0.09% | -25.4% | 0 | none keeps 80% of hold CAGR |

Read the price of safety directly off it:

- **ETF** buys the best deal: 1.5 points less drawdown per 1 point of CAGR given up (-38.1 → -24.8
  for 14.16 → 12.05).
- **CRYPTO** buys the worst: -76.5 → -66.8 costs 48.13 → 41.18, roughly 1 point of drawdown per
  1 point of CAGR.
- **FUTURES**: -26.4 → -21.6 costs 15.81 → 12.71, about 1.3 points of return per point of drawdown.
- **FOREX** is noise at both ends (0.36% vs 0.45% CAGR, same -5.3% drawdown).
- **BOND** has no positive CAGR to protect; nothing to size.

## What this settles

1. **There is no free risk reduction here.** Every drawdown improvement in this data is paid for
   with return. No point on the grid is Pareto-better than holding, in any class.
2. **This is not a defect of the model.** It is what the literature the parallel check found
   predicts: volatility targeting shifts the return/drawdown trade-off, it does not improve it.
   Our grid is that statement, measured per class, with costs.
3. **The forward ledger claim is the right one, and it is now priced.** The registered claim asks
   for ≥35% drawdown reduction at ≤50% return cost. The frontier says ETF and COMMODITY can plausibly
   meet it (32-35% drawdown cut at 15-20% return cost), FUTURES sits close (18% cut at 20% cost on
   the best point), and CRYPTO/BOND cannot. That is a much sharper statement than "unproven".

## Files

- `tools/risk_frontier.py` — the sweep and the dominance test.
- `docs/risk_frontier.json` — every grid point, published.
- `tests/test_risk_frontier.py` — artifact test: a dominance flag must be earned by its own numbers.

## Limits

- The 84 grid points are a selection surface; "dominates in 2020-2026" is the most a grid search
  can honestly claim, and none did here.
- Daily bars, roll gaps on futures, single OLS vol model per class.
- Drawdown is measured on the equal-weight portfolio, not on a capital-allocated book.
