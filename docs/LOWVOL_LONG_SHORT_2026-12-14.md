# The low-volatility effect is de-risking, not alpha

Paper only. Not advice. Runner `research/daily_rules_2026-12-13/lowvol_ls.py`.
Board `results/lowvol_ls/summary.md`. Wide panels from `results/cache_wide/`.

## 1. The question, and why it needed a new book

Three lanes independently reported the same thing on 2026-12-13/14: a low-volatility tilt beats
buy-and-hold within commodity, ETF and crypto, by +0.1 to +0.6 Sharpe. Each lane added the same
sentence, unprompted: **"the gain is de-risking, not alpha."**

Nobody tested that sentence. A long-only tilt cannot separate the two, because it carries market
exposure. The test that separates them is a **book with no market exposure**:

    long  bottom third by 60-day realised vol,  0.5 gross total
    short top third by 60-day realised vol,     0.5 gross total
    dollar neutral, equal weight inside each side, monthly at the month end, applied from t+1
    cost = class cost of record on |weight change|, ladder at 1x / 2x / 4x

If that book earns, the factor is a return source. If it earns nothing while the long-only version
earns a lot, the long-only gain is exposure, and "de-risking" is confirmed rather than asserted.

Gates are the same as the rest of the board: 60 % select / 40 % confirm, a 24-month seal, a luck bar
over 3 variants, a circular-shift null (300 draws), DSR > 0.95 as a rejection device.

## 2. The result

Confirm-window Sharpe. LS = market-neutral long/short low-vol, LO = long-only low-vol, basket =
equal-weight buy and hold of the same names, same window, same cost.

| class | names | LS low-vol | LO low-vol | basket | LS below its bar? | read |
|---|---|---|---|---|---|---|
| commodity | 10 | **+0.291** | 0.877 | 0.273 | yes (bar 0.570) | de-risking, small residual |
| crypto | 9 | **+0.335** | 0.886 | 0.779 | yes (bar 0.763) | de-risking |
| futures | 9 | +0.080 | 0.329 | 0.273 | yes | de-risking |
| bond_etf | 10 | +0.030 | 0.603 | 0.323 | yes | de-risking |
| fx | 10 | −0.405 | −0.178 | 0.228 | no | no effect either way |
| etf | 29 | **−0.433** | 0.860 | 0.717 | no | the factor LOSSES once beta is removed |
| equity | 28 | **−0.869** | 0.887 | 1.208 | no | the factor LOSSES once beta is removed |

Seven classes, one conclusion: **no market-neutral low-vol book clears its own bar, and in ETF and
equity it loses money.** The long-only gains (+0.877 commodity, +0.887 equity, +0.886 crypto, +0.860
ETF) are exposure effects. Equity is the clearest: long-only low-vol beats its basket by −0.32 (it
loses 0.887 against 1.208) while the market-neutral book is −0.869.

## 3. What this changes

**The commodity low-vol lead drops from "open lead" to "risk benefit, no return claim".** It was the
one effect seen by three lanes. It is still real — p 0.0033 on the shift null, long-only +0.604 over
basket — but the market-neutral version earns +0.291 against a 0.570 bar, so it is a drawdown tool,
not a signal. Say it that way and no forward test is needed to learn what it does.

**No further low-vol work is worth doing on long-only cells.** Every long-only number in this family
now has the same explanation, and the explanation is testable in one command.

**It also explains the crypto result.** The wide crypto board had `xs_lowvol` at 0.886 against a
1.795 basket on the narrow run (a loss) and 0.886 against 0.779 on the wide run (a small win). The
market-neutral book is +0.335 with p 0.12. A factor that flips with the universe and dies when
neutralised is not a factor.

## 4. Limits, stated plainly

1. **The short leg is not a pure factor bet.** ETF and equity LS books short high-beta names, so part
   of −0.43 / −0.87 is beta timing inside the short leg. That makes the negative numbers less clean
   than "low-vol is worthless"; it does not rescue the positive ones.
2. **Monthly rebalance, daily closes, one cost per side.** A weekly version could differ; the 21-day
   lookback variant is in every class file and does not change the reading.
3. **Panels are survivorship- biased.** They are today's listed names, back-filled to 2008 or 2010.
   That flatters long-only, not long-short, so it does not weaken the conclusion.
4. **No forward row.** Nothing here can be promoted under any of the four meanings of that word
   (`docs/WHAT_PROMOTED_MEANS_2026-12-14.md`).
5. **Meme is not testable**: 2 names survive the alignment rule, below the 5-name floor.

## 5. Reproduce

```bash
cd research/daily_rules_2026-12-13
python lowvol_ls.py --cls commodity --seal-months 24 --null-draws 300
python lowvol_ls.py --cls etf       --seal-months 24 --null-draws 300
python lowvol_ls.py --summary
```

Files: `results/lowvol_ls/<class>.json`, `results/lowvol_ls/summary.md`. No network needed: the wide
panels are cached in `results/cache_wide/`.
