# Daily rules, 2026-12-13

Code and measured output behind `docs/PER_CLASS_STRATEGY_AND_ML_CHECK_2026-12-13.md` section 7.

| file | what it does | output |
|---|---|---|
| `class_scorecard.py` | one simple rule per family vs buy-and-hold, per class | `results/class_scorecard.json` |
| `sweep.py` | 19 rule families; pick on the first 60%, judge on the last 40%, against a luck bar | `results/strategy_sweep.json` |
| `walkforward.py` | re-pick the rule each year on the two years before it; also the no-selection ensemble | `results/walkforward.json` |
| `cross_section.py` | 12-1 relative strength, monthly, top third, vs an equal-weight basket | `results/cross_section.json` |
| `challenger.py` | per-trade profit factor, win rate, trade count per rule | `results/challenger.json` |
| `null_test.py` | 300 random-entry books of the same length and count, to separate skill from drift | `results/null_test.json` |
| `meme_cost.py` | cost ladder (40 → 400 bp) on the one rule that beat its null | `results/meme_cost.json` |
| `robustness.py` | same rule on DOGE/SHIB/WIF: by year, with a one-bar entry delay, and across a 3×3 parameter grid | `results/robustness.json` |
| `stale_check.py` | share of identical closes per series and per year; rule rerun on changed rows only | `results/stale_check.json` |
| `altfeed_check.py` | same rule on yfinance `SHIB-USD` / `DOGE-USD` / `WIF-USD` | `results/altfeed_check.json` |
| `binance_check.py` | same rule on unrounded Binance daily klines (public endpoint), cached to CSV | `results/binance_check.json`, `results/*_daily.csv` |
| `crypto_search_clean.py` | 28 rule cells on 11 clean Binance coins: select/confirm, luck bar, cost ladder, random-entry null | `results/crypto_search_clean.json` |
| `xs_crypto.py` | weekly long-short cross-section (7/30/90-day return), market neutral, random-portfolio null | `results/xs_crypto.json` |
| `equity_etf_search.py` | sector ETF momentum, monthly, top 1/3/5, with a 200-day filter, vs equal weight and SPY | `results/equity_etf_search.json` |
| `tom_check.py` | turn-of-month on SPY and sectors, with T-bill cash and a random-day null | `results/tom_check.json` |
| `voltarget_check.py` | vol targeting vs hold and vs fixed weights, with a block-permuted null | `results/voltarget_check.json` |

## How to run

The scripts expect the price files from the `edgeml_repo` checkout:

- `data/{crypto,forex,commodity,meme-coin}/*.csv` under the home directory
- `results/{SPY,QQQ}_daily.csv` inside the repo
- network for `yfinance` (equity, bond ETF, futures)

They pin one thread and drop to idle priority, so a run does not take the desktop to 100% CPU.

```
python sweep.py
python walkforward.py
python cross_section.py
python challenger.py && python null_test.py
python meme_cost.py
```

Prices are not committed here. Re-runs with different data will not match these numbers exactly.

## Reading the results

`sweep.py` and `walkforward.py` compare Sharpe against buy-and-hold. `challenger.py` reports profit
factor in the units of the honest ledger, but a per-symbol PF is **not** comparable with a pooled
ledger PF. `null_test.py` is the verdict: 6 of 7 classes sit inside the random-entry null, and only
`rev5_1d` on meme coins beats it.
