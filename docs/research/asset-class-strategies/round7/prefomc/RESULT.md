# R7-02 PRE-FOMC DRIFT - RESULT

**Verdict: NO-IMPROVEMENT for all 4 variants** (W1/W0 x scheduled-only/all-announcements).
Every variant kills on all four rules: excess Sharpe < 0.5, CI lower bound <= 0, < 3/5 folds positive,
2x-cost net return < SPY buy-and-hold. None is close to the Bonferroni bar z = 3.7365 (all z < 0:
the strategy is *worse* than the deciding benchmark).

Window 2004-01-02 .. 2026-12-10 (n = 5772 trading days). SPY=SPY_ohlcv, cash=DTB3 (lagged 1 bd), IEF=IEF_ohlcv.
Announcement days: scheduled 183 (8/yr; 2020=7 because the March regular meeting was superseded by the
2020-03-15 emergency action), all = 211 (28 unscheduled).

## Benchmarks
| benchmark | total return | excess-over-cash Sharpe |
|---|---|---|
| B1 EW{SPY,IEF} monthly, 5bp (decides) | 383.8% | **0.6265** |
| B2 SPY buy-and-hold | 857.6% | 0.5270 |

## Variants (excess-over-cash Sharpe; z = Sharpe-diff vs B1 / block-bootstrap SE, 20-day blocks, 2000 resamples)
| variant | ex-Sharpe | 95% CI of Sharpe | diff vs B1 | 95% CI of diff | z | 2x-cost total | folds +ve | causal? |
|---|---|---|---|---|---|---|---|---|
| W1_scheduled | 0.3150 | [-0.096, 0.712] | -0.3115 | [-0.879, 0.245] | -1.10 | 58.2% | 2/5 | yes |
| W0_scheduled | 0.3746 | [-0.034, 0.752] | -0.2519 | [-0.795, 0.277] | -0.93 | 45.6% | 1/5 | yes |
| W1_all | 0.0224 | [-0.397, 0.561] | -0.6041 | [-1.059, -0.095] | -2.36 | 21.3% | 0/5 | **no (look-ahead)** |
| W0_all | 0.1364 | [-0.246, 0.711] | -0.4901 | [-0.966, 0.133] | -1.75 | 33.3% | 1/5 | **no (look-ahead)** |

W1 = long from close(d-1) to announcement-day close (proxy for 14:00; no intraday bar). W0 = overnight only
(close(d-1) -> open(d)). Costs 5bp/side, 2 sides per event.

## Drift itself (hold-day excess return)
| variant | mean/day | hit rate | t-stat | n |
|---|---|---|---|---|
| W1_scheduled | +0.135% | 0.475 | 1.51 | 183 |
| W0_scheduled | +0.085% | 0.508 | 1.80 | 183 |
| W1_all | +0.012% | 0.479 | 0.11 | 211 |

The pre-announcement drift is positive but weak and not significant (|t| < 2), and it is dwarfed by the
opportunity cost of sitting in T-bill 96.8% of the time: total return 90.0% (W1) / 74.8% (W0) vs 857.6% for SPY B&H.
Negative hit rate < 0.5 with positive mean = a few big up days carry it (fragile).

## Feb-2018 / 2020 episodes (do they fall on FOMC days?)
- Feb-2018: worst day 2018-02-05 (SPY -4.18%) is **not** an FOMC day.
- Feb-Mar-2020: 2020-02-24 (-3.32%), 02-27 (-4.49%), 03-12 (-9.57%) are **not** FOMC days.
  2020-03-16 (mapped from the Sunday 2020-03-15 emergency action) **is** an unscheduled announcement day,
  SPY -10.94%. The "all" variant is long into that day - which is why the all-variant Sharpe collapses
  (W1_all 0.022 vs W1_scheduled 0.315).

## Causality
`test_causality.py` passes: cash lag, cost charge, price truncation, and scheduled-only calendar invariance.
Scheduled meeting dates are published in advance, so the scheduled-only variants are knowable before close(d-1).
Unscheduled statement days are only known on the day, so the "all" variants are look-ahead; the truncation
test shows the mismatch on exactly the 28 unscheduled days. They are reported as a diagnostic upper bound only.

## Data
FOMC calendar `fomc_dates.csv` SHA-256 `309d76835c15de1974454d89e82fc3819242f396b25ab6995537969a9b695e80`
(from federalreserve.gov fomccalendars.htm + fomchistorical<year>.htm; plain HTTP worked, BrowserOS neo not needed).
Data SHAs and every number are in `results.json`.
## Caveats
- W1 exits at the announcement-day close (proxy), so it includes the post-14:00 afternoon; the true pre-14:00 window could differ.
- "All announcements" includes a few non-meeting statement dates (e.g. 2007-06-18 is the June-28 statement's file name); this only affects the non-causal diagnostic variants.
- 5bp/side is a friendly cost for a 2-trade-per-event strategy; 2x cost already turns the best variant (W0) from +74.8% to +45.6% total.
