# Universe probe - six hub candidates (point-in-time / broader universe)

Generated 2026-12-27T17:53:58+00:00 by `tools/universe_probe_candidates.py`.

## Question

Do ETF-SWEEP-1/2, HEN-TAC-EQ-RSI2, HRV-EQU-1, HERMES-N02 and R3-MIMO keep their measured edge on a point-in-time / broader universe?

## Decision rule (declared before reading the numbers)

A candidate KEEPS ITS EDGE only when, on the point-in-time arm:

1. mean net %/trade > 0 and >= 50% of the same-mechanics baseline mean;
2. entry-date clustered t >= 2.0 (same-day cross-sectional entries count once);
3. greedy non-overlapping mean > 0 (one position at a time);
4. 70/30 chronological OOS split mean > 0.

These are screening bars, not proof. Snapshot replay is in-sample only.

## Result

| candidate | arm | n | mean % | t iid | t clustered | PF | non-ovl mean % | t non-ovl | OOS split mean % | symbols |
|---|---|---|---|---|---|---|---|---|---|---|
| ETF-SWEEP-1 | filed 5 ETFs (repro) | 765 | +1.747 | 6.89 | 5.61 | 1.94 | +0.973 | 1.37 | +1.067 | 5 |
| ETF-SWEEP-1 | PIT 35 ETFs, same window | 765 | +0.976 | 2.45 | 1.89 | 1.3 | +1.192 | 0.93 | +1.553 | 31 |
| ETF-SWEEP-1 | PIT 35 ETFs, full history | 978 | +0.938 | 2.8 | 2.12 | 1.3 | +0.390 | 0.4 | -0.671 | 31 |
| ETF-SWEEP-2 | filed 5 ETFs (repro) | 753 | +1.643 | 6.49 | 5.43 | 1.87 | +1.915 | 2.79 | +1.907 | 5 |
| ETF-SWEEP-2 | PIT 35 ETFs, same window | 753 | +1.371 | 3.35 | 2.44 | 1.45 | +1.059 | 0.84 | +2.645 | 29 |
| ETF-SWEEP-2 | PIT 35 ETFs, full history | 966 | +1.218 | 3.57 | 2.6 | 1.4 | +1.863 | 1.88 | +4.152 | 29 |
| HEN-TAC-EQ-RSI2 | filed 3 equities (repro) | 3331 | +0.549 | 5.18 | 4.87 | 1.28 | +0.340 | 2.26 | +0.313 | 3 |
| HEN-TAC-EQ-RSI2 | PIT 38 OHLC | 27897 | +0.104 | 5.05 | 4.68 | 1.1 | -0.476 | -5.31 | -0.840 | 38 |
| HRV-EQU-1 | filed 5 names (repro) | 233 | +3.626 | 6.02 | 6.05 | 3.45 | +4.703 | 4.04 | +4.371 | 5 |
| HRV-EQU-1 | PIT 38 OHLC | 1532 | +0.626 | 4.15 | 3.33 | 1.38 | +0.985 | 1.45 | +3.273 | 38 |
| HRV-EQU-1 | PIT 35 ETFs only | 1396 | +0.177 | 1.36 | 0.73 | 1.11 | +0.251 | 0.46 | +1.116 | 35 |
| HERMES-N02 | filed 3 coins, close-only 2021+ | 201 | +4.378 | 2.55 | 2.45 | 1.8 | +4.280 | 1.37 | -0.217 | 3 |
| HERMES-N02 | PIT 56 coins, close-only 2021+ | 3292 | +1.750 | 3.35 | -0.61 | 1.2 | +6.572 | 1.48 | +0.677 | 56 |
| R3-MIMO | filed 6 coins, close-only 2021+ | 179 | +4.999 | 2.79 | 2.28 | 2.07 | +3.217 | 1.43 | -2.278 | 6 |
| R3-MIMO | PIT 56 coins, close-only 2021+ | 1482 | +4.430 | 5.61 | 0.68 | 1.6 | +4.037 | 0.92 | +2.776 | 56 |

## Verdicts

- **ETF-SWEEP-1** - FAILS (edge not kept): entry-date clustered t 1.89 < 2.0
- **ETF-SWEEP-2** - KEEPS ITS EDGE
- **HEN-TAC-EQ-RSI2** - FAILS (edge not kept): mean retention 19% < 50% of baseline; greedy non-overlap mean <= 0; 70/30 OOS split mean <= 0
- **HRV-EQU-1** - FAILS (edge not kept): mean retention 17% < 50% of baseline
- **HERMES-N02** - FAILS (edge not kept): mean retention 40% < 50% of baseline; entry-date clustered t -0.61 < 2.0
- **R3-MIMO** - FAILS (edge not kept): entry-date clustered t 0.68 < 2.0

## What changed between the filed and point-in-time arms

- **ETF-SWEEP-1**: 35-ETF tracked panel includes bond, FX, commodity and sector ETFs; top-3 of 35 is a stronger selection than top-3 of 5. Non-overlap t is reported for transparency; a 3-position portfolio does not map one-to-one to one position at a time.
- **ETF-SWEEP-2**: 35-ETF tracked panel includes bond, FX, commodity and sector ETFs; top-3 of 35 is a stronger selection than top-3 of 5. Non-overlap t is reported for transparency; a 3-position portfolio does not map one-to-one to one position at a time.
- **HEN-TAC-EQ-RSI2**: no delisting-inclusive daily equity panel exists in the repo; the broad arm is the 3 equities plus 35 tracked ETFs (mostly ETFs, lower-vol than single stocks). The engine (docs/code/tools/ta_candle_sweep.py) is imported, not re-implemented.
- **HRV-EQU-1**: filed ledger starts 2012-01-01 (data-window artifact); both arms slice at the same start. Row cost_bps_rt is 10 (ledger uses 10bps per cost restatement; rule text says 5bps).
- **HERMES-N02**: the 56-symbol panel starts 2021-01-01 and carries closes only, so this arm cannot replay the filed 2014-2026 ledger; it compares 3 coins vs 56 coins over the same 2021-2026 window with the same close-only mechanics.
- **R3-MIMO**: the 56-symbol panel starts 2021-01-01 and carries closes only; the signal, BTC regime gate, 20-bar hold and 40bps cost are kept, next-open entry becomes next-close, no stop is used by this rule anyway. Compares 6 coins vs 56 coins over the same window.

## Limitations

- No delisting-inclusive instrument is in any tracked panel. Symbol selection is no longer
  performance-selected; closure survivorship (instruments that stopped trading) remains untested.
- The crypto broad arm uses a 56-symbol daily close-only panel starting 2021-01-01; it cannot
  replay the filed 2014+ ledger or the intrabar ATR stop. It compares 3/6 coins vs 56 coins over
  the same window with the same close-only mechanics.
- The stock/ETF broad arm uses the 35 tracked ETFs plus the 3 tracked equities; a wider daily
  equity panel is not in the repo.
- The probe measures rules as filed; a changed parameter or universe rule would be a new test.
