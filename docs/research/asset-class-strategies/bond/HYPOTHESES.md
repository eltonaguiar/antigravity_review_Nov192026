# BOND (ETF proxies) hypotheses - pre-registered before any run (2026-12-13)
Universe: SHY IEF TLT AGG LQD HYG TIP MUB EMB BND. Data: Yahoo chart adjclose (total return, distributions reinvested);
price-only is NOT used. Common window = first date all 10 have data (state inception in results.json).
Benchmark (decides): equal-weight of all 10, daily-rebalanced mean of total returns, no cost. Secondary: AGG alone.
Execution: signal at close t, trade at close t+1, earns return t+1->t+2. Cost 3bp/side on turnover (and 2x = 6bp). Cash earns 0 (conservative; stated).
Variants (N=14), each long-only, weights sum <=1 (remainder cash):
 1-2  TREND  T126,T210: hold asset at 1/10 only if its total-return index > its L-day SMA, L in {126,210}.
 3-8  XSMOM  lookback in {63,126,252} x top k in {3,5}: equal-weight top-k by L-day return, rebal every 21 days.
 9-10 VOLTGT EW portfolio scaled to target annual vol in {3%,5%}, 60d realized vol, leverage cap 1.0.
 11-12 CREDIT HYG/IEF ratio > its L-day SMA, L in {50,100}: risk-on = EW of all 10; off = EW of SHY,IEF,TLT only (rest cash).
 13-14 DDGUARD EW portfolio drawdown from running peak (of the strategy-independent EW index) > thr in {3%,5%} -> exposure 50% until drawdown <1% .
Walk-forward: expanding train, >=4 years initial; 5 test folds splitting the rest evenly by dates; 21-trading-day embargo
between train end and test start. Per fold: variant = highest NET train Sharpe; its test returns are stitched into the OOS series.
All variants' per-fold test results also reported (not used for selection).
PASS BAR (protocol): OOS net Sharpe minus EW Sharpe, paired block-bootstrap (block 21, 2000 resamples) 95% CI excludes 0 (>0);
net return >= EW; maxDD <= EW maxDD + 5pp; survives 2x cost; excess return positive in >=3 of 5 folds; >=100 decisions (else stated).
Multiple testing: N=14, Bonferroni alpha=0.05/14; Deflated Sharpe reported. Any fail = NO-IMPROVEMENT. No tuning after results.
