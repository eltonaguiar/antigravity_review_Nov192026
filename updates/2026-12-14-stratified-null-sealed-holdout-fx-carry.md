# Stratified null, sealed holdout, FX carry, and the vol-targeting replication

Date: 2026-12-14. Branch `docs/per-class-check-20261213`.

## What was wrong

1. The random-entry null drew entries uniformly over the confirm window. A rule that only trades
   after a volatility spike or in one trend state was compared against random days from every
   regime, so it could "beat" the null by being conditional rather than predictive.
2. The luck bar was computed over a window that had been read many times while the code changed.
   The last 40% was called out-of-sample but was no longer untouched.
3. Two hypotheses that an outside panel named with an economic mechanism (FX carry, commodity roll
   yield) had never been tested.

## What changed

- `research/daily_rules_2026-12-13/class_hunt.py`
  - `strata()` and `strat_draw()`: every null entry is drawn from the same volatility decile, the
    same trend side and the same calendar month as a real entry, relaxing the month and then the
    volatility band when a bucket is thin.
  - Both nulls are computed (uniform and stratified) and the stricter one decides the verdict.
  - Honest p-value: `(1 + #(null >= observed)) / (B + 1)`.
  - `--seal-months N` drops the last N months before anything is scored.
- `research/daily_rules_2026-12-13/fx_carry_check.py` (new): FRED 3-month interbank rates against
  the local FX closes, monthly ranking, market-neutral long-short and long-only, vol filter, cost
  7.53 bp, deflated Sharpe, block bootstrap CI, permutation null.
- `research/daily_rules_2026-12-13/voltarget_replication.py` (new): the other seat's three legs
  (vol-targeted, buy-and-hold, constant exposure) on our ETF and equity sets at our class cost.
- `research/daily_rules_2026-12-13/stats_gate.py`: `series_quality()`, which rejects a series above
  2% identical closes.

## How it was verified

- `python -c "import py_compile; py_compile.compile('class_hunt.py', doraise=True)"` → ok.
- `python class_hunt.py --cls fx --null-draws 20 --seal-months 24` → runs, prints both nulls, writes
  `results/hunt/fx.json`. First attempt raised `IndexError` in `strata()` because the weight array is
  longer than the candidate list; fixed by bounding the loop at `min(len(wv), len(keys))`.
- All 8 classes re-run at `--null-draws 300 --seal-months 24`; verdicts in §14 of the main doc.
- `fx_carry_check.py` first run failed with `TimeoutError` on FRED; the seven rate series were
  cached to `results/_fred/` with curl and the run then completed.
- `voltarget_replication.py` → `results/voltarget_replication.json`, ETF median D-A +0.0825 (9/11).

## Result

Nothing new becomes a candidate. FX carry: Sharpe -0.044, DSR 0.36, CI -0.368..0.245, p 0.072 → FAIL.
The stratified null is markedly harsher (meme null median PF 2.09 → 7.03, p 0.117 → 0.552).
The other seat's vol-targeting claim reproduces on our data (+0.0825 vs +0.0756 median).
Commodity roll yield stays open: no free second-month contract data (Yahoo 429, Stooq symbol absent,
Nasdaq 403).
