# Finding a better strategy per asset class, and failing to prove it

**2026-12-13** · paper-only. No sizing, no promotion, no gate changed.

## The question, made falsifiable

"For each asset class, find a strategy that performs better — and prove it." Better is defined
against four things, because each one alone has been enough to fake an edge in this estate:

1. **Its own cost** — every position change is charged the class round-trip cost, and the whole
   run repeats at 2x cost so a thin edge is visible.
2. **Out of sample** — families and parameters are selected on 2004-2019 only. The proof window
   is 2020-2026. The first version of this lab selected on 2004-2016 and "proved" on 2017-2026;
   widening selection to 2019 and moving the proof to 2020+ removes the case where the same
   regime both picked and praised the rule.
3. **Buy and hold** — the same universe, equal weight, same window, same costs. A rule that
   cannot beat holding the asset has no reason to exist.
4. **Multiple testing** — every variant tried is written to the trials ledger (126 here), and the
   bar is Bonferroni over that count: 2.99 within a class, 3.54 globally.

Seven pre-registered families: trend (price > SMA n), MA crossover, Donchian breakout,
cross-sectional momentum, short-horizon reversal, volatility-scaled trend, and volatility-scaled
holding (`rp_hold` — always invested, exposure = target vol / realized vol, capped at 1.0).

## Result

Selection by in-sample Sharpe (2004-2019), then the proof window only:

| class | selected (IS) | OOS Sharpe | hold Sharpe | OOS CAGR | hold CAGR | OOS DD | hold DD | t_daily | class bar | gates passed |
|---|---|---|---|---|---|---|---|---|---|---|
| FUTURES | rp_hold_60 | **1.107** | 1.001 | 15.87% | 17.57% | **-23.1%** | -26.4% | 2.91 | 2.99 | 5 of 6 |
| EQUITY | reversal_3 | 0.949 | 0.951 | 34.24% | 20.23% | -46.2% | -33.4% | 2.50 | 2.99 | 4 of 6 |
| CRYPTO | breakout_20 | 0.919 | 1.009 | 42.35% | 54.90% | -75.8% | -76.4% | 2.91 | 2.99 | 4 of 6 |
| COMMODITY | ma_cross_50 | 0.509 | 0.648 | 9.91% | 14.81% | -41.2% | -51.3% | 1.34 | 2.99 | 3 of 6 |
| ETF | ma_cross_20 | 0.437 | 0.749 | 7.25% | 14.95% | -34.9% | -38.1% | 1.15 | 2.99 | 4 of 6 |
| FOREX | rp_hold_60 | 0.113 | 0.130 | 0.27% | 0.32% | -5.3% | -5.3% | 0.30 | 2.99 | 3 of 6 |
| BOND | rp_hold_60 | 0.025 | 0.038 | -0.15% | -0.05% | -24.7% | -25.4% | 0.07 | 2.99 | 1 of 6 |

**Nothing is proven.** One candidate is close enough to be worth naming: volatility-scaled
holding on FUTURES beats buy-and-hold on Sharpe (1.107 vs 1.001), on drawdown (-23.1% vs -26.4%)
and survives 2x cost at 15.79% CAGR — but its t of 2.91 misses the 2.99 bar by 0.08, so it is a
hypothesis with a date attached, not a result.

## What this actually establishes

1. **Entry timing does not beat holding, in any class, in this window.** Every timing family
   (trend, crossover, breakout, momentum, reversal) either ties or loses to equal-weight holding
   on risk-adjusted terms. The estate's search for better signals is aimed at the wrong lever.
2. **The one lever with evidence is exposure scaling, not selection.** The only family that beat
   holding anywhere is the one that never picks entries — it sits fully invested and cuts
   exposure when realized volatility is high. That is a risk-management effect (volatility
   clustering), not forecasting skill, and it is small.
3. **EQUITY is the clearest example of why the Sharpe comparison matters.** Reversal earns 34.2%
   a year against holding's 20.2%, but with a 46% drawdown against 33%, the risk-adjusted result
   is a tie (0.949 vs 0.951). On a return chart it looks like a better strategy; on risk it is
   the same strategy with more leverage-like exposure.
4. **The estate's existing ledger is far worse than any of this.** Its per-class mean net is
   0.03-2.6% per trade with profit factors near 1.0, while every row above compounds at 0-34% a
   year. Whatever is promoted next should first be required to beat holding its own universe.

## Limits, stated plainly

- Close-only daily bars: no intrabar path, no volume, no funding, no roll yield. Continuous
  futures panels (`CL_F`, `NG_F`, ...) carry roll gaps, which flatters an always-invested hold.
- Universes are the local panels (10 crypto, 8 FX, 9 futures, 8 ETF, 3 commodity, 4 bond,
  131 stocks), not each class's full tradable universe.
- Long/flat only; short legs, leverage above 1.0 and portfolio-level risk budgeting are untested.
- 126 variants were tried. That is the whole point of the bar: with this many attempts, a t of
  2.5-2.9 is what noise looks like.
- IS trade statistics include proof-window trades, so trade counts are indicative only. The
  significance test uses daily returns (Sharpe x sqrt(years)), which is overlap-safe.

## Next steps that would count

1. Re-run FUTURES `rp_hold` on a period the model has not seen — the next 6-12 months of live
   paper marks — with the same gates. That is the only thing that converts 2.91 into proof.
2. Pre-register the exposure-scaling family (2 variants only) so its bar is 2.5, not 3.0, and
   stop expanding the search: every added variant raises the bar for everything.
3. Require any future candidate to beat `rp_hold` on its own class, not just buy-and-hold. If
   vol-scaled holding is the baseline, most signal work has to clear a higher bar than it does.
