# PREREG round 21 - Yahoo 5y crypto panel restoration + round-7 gate re-measurement

Written 2026-12-16 08:41 EST, BEFORE any computation. This file is not edited after results.

## Item taken from the honest backlog
Round 20 backlog item 2: "The Yahoo-sourced panels (round 7 cross-dataset gate) are gone from scratch;
re-fetching them is the next non-live item that would add data rather than re-read the same panel."
Round 7's gate (round 2026-12-14, verdict NOT_PROVEN) read 8 Yahoo 5y daily crypto panels from
scratch/yf2/<SYM>-USD.json; those files were pruned from scratch. This round restores them by
re-fetching from Yahoo (public, free, no key), verifies each panel loads with ~1827 daily bars
spanning ~2021-12-13..2026-12-13, then re-runs round 7's gate against the re-fetched panels.
No new hypothesis, no tuning, no OOS parameter estimation.

## Fixed definitions (copied unchanged from compute_round7_gate_yahoo5y.py / round 7)
- Symbols: BTCUSDT ETHUSDT SOLUSDT XRPUSDT NEARUSDT BNBUSDT ADAUSDT DOGEUSDT
  (fetched as BTC-USD … DOGE-USD via yfinance).
- Data: Yahoo 5y daily closes, equal-weight 8-name portfolio, OOS from 70% of bars, 6 bps/side,
  flat start.
- Gate pass rule (standing rule, round 7): PROVEN only if ALL of
  (1) champ OOS SR > base OOS SR, (2) both disjoint OOS halves champ > base, (3) 5000-draw
  bootstrap 95% CI of mean daily difference excludes zero, (4) n_OOS >= 100; else NOT_PROVEN.
- Expected result: NOT_PROVEN reproduces (round 7 stored gate: full OOS better true, both-halves
  better false, boot CI excludes zero false, n_OOS 548 >= 100 -> NOT_PROVEN). A faithful re-fetch
  must reproduce the same NOT_PROVEN verdict; any divergence is reported as data-fidelity issue,
  not silently resolved.

## Pre-registered expectation
All 8 panels re-fetch and load (~1827 bars each); re-run gate reproduces round 7's NOT_PROVEN
verdict; panels written to scratch/yf2/<SYM>-USD.json in the round-7 chart JSON format.

Paper only, zero capital, no trade recommendation.
