# Per-class reviewer brief (2026-12-14)

You are reviewing ONE asset class in a paper-trading research repo and trying to beat the current
best configuration for that class, honestly.

## Where things are

- Repo: `C:/Users/zerou/AppData/Local/hermes/cache/scratch/ar62`
- Data: daily CSVs in `C:/Users/zerou/diag/edge/data` (read-only; one CSV per symbol, `Date,Close,...`)
- Run Python from the repo directory with:

```
cd /c/Users/zerou/AppData/Local/hermes/cache/scratch/ar62
export PATH="/c/Users/zerou/AppData/Local/hermes/tools/python-3.14.9+20261021-win32-x64:/c/Program Files/Git/cmd:$PATH"
export PYTHONPATH="C:/Users/zerou/AppData/Local/hermes/installs/a8262fcfeeebccaf/environments/74599a5204584f35be68a91493253c33/venv/Lib/site-packages"
python - <<'PY'
...
PY
```

- Key modules (read them before writing code):
  - `tools/class_vol_prediction.py`: `universes()`, `frame(symbol)`, `ols_fit`, `ols_pred`, `perf`,
    `COST_BPS_RT`, `IS_END = "2019-12-31"`, `OOS_START = "2020-01-01"`, `FEATURES`.
  - `tools/leverage_frontier.py`: `class_book(cls, syms, model, cap, target, floor, cost, rf)` returns
    (strategy daily returns, hold daily returns), OOS only. rf is either a float daily rate or a
    pandas Series of daily decimal rates.
  - `tools/mdd_block_bootstrap.py`: `class_pair(cls, cfg, rf)` returns (strategy, hold) OOS series and
    `bootstrap(s, h, samples, block_mean, seed)` gives the paired stationarity-bootstrap probabilities.
    `rf_series()` loads the FRED daily 3-month T-bill series from `data/fred_dgs3mo.csv`.
  - `tools/static_vol_ablation.py`: `naive_trailing_vol_series(cls, cfg, rf, window=20)` — the
    parameter-free 20-day trailing-vol scaler.
  - `docs/leverage_frontier_real_rf.json`: grid of all configs tested per class with real rf.
  - `docs/block_bootstrap.json`, `docs/static_vol_ablation.json`, `docs/class_vol_prediction.json`.

## The rules of an honest config (do not break these)

1. The volatility model is fitted ONLY on observations with date <= 2019-12-31 (in-sample). All
   reported performance is on the OOS window from 2020-01-01 onward. Never fit, select or tune on
   OOS with the claim that it is OOS; any config selected by looking at OOS is a grid-search
   artefact — report it as such.
2. Exposure w_t = clip(max(floor, target_vol / predicted_vol_t), floor, cap). No look-ahead: the
   prediction at t uses data up to t; the return earned is `ret_next` (t+1).
3. Costs: `COST_BPS_RT[class] / 1e4` charged on |w_t - w_{t-1}| (round-trip bps per unit turnover).
4. Cash: if w < 1, the uninvested (1-w) earns the daily FRED rate; if w > 1, the borrowed (w-1) costs
   daily rf + 1%/252.
5. Only use data already in the repo (`C:/Users/zerou/diag/edge/data`). Do not fetch new data.

## What is currently the best for your class (baseline)

Read `docs/leverage_frontier_real_rf.json` -> `classes[<CLASS>]`: `hold` is the equal-weight
buy-and-hold of the class panels over the same OOS window; each `grid` item is a (cap, target_vol,
floor) config; `dominating` are the configs with higher CAGR AND smaller max drawdown than hold.

## What to try (at least 4 candidates, at least 2 distinct families)

- a finer/larger grid: cap in {1.0, 1.25, 1.5, 1.75, 2.0}, target_vol in {0.05, 0.075, 0.10, 0.125,
  0.15, 0.20, 0.25, 0.30}, floor in {0.0, 0.25, 0.5, 0.75, 1.0};
- alternative volatility forecasts: 20-day (and 60-day) trailing realised vol, EWMA (lambda 0.94),
  50/50 blend of OLS and trailing vol, OLS trained on fewer features;
- a simple regime filter (e.g. exposure halved when predicted vol > 90th percentile), if it helps;
- per-symbol weighting variants: equal weight (default), inverse-vol weight, or drop the worst
  symbol and report that honestly;
- a 2x cost stress on the winner.

## Output — write ONLY inside `reports/agent_reviews/<CLASS>/`

- `result.json`: {"class": ..., "baseline": {...}, "candidates": [{name, description, params,
  cagr_pct, max_dd_pct, sharpe, dominates_hold, cost_stress_x2: {...}, notes}], "winner": {...},
  "delta_vs_baseline": {...}, "verdict": "..."}
- `notes.md`: 20-40 lines, what you tried, what worked, what did not, caveats.
- `script.py`: the script that reproduces your numbers.

Do NOT modify any file outside your own `reports/agent_reviews/<CLASS>/` directory, do NOT run tools
with `--write`, do NOT git commit or push, do NOT touch `docs/`, `tools/`, `data/`, `updates/`.
Keep the whole task under ~12 minutes of compute.

Your final message to the caller must contain, in <= 250 words: the class, the current best
(CAGR / maxDD / Sharpe vs hold), the best candidate you found (same fields), whether it dominates
hold on both CAGR and maxDD, whether it beats the baseline on Sharpe AND why you trust or distrust
it, and the file paths you wrote.
