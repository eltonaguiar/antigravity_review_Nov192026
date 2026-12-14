# Rotating across asset classes does not beat holding them

Paper only. Not advice. Runner `research/daily_rules_2026-12-13/class_rotation.py`.
Output `results/class_rotation.json` and `results/class_rotation_crypto.json`.

## 1. The question

Every rule so far picks between names inside one class, and that has failed except for a weak ETF
lean. The one free lunch left is diversification, so this asks: **can we pick the classes instead of
the names?** The class index is the equal-weight basket of each wide panel, net of the class cost of
record. The rotation layer ranks those indices on 12-1 momentum at each month end and holds the top
N, applied from t+1. Three variants, declared before the run: `top1`, `top3`, `top3_vol` (inverse-vol
weights). Cost on the switch itself: 6.71 bp.

## 2. The result

| window | classes | pick | select | confirm | hold all classes | best single class | luck bar | shift p | verdict |
|---|---|---|---|---|---|---|---|---|---|
| 2010-06 → 2024-12 | 6 (no crypto) | `top1` | 1.061 | **0.994** | 0.802 | equity 1.209 | 0.618 | 0.661 | WEAK |
| 2018-06 → 2024-12 | 7 (with crypto) | `top1` | 1.245 | 0.915 | 1.064 | equity 1.385 | 0.920 | 0.296 | NOISE |

Two readings, both against the rule:

1. **It beats holding everything on the long window (+0.192) but fails the shift null (p 0.661).**
   Shifting the class weights in time destroys nothing, so the ranking carries no timing information.
2. **Adding crypto makes it worse than holding everything** (0.915 against 1.064). The rotation
   chased crypto after its 12-month run and ate the drawdown.
3. **The single best class beat it in both windows** (equity 1.209 and 1.385). A reader who held US
   equity needed no rotation layer. That is a look-ahead number, shown only to size the gap, not as a
   strategy.

## 3. What this closes

The allocation level was the last place breadth could help. It does not: class momentum ranks nothing
that survives a time-shift null, and the honest version of "diversify" is the equal-weight book, which
a holder can buy without a model.

Combined with the long-short low-vol result (`docs/LOWVOL_LONG_SHORT_2026-12-14.md`), the state of
this programme is now:

- **no within-class rule** beats its basket after the wide-universe check,
- **no market-neutral low-vol book** clears its bar,
- **no cross-class rotation** beats its null,
- the only positive, robust number is exposure: long-only baskets, which a fund buys directly.

## 4. Limits

1. Monthly rebalance, daily closes, one switch cost. A weekly version was not run.
2. The 2018 window is 6.5 years, and includes one crypto bull and one bear market.
3. Class indices are equal-weight, not cap-weight, so they lean to the equal-weight factor.
4. No forward row; nothing is promoted under any meaning of the word.

## 5. Reproduce

```bash
cd research/daily_rules_2026-12-13
python class_rotation.py --seal-months 24 --null-draws 300
python class_rotation.py --with-crypto --seal-months 24 --null-draws 300
```
