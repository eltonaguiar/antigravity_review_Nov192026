# Independent exploratory hourly volatility check

2026-12-13. **Forecast accuracy only; no trading or forward result.**

Using the retained Binance BTCUSDT and ETHUSDT 5-minute close CSVs from this
directory, sum squared 5-minute log returns by hour to estimate each hour's
realized variance. At the end of hour `t`, forecast realized variance for
hour `t+1`. Compare a ridge log-variance model using current hourly variance,
the trailing 24-hour mean, and the previous 24-hour mean against simply
forecasting the current hour's variance. A multiplicative log-to-level
correction is fitted from training residuals only.

The model was fit once on 455 hourly samples with labels available by
2026-12-03 00:00 UTC, then evaluated on 240 sequential hourly forecasts
through 2026-12-13 00:00 UTC. Observed QLIKE loss (lower is better):

| Asset | Ridge-HAR | Last hour | Relative loss reduction |
|---|---:|---:|---:|
| BTCUSDT | 0.526745 | 0.740186 | 28.836% |
| ETHUSDT | 0.485230 | 0.785873 | 38.256% |

This is a **short, exploratory historical comparison**, not an independent
replication of Hermes's separate reported 18% result: data frequency, period,
estimator and protocol differ. No confidence interval, multiple-testing
adjustment, trading cost, strategy, simulated fill or forward evaluation is
included. The same 10-day period was examined in the prior direction test,
so it is not a fresh sealed holdout. These numbers do not establish profit,
generalizability or a risk-sizing benefit.

Run `python volatility_check.py` in this directory; it uses the CSV files,
numpy, pandas and scikit-learn described in the companion README. Preserve
their SHA-256 values in `results.json`. A proper next test would preregister
independent periods, walk-forward folds, a corrected search ledger and
block-based uncertainty, then evaluate any volatility sizing separately
against constant and exposure-matched controls after realistic costs.
