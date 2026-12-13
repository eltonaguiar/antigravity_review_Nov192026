# FT-2026-12-13-02 — QQQ volatility-target book

Paper only. Frozen 2026-12-13, before any forward bar exists. The last QQQ bar in the data is
2026-12-11.

## The book

| item | value |
|---|---|
| instrument | QQQ daily close (yfinance) |
| weight | min(1.0, 0.15 / 20-day realised vol), decided on the close, held next day |
| leverage | none, weight is capped at 1.0 |
| cash | the uninvested part earns the 13-week T-bill yield (^IRX) |
| cost | 6.71 bp per round trip, charged on the daily change in weight |
| rebalance | every day, by the weight rule |

## What it is not

It is **not alpha**. The backtest says the gain over buy-and-hold is mostly lower exposure. A fixed
60% weight gets 0.86 confirm Sharpe against 0.93 for the rule, so only +0.07 is left for the timing,
and that is the part the forward clock has to test.

## Pass line, frozen

At n ≥ 250 forward days, both:

1. Sharpe of the book ≥ Sharpe of QQQ buy-and-hold on the same window.
2. Worst drawdown of the book ≤ 65% of the buy-and-hold drawdown.

The fixed 60% weight book is reported next to it on every run, but it is not gated, because the
point of the book is drawdown, not beating a constant weight.

## Evidence before the freeze

Confirm window = last 40% of 2005-2026, cash from ^IRX, cost 6.71 bp.

| book | Sharpe | drawdown | total |
|---|---|---|---|
| QQQ 15% vol target | 0.93 | −20.8% | +214% |
| QQQ fixed 60% weight | 0.86 | −21.7% | +173% |
| QQQ buy-and-hold | 0.79 | −35.1% | +312% |

Block-permuted null (weights shuffled in 20-day blocks, 200 draws): p50 0.768, p95 0.918,
observed 0.93, p = 0.025. On SPY the same test gives p = 0.055 and on equal-weight sectors p = 0.085,
so this is a QQQ result, not a general one.

## How to run

```
cd research/forward_tests_2026-12-13
python voltarget_forward.py            # record + gate
python voltarget_forward.py --verify   # replay the confirm window; must print replay_matches_evidence true
```

On 2026-12-13 `--verify` rebuilt Sharpe 0.929, drawdown −20.8%, +213.8% total, against buy-and-hold
0.791 / −35.1%, so the runner measures the same book as the backtest. The gate reads
`insufficient`: 0 forward days.

## Not allowed

- Raising the leverage cap above 1.0.
- Changing the target vol or the pass line after the first forward day.
- Reporting the book without the fixed 60% control beside it.

## Why it is worth a clock at all

It is the only rule in the 2026-12-13 search round that kept a positive edge over a matched-exposure
control and survived a block-permuted null. That is a small claim, and the forward test is built to
falsify it, not to promote it.
