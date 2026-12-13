# HYPOTHESES (round 2, pre-registered BEFORE any run; protocol: ../../PROTOCOL.md)
Universe: the same fixed 38 US large caps (EQ in ../run.py), Yahoo adjusted close, daily, test window 2010-01..2026-12, 5 expanding folds,
selection = best TRAIN net Sharpe, 21-trading-day purge/embargo (>= 5d hold). Long-only (no shorts, so no borrow cost modelled; none claimed).
SURVIVORSHIP CAVEAT: the list is a fixed 2026-hindsight set of surviving mega-caps. It inflates strategy AND benchmark alike. Not rebuilt point-in-time.
DATA LIMIT: the cache holds adjusted close only - NO volume. The "volume/size-liquidity filter" in the brief is therefore replaced by a
price-only proxy (exclude names whose 5d drop exceeds X%: news/event-driven crashes, the usual liquidity-stress/informed-selling cases).
All 38 names are mega-caps so a true size filter is near-vacuous. This substitution is stated, not hidden.
Cash (unused weight) earns T-bill DTB3 (local CSV, lagged 1d). Sharpe is on raw daily returns, rf = 0 (same as round 1).
Costs: 5 bp/side (also 10 bp = 2x, and 0 bp gross) on |delta weight|. Execution: signal at close t, trade close t+1, earn from t+2.
Benchmark that decides: EW of the same 38, monthly rebalance WITH 5bp costs (also reported: daily-rebalanced, free).

## Variants (N = 10, none will be added; if added N is incremented and stated)
Sleeve definitions: MOM12_1 = return t-252..t-21; top quintile = top floor(n/5) names, EW; re-sampled month-end, rebalanced monthly.
1. MOM_Q       plain 12-1 top-quintile (reference)
2-4. VMOM_10/15/20  MOM_Q scaled by min(1, tgt/vol), vol = trailing 126d realised vol of the momentum portfolio's own daily return
     (Barroso & Santa-Clara), tgt in {10,15,20}% annual, cap 1 (no leverage), remainder in T-bill. Monthly rebalance.
5-7. REV_raw / REV_f10 / REV_f7   weekly (last trading day of week): long bottom decile (floor(n/10)=3 names) by trailing 5d return, EW,
     hold ~5d. f10/f7 = proxy filter: skip names whose 5d return < -10% / -7%. Weekly rebalance.
8-10. COMBO_raw / COMBO_f10 / COMBO_f7   0.8 * momentum-tilt EW (50% EW + 50% MOM_Q, month-end signal) + 0.2 * REV sleeve (raw/f10/f7). Weekly rebalance.
No long-short version is run.
## Pass bar (PROTOCOL.md item 6, all required), walk-forward-selected series vs EW monthly net:
Sharpe diff block-bootstrap (21d blocks, 2000) 95% CI lower bound > 0; net return >= EW; maxDD >= EW maxDD - 5pp; still true at 2x cost;
>= 3 of 5 folds with positive excess return; >= 100 independent decisions. Bonferroni alpha = 0.05/10 = 0.005. DSR computed with N = 10.
Reversal turnover and cost drag (gross annual return minus net) are reported explicitly. Gross-positive-but-net-dead = valid NO-IMPROVEMENT.
