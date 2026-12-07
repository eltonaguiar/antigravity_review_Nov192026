# Evidence reduction: 231 advertised strategies -> 1 survivor

Generated 2026-12-08T00:30Z from `docs/all_trades_canonical.json` (105,026 trades) and `docs/strategies_hub.json`.
Gate state: **BLOCKED. 0 proven. No capital.** Nothing below is a recommendation.

## The funnel

| step | control applied | strategies left |
|---|---|---|
| 0 | advertised in the hub | 231 |
| 1 | dedupe identical return series (4 pairs are the same strategy under two ids) | 227 |
| 2 | recompute t on **non-overlapping** trades | 219 ranked, 59 with n>=50 and t>=2 |
| 3 | Bonferroni over 219 tests (per-test alpha 2.28e-04, t threshold 3.69) | 9 |
| 4 | chronological 70/30 **out-of-sample** split, OOS t>=2 with positive mean | 5 |
| 5 | **universe control** — rule must not rest on hindsight-selected names | 1 |

## What each control killed

- **Overlap.** `HERMES-CRYPTO-MTF20-50` t=14.49 on 1,859 trades became t=2.71 on 127 non-overlapping
  (14.6x overlap). `MTF20-100` 14.14 -> 3.28. Both traded BTC-USD only with a fixed 21-day hold, which
  compounds to +127% / +159% annualised - the signature of a signal and a fill sharing one bar.
- **Price identity.** `VOLTREND20` reconciled on only 6.6% of 4,412 trades (gross +3.702% vs implied
  +2.775%) and is void. Passing identity is necessary, not sufficient: `ETF-SWEEP-1` passed 100% yet
  drops to t=1.37 with non-overlapping trades.
- **Multiple testing.** 59 nominal survivors at t>=2 shrink to 9 once 219 simultaneous tests are
  accounted for.
- **Out of sample.** The crypto breakout family dies: `MTF20-100` OOS t=0.86, `RANGEBRK` 0.98,
  `BBBREAK` 1.23.
- **Universe.** `HEN-TAC-EQ-MOM12` (t=4.96) and `HEN-TAC-EQ-DONCH55` (4.07) trade exactly AAPL, MSFT
  and NVDA across 1982-2026. A cross-sectional momentum rule measured on the three greatest winners of
  the sample period cannot separate rule from universe choice. Momentum on honest 10-15 name panels
  lands at median t=2.68 against 4.04 for the hand-picked names - a **survivorship premium of +1.36
  t-points**.

## The one survivor

`E1-MIMO` - pair-spread mean reversion over a 15-symbol panel (QQQ+SPY, GLD+QQQ, GLD+IEF, ...).
169 non-overlapping trades, in-sample t=3.02, out-of-sample t=2.30, OOS mean +1.143%.

Open objection, unresolved: **+1.143% OOS against 10bps round-trip means slippage and spread, not
signal, decide whether this is real.** Until a cost/slippage stress test is run and the pair leg
execution is shown to be achievable, this candidate is unproven.

## What is actually blocked

The forward clock cannot start at all: the repository contains **no price panel**.
`data/cache/hub_scan` does not exist, `data/` holds zero csv/parquet files, and the 17 CSVs present are
unrelated (12_INSIDER, 42_HARVEST_UPGRADE), while 44 strategies declare `data/cache/hub_scan (daily OHLC
panel)` and 75 declare yfinance. See `docs/review_2026-12-07/forward_data_blocker.json`.

## Reading

Every edge this book has produced collapsed the moment a mundane control was applied - overlap, price
identity, dedupe, multiple testing, out-of-sample, universe selection. That sequence, not any single
t-statistic, is the finding. The defensible claim is: *ETF/sector/spread momentum runs at roughly
t~2.7 on an honest panel; of everything tested only E1-MIMO also survives out-of-sample; and it is thin
against costs.*

## Iterations 9-17: four more controls, and the benchmark that settles it

| control | finding |
|---|---|
| **universe** | MOM12 (t=4.96) and DONCH55 (4.07) trade only AAPL/MSFT/NVDA. Momentum on honest 10-15 name panels = median t=2.68 vs 4.04 for hand-picked names -> **survivorship premium +1.36 t-points**. |
| **cost normalisation** | the ledger's own cost basis runs 0-60 bps across strategies (a 6,000x spread, 18,653 trades at null). Re-priced per asset class, the crypto MTF family falls to OOS t=0.86; only 7 of 39 verifiable strategies survive OOS. |
| **evidence quality** | 39 of 231 strategies are fully verifiable (25.1% of trades), 163 partial, 29 have no prices at all. The verifiable subset contains **no diversified strategy** - all seven OOS survivors are single-symbol timing rules. |
| **buy-and-hold** | across 77 single-instrument strategies, **63 lose to holding the same asset**, median -4.0 pp of CAGR per year. |

### The only class that beats its benchmark

14 of 77 beat buy-and-hold, but five of those beat a **structurally decaying volatility ETN** (VXX/UVXY
lose 38-73% a year by construction), and one is long the decaying instrument rather than short it.
Two are genuine short-volatility harvesters:

| strategy | mean/trade | worst trade | worst 5 consecutive | skew |
|---|---|---|---|---|
| HRV-OPT-1 (short VXX) | +1.57% | -36.6% | -54.5% | -1.12 |
| HERMES-N06 (short VXX) | +1.00% | -82.0% | -86.6% | -2.18 |

That is a **tail-risk-short position sizing decision**, not an alpha claim.

### Ledger data defects found along the way

7 trades report net_pct <= -100% (impossible unlevered): VOLTREND20 x4 (lev 2.55 explains it), CM-12 -286.9%,
FU_CRUDE_MR -134.1%, OP-02-PROXY - all with lev null. 67 trades are worse than -50%. E1-MIMO carries no
prices at all (0/169) and no hold_days.
