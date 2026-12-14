# The wide-universe test: breadth removed every candidate

Paper only. Not advice. Runner `research/daily_rules_2026-12-13/portfolio_wide.py`.
Board `results/portfolio_wide/summary.md`. Same protocol as `docs/PORTFOLIO_ENSEMBLE_2026-12-14.md`:
same 7 composites, same circular-shift null, same DSR rejection, same 24-month seal, class cost of record.

## 1. Why this test exists

The 8-class board passed equity, ETF and futures, but on **10 to 11 names** per class. A cross-section
over 5-11 names is close to a coin flip, and two outside reviewers said the same thing. The equity
edge also came from a basket chosen in-sample from the same 10 mega-caps. So the honest question was:
**does the edge survive 24-30 names?**

## 2. What changed is only the universe

| class | narrow universe | wide universe | bars |
|---|---|---|---|
| equity | 10 mega-caps | 28 of 30 large caps, ABBV/MCD dropped by the alignment rule | 2010-06 → 2026-12, 4,141 |
| etf | 11 funds | 29 of 30 ETFs and sector funds | 2008-01 → 2026-12, 4,768 |
| bond_etf | 5 | 10 | 2008-01 → 2026-12, 4,768 |
| futures | 2 (ES, NQ) | 9 of 10 contracts (ES NQ YM RTY CL GC SI NG ZN) | 2008-01 → 2026-12, 4,758 |
| commodity | 5 | 10 | 2008-01 → 2026-12, 4,761 |
| fx | 6 | 10 pairs | 2008-01 → 2026-12, 4,908 |
| crypto | 10 | 9 of 24 pairs after alignment | 2018-06 → 2026-12, 3,108 |
| meme | 3 | 2 of 6 pairs | 2021-05 → 2026-12, 2,045 |

The alignment rule drops a name when the common window would fall below 85 % of the longest history.
That is why 24 crypto pairs became 9 (many listed after 2020) and why equity starts in 2010, not
2008: ABBV was spun off in 2013, and keeping it would have cut five years.

## 3. The board

| class | pick | select | confirm | basket | luck bar | shift p | DSR | BH | verdict |
|---|---|---|---|---|---|---|---|---|---|
| commodity | `xs_lowvol` | 0.603 | **0.877** | 0.273 | 0.759 | 0.0033 | 0.877 | yes | WEAK |
| equity | `ens_all` | 1.172 | 1.210 | 1.208 | 0.820 | 0.2791 | 0.973 | no | WEAK |
| etf | `xs_lowvol` | 0.939 | 0.860 | 0.717 | 0.758 | 0.0864 | 0.933 | no | WEAK |
| crypto | `xs_lowvol` | 0.911 | 0.886 | 0.779 | 1.015 | 0.1362 | 0.842 | no | NOISE |
| bond_etf | `ens_trend6_vol15` | 1.089 | 0.450 | 0.323 | 0.758 | 0.8937 | 0.698 | no | NOISE |
| futures | `xs_lowvol` | 0.834 | 0.329 | 0.273 | 0.759 | 0.6545 | 0.471 | no | NOISE |
| fx | `xs_lowvol` | 0.112 | −0.178 | 0.228 | 0.747 | 0.8904 | 0.106 | no | NOISE |
| meme | `ens_all` | 0.121 | 1.290 | 1.401 | 1.242 | 0.0033 | 0.854 | no | NOISE |

**Zero CANDIDATE.** BH across 8 classes: 2 rejections, but both rows are WEAK because DSR ≤ 0.95.

## 4. What the comparison says, class by class

**Equity is the decisive result. The edge was name selection.** Narrow: +0.222 Sharpe over basket,
p 0.0465. Wide: **+0.002** over basket, p 0.279. And the pick changed from `ens_trend6` to `ens_all`,
which means the select window no longer preferred the trend vote. On 28 names the trend ensemble
tracks the basket almost exactly. The earlier number came from the 10 names, not from the rule.

**ETF keeps a real, smaller edge.** Narrow +0.110, wide **+0.143** (0.860 vs 0.717), p 0.086,
DSR 0.933. The direction is stable across both universes, and the low-vol tilt is the same rule in
both. It falls just short of both gates: p > 0.05 and DSR < 0.95.

**Futures loses its edge completely.** Narrow 0.866 vs 0.807 (+0.059). Wide 0.329 vs 0.273, p 0.65.
With 9 contracts instead of 2 index futures the trend vote stops working. So the narrow futures
result was the 2-instrument universe.

**Commodity is the one NEW signal.** `xs_lowvol` on 10 commodity futures: 0.877 vs basket 0.273,
shift p 0.0033, DSR 0.877. The edge is +0.60 Sharpe, the largest on either board. It fails only the
DSR gate. This agrees with two other lanes: Kilo's round 4 (commodity low-vol, signs agree across
3 disjoint samples, z 3.15 / 1.87 / 3.41, below its 3.69 bar) and the ar_meas lane (commodity low-vol
z 3.61, below its 3.67 bar, read as de-risking not alpha). **Three independent lanes now see a
commodity low-vol effect that none of them can clear its own multiplicity bar.** That is a lead,
not a finding: the effect is volatility reduction, not return generation.

**Crypto, bond ETF, FX: no edge.** Crypto's low-vol tilt is 0.886 vs 0.779 and fails its bar (1.015).
FX is negative in both universes.

## 5. What changed in our claim after this test

| claim on 2026-12-14 (narrow) | status after the wide test |
|---|---|
| equity trend ensemble beats holding | **withdrawn**: +0.222 → +0.002 |
| ETF low-vol tilt beats holding | **held**, smaller and below both gates |
| futures vol-scaled trend beats holding | **withdrawn**: edge was the 2-instrument universe |
| nothing else passes | unchanged |

The honest summary of two rounds: **one weak lean (ETF low-vol), one shared lead (commodity low-vol,
also seen by two peer lanes), and no survivor.** Every candidate that passed on a narrow universe
lost it when the universe widened. That is what a concentration artifact looks like, and the wide
test is cheap enough to run before any promotion talk.

## 6. Reproduce

```bash
cd research/daily_rules_2026-12-13
python portfolio_wide.py --cls equity  --seal-months 24 --null-draws 300
python portfolio_wide.py --cls etf     --seal-months 24 --null-draws 300
python portfolio_wide.py --cls commodity --seal-months 24 --null-draws 300
python portfolio_wide.py --summary
```

Caches: `results/cache_wide/<class>_yf.csv` (yfinance) and `_binance.csv` (exchange klines), so a
rerun needs no network.
