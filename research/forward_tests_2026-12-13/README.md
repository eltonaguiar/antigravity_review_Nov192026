# Pre-declared forward tests

A forward test here means: the rule, the cost, the price source and the pass line are written to
`registry.json` before the first forward bar exists. The runner then only counts. It cannot pick,
resize or reword.

| id | symbol | rule | cost ceiling | pass at | status 2026-12-13 |
|---|---|---|---|---|---|
| FT-2026-12-13-01 v2 | SHIBUSDT (Binance daily) | `rev5_1d` (5-day reversion, bottom decile) | 120 bp round trip | n ≥ 100 closed, PF bootstrap CI-LB > 1.0 | `insufficient`, 0 of 100 |

## Files

| file | what it does |
|---|---|
| `registry.json` | the frozen pre-declaration: rule, source, cost, pass line, fail conditions, changelog |
| `SPEC.md` | the same in prose, with the pre-freeze evidence and the honest read |
| `forward_test.py` | recorder (`--record`), gate (`--gate`), accounting replay (`--verify`), gate self-test (`--self-test`) |
| `state/<id>_trades.jsonl` | the closed forward trades; rewritten on each run, so no duplicates and no drift |
| `state/gate_latest.json` | the last gate output |

## Commands

```
python forward_test.py                # record + gate
python forward_test.py --verify       # replay the window behind the evidence; must print ACCOUNTING MATCHES
python forward_test.py --self-test    # gate on an empty, a winning and a losing book
```

On 2026-12-13: `--verify` rebuilt PF 1.529 at 120 bp on 41 trades, the same number as
`binance_check.json`. `--self-test` returned `insufficient`, `pass`, `fail` for the three books.
`--gate` returned `insufficient` at 0 of 100 trades.

The recorder reads Binance `SHIBUSDT` daily klines, not a local CSV, because the local file has 68%
identical closes and the gate would otherwise measure rounding. It needs network. If the fetch
fails, the gate says `error` — it does not fall back to the rounded file.

## Honest limits

- Full clean history at 120 bp loses (PF 0.76, n=79). The good window is the last 40%. This is not a
  promising test; it is a test that survived a null on a file with a rounding defect.
- One symbol, low trade count. A failing forward test is the expected outcome.
- Nothing here sizes, trades or is money-ready. The verdict is a research verdict.
