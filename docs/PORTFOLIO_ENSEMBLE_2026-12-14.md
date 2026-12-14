# Per-class portfolios: an ensemble beats holding in 3 of 8 classes

Paper only. No capital, no sizing, not advice. Generated 2026-12-14 by
`research/daily_rules_2026-12-13/portfolio_hunt.py`. Board: `results/portfolio/summary.md`.

## 1. Why a new test, and what changed in the method

The single-cell hunt (`class_hunt.py`) picked one rule out of 21 per class and lost every class to
its luck bar. Two defects were in the test, not only in the market:

1. **One rule is a noisy estimate.** Averaging several trend votes uses the same information better:
   the votes are sticky, so turnover and cost fall, and the noise of any one cell cancels.
2. **A random-entry null cannot judge a weighting rule.** Inverse-vol has no entry days, so
   volatility targeting was never testable. It was judged on Sharpe only, with no null at all.

Four changes, all declared before the run:

| item | old | new |
|---|---|---|
| unit | one symbol at a time | the **class portfolio** (gross exposure ≤ 1.0) |
| trials K | 21 single cells | 7 composites (5 time-series + 2 cross-sectional), K = 5 for classes with < 5 symbols |
| null | random entry days, same count and hold | **circular shift of the whole weight matrix** (30..n−30 days), so exposure, hold length and cross-asset correlation are kept and only the alignment with returns is destroyed. p = (1+#(null ≥ obs))/(B+1) |
| DSR | promotion gate | **rejection device**: DSR ≤ 0.95 throws the candidate out and never promotes one |

The composites are fixed:

- `ens_trend6` = equal vote of tsmom63, tsmom126, xover50_200, above_sma200, channel_100_22, donch55_20
- `ens_trend6_vol15` / `_vol25` = the same vote scaled to 15 % / 25 % annualised vol
- `ens_rev3` = rsi2_trend, boll20_2, zscore20_rev
- `ens_all` = every cell in `sweep.families`
- `xs_mom12` = 12-1 cross-sectional momentum, top third, monthly
- `xs_lowvol` = bottom third of 60-day realised vol, monthly

Select window = first 60 %. Confirm window = the 40 % before a **24-month seal** that is never read
(meme: 12-month seal, and still not testable). Cost = class cost of record on |weight change|.

## 2. The board

| class | pick | select | confirm | basket | luck bar | shift null p | DSR | BH pass | verdict |
|---|---|---|---|---|---|---|---|---|---|
| equity | `ens_trend6` | 1.444 | **1.558** | 1.336 | 0.880 | 0.0465 | 0.987 | no | CANDIDATE |
| etf | `xs_lowvol` | 0.649 | **0.925** | 0.815 | 0.699 | 0.0033 | 0.961 | yes | CANDIDATE |
| futures | `ens_trend6_vol25` | 0.497 | **0.866** | 0.807 | 0.576 | 0.0100 | 0.972 | yes | CANDIDATE |
| crypto | `xs_mom12` | 0.135 | 0.927 | 1.795 | 1.365 | 0.0797 | 0.588 | no | NOISE |
| bond_etf | `ens_all` | 0.937 | 0.428 | 0.233 | 0.742 | 0.9601 | 0.761 | no | NOISE |
| commodity | `ens_trend6_vol15` | 0.607 | 0.314 | 0.158 | 0.635 | 0.4219 | 0.642 | no | NOISE |
| fx | `ens_rev3` | −0.031 | −0.720 | 0.132 | 0.714 | 0.7708 | 0.002 | no | NOISE |
| meme | — | — | — | — | — | — | — | — | NOT TESTABLE |

Sharpe is annualised, net of the class cost of record. "basket" is equal-weight buy and hold of the
same symbols on the same windows. BH = Benjamini-Hochberg over the 7 testable classes: **2 of 7
survive at FDR 5 %.**

Detail for the three candidates:

| class | years confirm | edge vs basket | bootstrap 95 % CI | 1× / 2× / 4× cost | turnover per year |
|---|---|---|---|---|---|
| equity | 5.02 | +0.222 | 0.73 .. 2.39 | 1.558 / 1.523 / 1.451 | 5.3 |
| etf | 7.97 | +0.110 | 0.34 .. 1.66 | 0.925 / 0.908 / 0.875 | 3.8 |
| futures | 9.71 | +0.059 | 0.30 .. 1.40 | 0.866 / 0.831 / 0.761 | 5.2 |

## 3. What this does and does not show

**Sound:** the ensemble beats its own buy-and-hold on the confirm window in 3 of 8 classes, with
costs charged and the score cut at 4× cost. The edge is not fragile to cost: equity loses 0.107
Sharpe when the cost quadruples, ETF 0.050, futures 0.105.

**Not sound, and stated plainly:**

1. **Equity fails the multiple-testing correction.** Its null p is 0.0465; BH needs ≤ 0.0214 at
   rank 3 of 7. It is a candidate per class and not a finding across classes.
2. **The three "classes" are nearly one exposure.** Equity is 10 US mega-caps, ETF is 11 SPDR
   sector funds of the same market, futures is ES and NQ. The picks are all long-trend. This is one
   bet with three labels, not three independent edges.
3. **The futures edge is +0.059 Sharpe on two symbols.** The p-value is 0.010, but the effect is
   small and the universe is 2 instruments. Read it as "not refuted", not "found".
4. **The luck bar is used with K = 7, but this programme has now run 28 composites** (21 cells + 7).
   Stress test with K = 28 on the same years: bar 1.152 (equity), 0.914 (ETF), 0.829 (futures).
   All three observed values still clear it, but ETF by 0.011 only.
5. **Meme has no testable history.** After the seal, the three symbols share no common window with
   700 bars. The class is unmeasured, not measured and rejected.
6. **FX, bond ETF, commodity and crypto stay NOISE.** Crypto's picked cross-section returns 0.927
   Sharpe but the basket returns 1.795 on the same window: holding crypto beat the selection rule.
   That is a loss, not a tie.
7. **Nothing is forward-tested.** No row in `reports/forward_observations.jsonl`. Both gates read
   `insufficient`. A backtest candidate is not a live pick.

## 4. What would turn a candidate into evidence

- Register `ens_trend6` (equity), `xs_lowvol` (ETF) and `ens_trend6_vol25` (futures) as **one**
  forward hypothesis set, since they share the long-trend exposure, with a pre-registration hash.
- Resolve their forward rows from real bars with the class cost of record, then let the audit3
  forward gate (not this file) decide.
- Run the same ensembles on a **wider universe** (20-30 names per class). A cross-section on 5-11
  names is a coin flip; the external reviewers said this twice and the crypto result agrees.

## 5. Reproduce

```bash
cd research/daily_rules_2026-12-13
python portfolio_hunt.py --cls equity  --seal-months 24 --null-draws 300
python portfolio_hunt.py --cls etf     --seal-months 24 --null-draws 300
python portfolio_hunt.py --cls futures --seal-months 24 --null-draws 300
python portfolio_hunt.py --summary
```

Board files: `results/portfolio/<class>.json` and `results/portfolio/summary.{json,md}`.
