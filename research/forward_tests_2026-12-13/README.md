# Pre-declared forward tests

A forward test here means: the rule, the cost, and the pass line are written to `registry.json`
before the first forward bar exists. The runner then only counts. It cannot pick, resize or reword.

| id | symbol | rule | cost ceiling | pass at | status 2026-12-13 |
|---|---|---|---|---|---|
| FT-2026-12-13-01 | SHIB | `rev5_1d` (5-day reversion, bottom decile) | 120 bp round trip | n ≥ 100 closed, PF bootstrap CI-LB > 1.0 | `insufficient`, 0 of 100 |

## Files

| file | what it does |
|---|---|
| `registry.json` | the frozen pre-declaration: rule, cost, pass line, fail conditions |
| `SPEC.md` | the same in prose, with the pre-freeze evidence table |
| `forward_test.py` | recorder (`--record`), gate (`--gate`), accounting replay (`--verify`), gate self-test (`--self-test`) |
| `state/<id>_trades.jsonl` | the closed forward trades; rewritten on each run, so no duplicates and no drift |
| `state/gate_latest.json` | the last gate output |

## Commands

```
python forward_test.py                # record + gate
python forward_test.py --verify       # replay the pre-freeze window; must print ACCOUNTING MATCHES
python forward_test.py --self-test    # gate on an empty, a winning and a losing book
```

`--verify` is the check that the gate is measuring the same thing the backtest measured. On
2026-12-13 it rebuilt PF 2.735 at 120 bp on 50 trades, the same number as `meme_cost.json`.
`--self-test` on the same date returned `insufficient`, `pass`, `fail` for the three books.

## Honest limits

- The recorder re-reads a CSV that a separate job fills. If that job stops, `data_last_bar` stops
  moving and the gate stays `insufficient` — which looks like progress but is not. Check the date.
- One symbol, 50 historical trades. A failing forward test is the expected outcome, not a surprise.
- Nothing here sizes, trades or is money-ready. The verdict is a research verdict.
