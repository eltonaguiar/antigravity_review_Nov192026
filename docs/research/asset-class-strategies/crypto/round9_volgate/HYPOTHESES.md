# R9-01 BTC volatility-percentile x SMA100 regime gate - PRE-REGISTRATION (fixed 2026-12-26, BEFORE running)

WHY: trend filters cut drawdown but not Sharpe vs holding less (KF-2026-040); funding gates added nothing (KF-2026-033). This is the one untried idea from the digest (#6 in ROUNDB_DIGEST top-10): condition the BTC trend filter on where volatility sits in its own percentile, instead of a fixed vol target.
DATA: crypto\BTCUSDT_1d.csv (close, 2020-09-01..2026-12-13, 2295 rows, Binance spot daily); cash = data_fred\DTB3.csv lagged one business day, annualised on 365 days for crypto.
RULE: signal at close t (uses only closes <= t), position applies to return t+1 (pos = signal.shift(1)). vol20 = 20-day std of daily returns x sqrt(365); volpct = percentile rank of vol20 over the trailing 252 days.
VARIANTS (6): V1 trend only (close > SMA100). V2-V4 trend AND volpct < q for q in {0.40, 0.60, 0.80}. V5 volpct < 0.60 only (no trend). V6 trend AND volpct > 0.60 (inverse gate, direction check).
BENCHMARK (decides): BTC buy-and-hold with one entry cost of 20bp (same universe = BTC is the whole universe of the rule). Side number: EW of the 10 pairs, daily-rebalanced, cost-free, clearly labelled.
COSTS: 20bp per side on |position change| (also 2x = 40bp).
WALK-FORWARD: 5 expanding folds (edges 40/52/64/76/88/100% of the trading days after warm-up), variant selected per fold by TRAIN net Sharpe, OOS concatenated. z = Sharpe-diff / block-bootstrap SE (20-day blocks, 2000 resamples).
PROGRAM MULTIPLICITY: 274 + 6 = N=280; Bonferroni two-sided z = 3.7475 (per-trial alpha 0.0001786).
LABELS (fixed): PASS = diff > 0 AND 95% CI excludes 0 AND z >= 3.7475 AND folds positive >= 3/5 AND survives 2x cost. CANDIDATE-EXPLORATORY = diff > 0 AND CI excludes 0 but not the z/folds/2x bar. Otherwise NO-IMPROVEMENT.
KILL RULES (fire when WORSE): diff < +0.10; CI lower bound <= 0; 2x-cost net return < benchmark return; folds positive < 3/5.
Not a promotion in the audit team's pipeline; nothing registered forward.
