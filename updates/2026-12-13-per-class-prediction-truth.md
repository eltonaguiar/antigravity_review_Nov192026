# Per-class prediction: what survives, and the flaw that was flattering it

**2026-12-13** · paper only · gates strengthened, none weakened.

Four per-class deep dives ran in parallel (CRYPTO+ETF, EQUITY+FOREX, FUTURES+COMMODITY+BOND,
plus an external literature check). One of them reported that RSI-band entry combined with
predicted-vol sizing "clears the FUTURES Bonferroni bar, t=3.39 vs 3.35". I verified that claim
instead of publishing it, and it did not survive. The verification also exposed a flaw in my own
lab. Both are fixed here.

## Two corrections

**1. `t_daily` was being read as superiority when it is not.** In `tools/class_strategy_lab.py`,
`t_daily = sharpe * sqrt(years)` is the t-statistic that a strategy's mean daily return is above
zero. It says nothing about whether the strategy beats buy-and-hold. Every earlier "t=3.00 vs a
2.97 bar" statement inherited that error. The lab now also reports `t_vs_hold`: the paired
t-statistic of (strategy daily return - benchmark daily return). The gate requires
`t_vs_hold >= class_bar`, in addition to the existing Sharpe, cost, and trade-count checks.

**2. The volatility baseline was not fitted.** Comparing an OLS forecast against raw trailing
log-vol produces R2 like -19 and -34 (constant bias, no fit), which made any model look
brilliant. The baseline is now a nested OLS on trailing log vol at 5/20/60 days, fitted on the
same IS window.

## What the correct comparison shows

Forward 10-day realised volatility, OOS 2020-2026:

| class | R2 full model | R2 trailing-vol baseline | delta | direction sign R2 |
|---|---|---|---|---|
| EQUITY | 0.783 | 0.778 | +0.005 | -0.95 |
| BOND | 0.630 | 0.614 | +0.016 | -0.98 |
| FUTURES | 0.580 | 0.571 | +0.009 | -0.92 |
| COMMODITY | 0.530 | 0.539 | **-0.009** | -0.91 |
| FOREX | 0.393 | 0.382 | +0.011 | -0.95 |
| CRYPTO | 0.380 | 0.376 | +0.005 | -1.00 |
| ETF | 0.380 | 0.370 | +0.010 | -0.86 |

Volatility is genuinely predictable (R2 0.38-0.78). But **almost all of that predictability is
the vol-clustering already contained in trailing volatility**: the 2-sigma break flag, vol-of-vol,
and |last return| add between -0.9 and +1.6 R2 points, and on COMMODITY they subtract. Direction
remains a null in all seven classes (sign R2 -0.86 to -1.00, i.e. worse than predicting the mean).

## The number that changes the project

Every selected strategy in the lab now has a negative `t_vs_hold`:

| class | selected (IS) | OOS Sharpe | hold Sharpe | t vs hold |
|---|---|---|---|---|
| FUTURES | rp_hold_60 | 1.101 | 1.001 | -2.06 |
| CRYPTO | breakout_20 | 0.919 | 1.009 | -0.82 |
| EQUITY | rsi_band_14 | 0.919 | 0.951 | -0.19 |
| COMMODITY | rp_hold_60 | 0.773 | 0.648 | -1.13 |
| ETF | rp_hold_20 | 0.778 | 0.749 | -1.47 |
| FOREX | rp_hold_60 | 0.096 | 0.130 | -1.85 |
| BOND | rp_hold_60 | -0.027 | 0.038 | -1.09 |

Read together: a strategy can show a *higher* Sharpe than holding (FUTURES 1.101 vs 1.001,
COMMODITY 0.773 vs 0.648) and still earn *less return* (t of the daily difference is negative).
That is de-risking, not edge. The Sharpe comparison alone was hiding it.

Independent confirmation on the same universe (all 9 futures panels, 4 bps round trip, equal
weight, OOS):

| object | Sharpe | CAGR % | max DD % |
|---|---|---|---|
| buy and hold | 0.913 | 15.81 | -26.4 |
| RSI(14) 50-70 entry | 1.039 | 17.17 | -26.0 |
| RSI + trailing-vol sizing | 1.027 | 16.89 | -26.0 |
| RSI + predicted-vol sizing | 1.099 | 9.09 | **-14.3** |

`t(RSI vs hold) = 0.49` — the entry rule is not significantly better than holding.
`t(RSI+vol vs RSI) = -2.23` — the vol overlay is significantly *worse on return*, while cutting
drawdown from -26.4% to -14.3%. Honest bar for 143 trials is 3.58; FUTURES class bar with 24
variants is 3.08. The delegated "3.39 vs 3.35" came from a 9-panel universe with an inflated
variant count (21 RSI variants x 3 vol configs treated as 63 trials) and is not reproducible.

## The literature agrees

The external check (10 sources, `reports/2026-12-13-theory-check-vol-targeting.md`) finds the
same shape: Moreira & Muir's in-sample vol-managed alpha (market 4.86%, t=3.12) does not survive
out of sample (Cederburg et al.: managed Sharpe 0.42 vs 0.46 unmanaged; only 8 of 103 strategies
improve significantly), and vol targeting in equities delivers crash protection rather than
return. Commodities and FX show negligible Sharpe impact — matching our -1.13 and -1.85.

## So what is actually achievable here

Not alpha. A **risk product with a measured price**: on futures, cutting drawdown by 46%
(-26.4% to -14.3%) costs 42% of the return (15.81% to 9.09%), i.e. drawdown per unit of foregone
return is roughly 1:1. Whether that is worth buying is a mandate question, not a statistics
question — and it is a defensible thing to publish, unlike "beats holding".

That also sets what a forward paper slot should measure. The pre-registered claim should be
"reduces max drawdown by at least 35% relative to buy-and-hold at no more than 45% return cost",
not "beats buy-and-hold on Sharpe" — the latter is unfalsifiable in the direction that matters,
because de-risking always raises Sharpe when volatility falls.

## Files

- `tools/class_vol_prediction.py` — per-class vol forecast, nested fitted baseline, sizing test.
- `tools/futures_combo_verify.py` — the independent re-derivation that killed the combined claim.
- `docs/class_vol_prediction.json`, `docs/class_strategy_lab.json` — published numbers.
- `reports/2026-12-13-*.md|json` — the four deep dives and the verification.
- `tests/test_class_vol_prediction.py` — 6 invariants (no look-ahead target, clipped exposure,
  classification requires beating the baseline, perf math, R2 identities, OLS recovery).

## Limits

- Daily bars; the estate's US-session entry condition cannot be reproduced here.
- Futures panels carry roll gaps, so the 15.81% hold CAGR is not a tradeable series.
- The vol model is a single OLS per class, not the estate's production scorer.
