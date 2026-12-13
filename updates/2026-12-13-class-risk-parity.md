# Cross-class books: risk parity does not dominate equal weight either

**2026-12-13** · paper only.

The external critics' third point was that the free lunch is combining uncorrelated sleeves. The
leverage frontier already showed an equal-weight combined book does not dominate equal-weight
holding. This closes the loop with the two standard cross-class constructions.

Prove window 2020-01-01..2026-11, costs charged inside every sleeve, cross-class rebalance charged
at 5bps per unit of weight changed (deliberately punitive), no class above 40%.

| book | CAGR | max DD | Sharpe | dominates equal-weight hold |
|---|---|---|---|---|
| equal-weight buy-and-hold (benchmark) | 20.44% | -56.7% | 0.714 | — |
| equal-weight, vol-sized sleeves | 7.19% | -18.3% | 0.919 | no |
| inverse-vol weights, hold sleeves | 5.14% | -13.7% | 0.914 | no |
| inverse-vol weights, sized sleeves | 4.00% | -15.0% | 0.758 | no |

Inverse-volatility weighting does exactly what it says: drawdown falls from -56.7% to -13.7%, and
CAGR falls from 20.44% to 5.14%. It underweights crypto, which is both the highest-volatility and,
in this sample, the highest-return sleeve — so the "free lunch" charge is real but the meal is not
free in this window.

## The whole project in one sentence, now measured from six directions

Across per-class strategies, leveraged and unleveraged sizing, cash-yielding, equal-weight books and
inverse-vol books, **the only thing that reliably improves is drawdown, and it is always paid for
with return.** One configuration is close to free — COMMODITY, cap 1.5, target vol 0.20: 15 points
less drawdown for a return difference whose paired t is -0.34 — and that is the single candidate
worth a forward slot.

## Files

- `tools/class_risk_parity.py`, `docs/class_risk_parity.json`.

## Limits

- One sample, dominated by a crypto and mega-cap equity bull market; risk parity's known failure
  mode is exactly this.
- 5bps rebalance cost is an assumption; lower costs would not change the ranking materially at this
  turnover.
