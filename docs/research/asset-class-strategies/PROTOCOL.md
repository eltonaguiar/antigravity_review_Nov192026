# Shared protocol: better strategy per asset class (research only, paper only)

Fixed 2026-12-13 BEFORE any subagent run. Every subagent must follow this or its result is void.

## Scope and safety
- Work ONLY under `C:\Users\zerou\ar_meas_wt_20261213\docs\research\asset-class-strategies\<class>\`.
- Do NOT touch `C:\Users\zerou\antigravity_review_Nov192026` (dirty shared checkout) or any other repo.
- Do NOT git add/commit/push. The coordinator commits. No orders, no broker/API keys, no secrets in files.
- Python: `C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe` (`python`), has numpy/pandas/sklearn.
  `py -3` lacks sklearn. Prefer stdlib + numpy + pandas. No new installs unless unavoidable (state it).
- No visible console windows: do not launch GUI apps. Use plain python scripts.
- Never run `check_active_picks.py` or `alpha_engine/smart_picks_engine.py`.
- Data: first look for data already on disk (repo `data/`, `genome/data`, `docs/research/intraday-forecast-study/`,
  `C:\Users\zerou\findtorontoevents_antigravity` read-only). Public no-key sources allowed (Binance public klines,
  Stooq CSV, FRED public CSV, Yahoo chart endpoint via plain HTTP). Cache CSVs in your class dir; record
  SHA-256 and fetch params. If a data source fails twice, STOP that source and report it; do not loop.

## Method (all required)
1. Write `HYPOTHESES.md` FIRST: list every strategy variant you will try (the trial count N), the exact pass bar, and
   the parameter grid. Do not add variants after seeing results; if you do, increment N and say so.
2. Benchmark = EQUAL-WEIGHT buy-and-hold of the SAME universe over the SAME window (not SPY/BTC alone).
   Also report the single-index benchmark, but the EW same-universe bar decides.
3. Validation: expanding-window walk-forward, >=4 folds, purge+embargo >= holding period/label horizon. Parameters
   chosen on train only. Daily-bar signals use next-bar execution (signal at close t, trade at open or close t+1).
   No look-ahead: unit-test causality of every feature (truncate series, recompute, assert equal).
4. Costs charged per trade, per side, stated by class: CRYPTO 10 bp taker + 10 bp slippage; EQUITY/ETF 5 bp;
   FOREX 2 bp spread-equivalent; COMMODITY/FUTURES 5 bp; BOND ETF 3 bp. Report net AND gross. Also report at 2x cost.
5. Multiple testing: report N trials, Bonferroni-adjusted threshold, and Deflated Sharpe (or state why not computable).
   Best-of-N selected on the test data is NOT a result; selection must happen on train folds.
6. PASS BAR (all): net Sharpe > EW-benchmark Sharpe by a margin whose bootstrap 95% CI (block bootstrap, >=2000 resamples)
   excludes 0, AND net return >= EW benchmark net return, AND max drawdown <= EW benchmark drawdown + 5pp, AND
   survives 2x costs, AND positive excess in >= 3 of 4+ folds, AND >= 100 independent decisions (or state fewer).
   Fail any = "no improvement". A clean negative is a valid, valued result. Do NOT tune until something passes.
7. Compare to the verified current bars where they apply (audit3 classes, 2026-12-09T12:40Z): CRYPTO PF 0.8118 n=7525,
   EQUITY PF 1.0418 n=972, ETF PF 0.9868 n=593, FOREX PF 0.6758 n=217, BOND PF 0.6434 n=36, COMMODITY PF 3.872 n=5.
   Intrabar surface (money_ready_verdict.json 2026-12-09T13:24Z): CRYPTO 0.9772/3952, EQUITY 1.1507/422, FUTURES
   1.2623/100, COMMODITY 1.0498/251, FOREX 0.6231/702, ETF 0.0796/75, BOND 0.2925/43. Name which surface you compare to.
   These are signal-pick profit factors, not portfolio Sharpe; say plainly the comparison is indicative only.
8. Known traps already measured: EW buy-hold of the same universe beat SPY with no signal (Sharpe 1.01 vs 0.71 on 96
   US large caps); short-horizon OHLCV direction models fail fees (28-64x gap); survivorship in current index
   membership; do NOT rebuild a point-in-time equity universe (freebuff shipped one in PRs #1067/#1068; use a fixed
   liquid ETF/ticker list and state the survivorship caveat instead).

## Deliverables in your class dir
`HYPOTHESES.md` (pre-registered), `run.py` (single script, reproducible, `--offline` uses cached CSV), `test_causality.py`
(passing), `results.json` (every variant, every fold, gross/net/2x-cost, N, benchmarks, SHA-256 of data),
`RESULT.md` (<=60 lines: verdict PASS/NO-IMPROVEMENT, table, caveats). Run the tests and run.py yourself and quote the
real output. Final message to coordinator: verdict, the 3 key numbers, file list, anything blocked. Be exact; no hype.
