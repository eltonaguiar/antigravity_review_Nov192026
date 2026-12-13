# Round 2: delta-neutral funding carry (pre-registered 2026-12-13, BEFORE any run). N = 7

Position: long spot / short USDT-M perp, equal notional per symbol. Per 8h bar, per unit notional:
`ret = funding_received + (spot_ret - perp_ret) - cost`. Funding at settlement T accrues to the bar ending at T
(short perp earns +rate when rate>0). Cost = |delta weight| x 20bp (= 4 legs x (5bp fee + 5bp slip) = 40bp per round trip).
Weights are target notional per symbol (fraction of capital); uninvested capital earns DTB3 (lag 1 business day).
Excess-over-cash = strategy - cash. Margin capital for the perp leg is NOT modelled (return is on spot notional).
Weights are held constant between target changes (no drift rebalancing cost), so "weekly rebalance" only matters when targets change.

Variants:
1. V1 always-on BTC+ETH, EW, weekly rebalance.
2. V2 always-on 10 symbols EW (BTC ETH BNB SOL XRP ADA DOGE LTC LINK TRX), weekly rebalance.
3. V3a/V3b/V3c per symbol (EW 1/10 slot each): on when trailing 7d (21 periods) mean funding, annualised (x1095), > thr in {0,5%,10%},
   using only funding settled before the bar opens (one-period lag); off => cash. Threshold chosen on TRAIN folds only (max train excess Sharpe).
4. V4 top-3 symbols by trailing 30d (90 periods) mean funding, EW 1/3, monthly rebalance (first bar of each UTC month).
5. V5 = walk-forward V3 with 2x cost (40bp per unit turnover).

Window: common history of all 10 symbols (~2020-09-15) to 2026-12-13. Expanding walk-forward, 4 OOS folds:
2022, 2023, 2024, 2025-01..end; initial train = start..2021-12-31 (embargo/purge: signals are <=30d trailing, trained weights not carried; 30d purge applied by dropping nothing since no model state crosses folds - stated).
Headline strategy = V3 with train-selected threshold, stitched OOS. V1,V2,V4 reported fixed (no parameters).

Benchmarks: (a) cash DTB3, (b) BTC spot buy-hold. Sharpe on daily-aggregated returns, annualised sqrt(365).
PASS (all): OOS net Sharpe of excess-over-cash > 1.0; moving-block bootstrap (block 20d, 3000 resamples) 95% CI excludes 0;
positive excess in >= 3 of 4 folds; Sharpe > 1.0 and CI excl. 0 at 2x cost; max drawdown <= 15%.
Also reported: worst 30-day return, negative-funding episodes, 2021 vs later regimes, DSR (N=7), Bonferroni alpha 0.05/7.
Unmodelled: exchange/counterparty, liquidation/margin, borrow, withdrawal limits, funding-interval changes, taxes. Capacity: small-size only.
