# Pre-declared forward test FT-2026-12-13-01 — SHIB 5-day reversion

Frozen 2026-12-13, before any forward bar exists. The last SHIB bar in the data is 2026-12-05.

## What the test is

One rule on one symbol, paper only:

- **Symbol:** SHIB (data/meme-coin/SHIB_USD.csv, daily close).
- **Rule `rev5_1d`:** long when the 5-bar return is below the 10th percentile of the trailing
  252-bar 5-bar returns. Exit when the condition is false. Decide on bar close *t*, hold from *t+1*.
- **One position, long only, no leverage.** No size change, no hand filtering, no extra symbol.

## Why this rule is pre-declared and not just reported

It is the only rule of 19 families that beat a random-entry null at 300 draws
(PF 3.19, null p95 1.34, p = 0.000). It survives 120 bp per round trip and dies at 200 bp.
Every other class sat inside its null, so this is a single lead, not a system. A single lead needs a
forward clock, not a bigger backtest.

## The numbers that must not change

| item | value |
|---|---|
| cost ceiling | 120 bp per round trip (maker-only, stop-limit entries) |
| pass: closed trades | n ≥ 100 |
| pass: profit factor | bootstrap 5th percentile of PF > 1.0 (2,000 draws, seed 13) |
| reported apart | first 50 closed trades |
| fail | PF CI-LB ≤ 1.0 at n ≥ 100, or PF < 1.0 on the first 100 trades |

## What it may not do

- Resize on results, add a symbol, or change the cost ceiling after the first forward trade.
- Count a re-run as a new test. The recorder rewrites the same state each run.
- Claim the verdict before n ≥ 100 closed trades. Until then the gate says `insufficient`.

## Evidence before the freeze

| cost (bp round trip) | PF | n | win rate | total | max DD |
|---|---|---|---|---|---|
| 40 | 4.69 | 50 | 0.36 | +254% | −14.1% |
| 80 | 3.49 | 50 | 0.36 | +137% | −14.8% |
| 120 | 2.74 | 50 | 0.36 | +59% | −19.4% |
| 200 | 1.83 | 50 | 0.36 | −29% | −43.6% |
| 400 | 0.85 | 50 | 0.34 | −91% | −90.9% |

Out-of-sample window 2024-06-07 → 2026-12-05, 911 bars. Winning rate is low (0.36): the edge is in
the size of the winners, so a long unlucky run is expected. That is why the gate uses the bootstrap
lower bound and not the point estimate.

DOGE fails the same rule at 80 bp. Do not add DOGE to this test.

## Known fragility, measured after the freeze and before any forward bar

The rule needs the close it is read on. With one extra bar of delay — signal at *t*, fill at *t+2* —
SHIB falls from PF 2.58 to 0.76 at 120 bp. DOGE falls to 0.75 and WIF to 0.62. The whole edge is the
single bar after the signal.

This does not change the pass line, because it was measured before the first forward trade. It does
change what the recorder must log: **the fill bar, not only the price.** A forward book that enters
one bar late will show PF near 1 and look like decay when it is an execution failure.

Parameter stability is better: 9 of 9 cells clear PF 1.0 on SHIB when the drop window is 3, 5 or 10
bars and the decile is 5%, 10% or 20%. Source: `../daily_rules_2026-12-13/results/robustness.json`.

## How to run

```
cd research/forward_tests_2026-12-13
python forward_test.py --record --gate
```

`--record` rewrites `state/FT-2026-12-13-01_trades.jsonl` from bars after the freeze.
`--gate` prints `insufficient`, `pass` or `fail` against the table above.
