# HYPOTHESES (pre-registered before any run) - CRYPTO, daily bars

Universe (10 Binance spot USDT): BTC ETH BNB XRP ADA LTC LINK TRX DOGE SOL. Window 2020-09-01 .. 2026-12-12 (all 10 listed).
Survivorship caveat: universe is chosen today from survivors; delisted/dead coins excluded, biases EW benchmark AND strategies upward.
Benchmark (decides): EW buy-and-hold, 1/10 each at start, no rebalance (cost 20bp entry). Also reported: daily-rebalanced EW, BTC B&H.
Execution: signal from close t, position held over close t -> close t+1. Cost = turnover x 20 bp per side (10 taker + 10 slip); 2x = 40 bp.
Turnover uses drifted previous weights. Cash earns 0.

N = 24 variants (fixed; none added after results):
 V01-03 trend-filtered EW: hold asset (weight 1/10) if close>SMA(L), else cash; L=50,100,200
 V04-06 EMA cross per asset (1/10 if fast>slow): (10,50),(20,100),(50,200)
 V07-08 Donchian per asset: long on N-day high break, exit on M-day low break: (55,20),(100,50)
 V09-11 vol-targeted EW (30d realized EW-portfolio vol, leverage cap 1.0): target 40%,60%,80% annualised
 V12-17 cross-sectional momentum, weekly (Monday) rebalance, equal weight top-k, lookback 30/60/90 x k=3,5
 V18-20 drawdown de-risk on EW index: go to cash when EW index is >X% below its 180d high, re-enter when within X/2; X=20,30,40
 V21-22 BTC regime: full EW when BTC>SMA(100) / SMA(200) else cash
 V23-24 momentum+trend: top-5 by 60d / 90d return AND close>SMA(100), weekly rebalance, rest cash

Walk-forward: expanding train, first train 730 days, then 5 equal test folds; embargo 5 days (> 1-day hold, > weekly rebal) between
train end and test start. Per fold, the variant with highest TRAIN net Sharpe is selected; its test-fold returns are concatenated (OOS).
Run for 1x and 2x costs (selection redone).
PASS BAR (all): OOS net Sharpe diff vs EW B&H with paired block-bootstrap (block 10d, 2000 resamples) 95% CI > 0; OOS net total return >= EW;
max DD <= EW DD + 5pp; same at 2x cost; positive net excess return in >=3 of 5 folds; >=100 independent decisions (state otherwise).
Multiple testing: Bonferroni alpha = 0.05/24; Deflated Sharpe reported for the OOS selected series with N=24 (approx, Bailey-LdP).
Fail any = NO-IMPROVEMENT. No tuning after results.
