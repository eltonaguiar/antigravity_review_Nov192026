# Universe survivorship probe - MOM12, DONCH55, EQ-09

Generated 2026-12-07T23:26:39Z by `tools/universe_survivorship_probe.py` (`python tools/universe_survivorship_probe.py --check` re-verifies).

## The question, in plain terms

MOM12 and DONCH55 were measured on AAPL, MSFT and NVDA. Those are the three biggest winners of the sample, and they were picked after the fact. So the question is not "does the rule work?" but "does the rule work on names nobody chose in advance?" This probe re-runs the identical rule and cost on the point-in-time panels the repo already holds.

Same rule, same parameters, same 10bps. Only the symbol list changes. MOM12/DONCH55 are scored on net %/trade; EQ-09 on net excess vs SPY %/trade.

## Result

| candidate | universe | symbols | non-overlap n | mean %/trade | t | OOS t | clears 3.69 |
|---|---|---|---|---|---|---|---|
| MOM12 | filed_universe_3name | 3 | 560 | +2.467 | 4.96 | 3.29 | yes |
| MOM12 | pit_etf_panel_16 | 16 | 493 | -0.152 | -0.71 | -0.31 | no |
| MOM12 | pit_panel_44 | 44 | 676 | -0.171 | -0.49 | -2.86 | no |
| DONCH55 | filed_universe_3name | 3 | 283 | +3.096 | 4.07 | 2.81 | yes |
| DONCH55 | pit_etf_panel_16 | 16 | 338 | +0.254 | 1.12 | 0.44 | no |
| DONCH55 | pit_panel_44 | 44 | 469 | +0.772 | 1.91 | 0.13 | no |
| EQ-09 | filed_universe_4name | 4 | 298 | +0.782 | 2.56 | 0.15 | no |
| EQ-09 | pit_equity_18 | 18 | 298 | +0.748 | 1.78 | 0.9 | no |
| EQ-09 | pit_etf_equity_12 | 12 | 244 | -0.266 | -1.16 | -1.48 | no |

## What the numbers say

- **MOM12** - filed universe: +2.467%/trade, t 4.96 (n=560). Best point-in-time arm (pit_panel_44): -0.171%/trade, t -0.49. Universe-selection premium: 5.45 t. Survives a point-in-time universe: **no**.
- **DONCH55** - filed universe: +3.096%/trade, t 4.07 (n=283). Best point-in-time arm (pit_panel_44): +0.772%/trade, t 1.91. Universe-selection premium: 2.16 t. Survives a point-in-time universe: **no**.
- **EQ-09** - filed universe: +0.782%/trade, t 2.56 (n=298). Best point-in-time arm (pit_equity_18): +0.748%/trade, t 1.78. Universe-selection premium: 0.78 t. Survives a point-in-time universe: **no**.

## Decision

All three are **withdrawn from the forward set**. The forward set is empty. `gate_state` stays BLOCKED and capital stays 0.

## What would be needed to re-file

1. A **delisting-inclusive point-in-time membership file** (CRSP/Compustat, or a reconstructed S&P 500 membership list with entry/exit dates). Neither panel here contains an instrument that stopped trading, so closure survivorship is untested.

2. The universe rule itself must be **pre-registered before measurement**: which list, which eligibility filter, and the rebalance calendar.

3. A rule that clears 3.69 on the **non-overlapping** statistic on that universe - not on the iid t, which counts correlated same-day entries as independent evidence.

## Limitations

- No delisted instrument is in either panel, so closure survivorship remains; the symbol list is no longer performance-selected, which is the defect the blocker named.
- MOM12's iid t on the point-in-time panels is large (5.18 / 9.16) while its non-overlapping t is negative (-0.71 / -0.49): the iid number counts many same-day cross-sectional entries as independent observations. The registration's statistic is the non-overlapping one.
- EQ-09 is not in this task's stated scope (MOM12/DONCH55); it was measured because it carries the same defect and would otherwise inherit an unresolved blocker.
- The probe measures the rules as implemented in the engine, not a redesigned strategy; a rule with different parameters would be a new test and a new multiplicity count.
- Reproduction: the 16-ETF arm runs on tracked data. The 44-instrument and 18-equity arms also need the local diag/edge/data panel (the one tools/universe_gate.py uses); without it they fail loudly rather than falling back to a smaller universe.
