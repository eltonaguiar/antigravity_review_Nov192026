# Pre-declared forward test FT-2026-12-13-01 — SHIB 5-day reversion (exchange feed)

Frozen 2026-12-13, before any forward bar exists. Version 2 changes the price source only.

## What the test is

One rule on one symbol, paper only:

- **Symbol:** SHIBUSDT, Binance daily close, full precision.
- **Rule `rev5_1d`:** long when the 5-bar return is below the 10th percentile of the trailing
  252-bar 5-bar returns. Exit when the condition is false. Decide on bar close *t*, hold from *t+1*.
- **One position, long only, no leverage.** No size change, no hand filtering, no extra symbol.

## Why this rule is pre-declared and not just reported

It was the only rule of 19 families that beat a random-entry null on the rounded file
(PF 3.19, null p95 1.34, p = 0.000). A single lead needs a forward clock, not a bigger backtest.

## The numbers that must not change

| item | value |
|---|---|
| cost ceiling | 120 bp per round trip (maker-only, stop-limit entries) |
| pass: closed trades | n ≥ 100 |
| pass: profit factor | bootstrap 5th percentile of PF > 1.0 (2,000 draws, seed 13) |
| reported apart | first 50 closed trades |
| fail | PF CI-LB ≤ 1.0 at n ≥ 100, or PF < 1.0 on the first 100 trades |
| fail (data) | more than 10% of the last 90 closes identical |

## Version 2: why the source changed

The local file and yfinance `SHIB-USD` both have 68% identical daily closes. Binance `SHIBUSDT` has
1.3% over 2,044 bars. The rule was measuring rounded prints, so the source changed to the exchange
feed. The rule, the cost ceiling and the pass line did not change. This was done before the first
forward trade, and the reason is written in `registry.json`.

## What the clean data says, honestly

Binance `SHIBUSDT`, 2021-05-10 → 2026-12-13, cost 120 bp:

| window | trades | PF |
|---|---|---|
| full history | 79 | **0.76** |
| last 40% (2024-12 → 2026-12) | 41 | 1.53 |

The rule loses at 120 bp over the full clean history and wins only in the recent window. On the
rounded file it reads PF 2.58 over 88 trades. So the registered test is not "a good rule waiting
for a clock"; it is a rule with a bad full-history record and one good window. The gate is the only
thing that can decide it, and the prior is not favourable.

## What it may not do

- Resize on results, add a symbol, or change the cost ceiling after the first forward trade.
- Count a re-run as a new test. The recorder rewrites the same state each run.
- Claim the verdict before n ≥ 100 closed trades. Until then the gate says `insufficient`.
- Judge on the rounded yfinance or local CSV.

## Known fragility

- **One bar of delay kills it.** On the rounded series SHIB drops from PF 2.58 to 0.76, DOGE to 0.75
  and WIF to 0.62 at 120 bp. The edge is the single bar after the signal, so the fill must happen at
  the close that carries the signal, and the recorder must log the fill bar.
- **Parameters are not the problem.** On the rounded SHIB series 9 of 9 cells clear PF 1.0 across a
  3/5/10-bar drop window and a 5/10/20% decile.
- **Two-sidedness.** On the rounded SHIB series shorting the top decile also pays (PF 1.45), so the
  effect there is reversion and not only drift. On the clean exchange series that check has not been
  run yet.

Sources: `../daily_rules_2026-12-13/results/{robustness,stale_check,binance_check}.json`.

## How to run

```
cd research/forward_tests_2026-12-13
python forward_test.py --record --gate   # needs network for the Binance bars
python forward_test.py --verify          # replay the last 40%; must print ACCOUNTING MATCHES
python forward_test.py --self-test       # gate on an empty, a winning and a losing book
```
