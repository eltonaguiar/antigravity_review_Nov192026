# HYPOTHESES (written BEFORE any run) - commodity_fx_crypto, ROUND 5
Binding source: ROUND5_PREREG.md (rules, benchmarks, objectives copied by reference; no grid, no retuning). Trials: 6 studies (3 universes x R_T, R_V) of the 16 new; program N=242, Bonferroni z=3.7108.

## Rules (verbatim from ROUND5_PREREG)
- R_T = Faber trend filter: hold each constituent at weight 1/n (EW) only when its adjclose > its 210-trading-day SMA at the previous close, else that slot is T-bill; signal at close t, earn from t+1; evaluate monthly.
- R_V = vol target: scale the EW portfolio exposure by min(1, 15% / (annualised 20-day realised vol of the EW portfolio, lagged one day)); remainder T-bill; rebalance daily with cost on |change in exposure|.
- B1 = monthly-rebalanced EW of the same universe with class cost, T-bill cash. B2 (decides) = constant w in B1 + (1-w) T-bill, w = overlay realised vol / B1 realised vol over the TRAIN part of each expanding fold, applied to the test part.
- OBJ-S: PASS only if full z>=3.7108 AND diff-vs-B2 CI excludes 0 in BOTH (a),(b) AND >=3/5 folds positive AND survives 2x cost; protocol bar only = CANDIDATE-EXPLORATORY; kill if diff<0 in either period.
- OBJ-R: RISK-OVERLAY-CANDIDATE only if (1) paired-bootstrap P(maxDD shallower than B2)>=0.95 in BOTH (a),(b); (2) overlay CAGR>=0.95 x B2 CAGR in both; (3) survives 2x cost. Kill: overlay maxDD deeper in either period.

## Universes / costs
COMMODITY GLD,SLV,DBC,USO,DBA,DBB + UNG (UNG included: 4946 daily rows from 2007-04-18, judged adequate; costs 3 months of common start) 5bp/side.
FX FXE,FXY,FXA,FXB,FXC long-only, 2bp/side. CRYPTO BTC-USD, plus ETH-USD from 2017-11 (EW of available coins), 20bp/side, annualised with 365, last (partial, today) bar dropped.
Cost also at 2x and 0 (gross). Cash = data_fred/DTB3.csv, lagged one business day, rate/100/ann.

## Implementation details (fixed now)
- Returns = adjclose pct_change. Study start = max(first common date, 2004-01-02); EVALUATION begins after the 210-row SMA warm-up of all constituents present at the start (ETH for crypto joins when listed; before it has 210 obs its R_T slot is T-bill but still counts in n).
- Timing convention (both rules): the weight earning on day u uses only information through close u-1 (execution at close u-1, cost charged on day u). R_T reweights at month ends (weights drift between), R_V daily, B1 monthly.
- R_V portfolio vol = std(ddof=1) of the daily-rebalanced EW portfolio return over 20 days through u-1, x sqrt(252 or 365). n = assets with a price.
- Cost = turnover of risky weights (drifted -> target) x cost; no cost on cash. Initial entry costed.
- Sharpe = mean/sd*sqrt(ann) of net daily returns (raw, as lib; cash is in the returns). B2 net return = w*B1 net + (1-w)*cash (extra cost of holding constant w ignored: favours B2, conservative for the overlay).
- Folds: within every period (a),(b),(c) the same protocol: first 35% of the period = initial train, remaining 65% in 5 expanding test folds, 21-day embargo; B2 w from train only (clipped to [0,1]); overlay/B1/B2 metrics are on the concatenated test folds. (a),(b) are therefore evaluated on their own out-of-train 65%.
- Periods: (a) <2010-01-01, (b) >=2010-01-01, (c) full. CRYPTO: no pre-2010; (a)=earlier half, (b)=later half of the evaluation sample by date.
- Block bootstrap, block 21, B=2000, paired: Sharpe diff CI/z (diff / bootstrap SE), and P(maxDD overlay shallower than B2) on the same resampled paths.
- Bear window report: commodity 2007-10-09..2009-03-09 drawdown of overlay vs B2 where covered; 2000-02 n/a (no data).
