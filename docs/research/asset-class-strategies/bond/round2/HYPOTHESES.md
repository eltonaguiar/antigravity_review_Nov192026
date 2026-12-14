# BOND ROUND 2 - cash-yield correction. Pre-registered 2026-12-13 BEFORE any run.
Round-1 files (../HYPOTHESES.md, ../run.py, ../RESULT.md) are untouched; round-2 imports round-1 weight functions and cached ETF CSVs.
Question: is round-1's 0-of-14 an artefact of de-risked variants holding cash at 0%?

Cash return: FRED DTB3 (percent, annual), daily cash return = DTB3/100/252, reindexed to ETF trading days, forward-filled
from past values only, then lagged one business day (value used on day t is the print known at t-1). Fallback id DGS3MO if DTB3 fails.
Term spread: FRED DGS10 minus DTB3, same ffill + 1-day lag. Cache CSV + SHA-256. Two failures on a source = stop and report.
Cash portion = 1 - sum(executed weights) earns the cash return. Cash accrues on days weights are <1; no cost on cash.

Variants: the SAME 14 round-1 variants, UNCHANGED, no added/tuned parameters (TREND_126/210, XSMOM_{63,126,252}x{3,5},
VOLTGT_{0.03,0.05}, CREDIT_{50,100}, DDGUARD_{0.03,0.05}), now with T-bill cash. Plus exactly 3 NEW variants:
 15 TERMSPREAD: hold IEF and TLT at 50% each only when lagged (DGS10-DTB3) > 0; otherwise 100% cash (T-bill).
 16 CREDIT_TB: HYG/IEF ratio > its 100d SMA -> EW of all 10; else 100% cash (T-bill). (single L=100, fixed)
 17 TREND_EW_MOM63: each asset held at 1/10 only if its 63d return > 0; else that slice is T-bill cash.
N = 17 total. Bonferroni alpha = 0.05/17. Deflated Sharpe uses N=17.
Execution, costs: signal at close t, trade close t+1, earns t+1->t+2 (round-1 pnl convention); 3bp per side, 2x = 6bp.
Walk-forward: identical to round-1 (4y initial, 5 expanding test folds splitting the rest evenly, 21d embargo); per fold the variant with highest
NET train Sharpe (with T-bill cash) among all 17 is selected; its test returns are stitched.
Benchmarks: (A) EW 10-ETF rebalanced every 21 trading days WITH 3bp/side costs on rebalance turnover (weights drift between) - DECIDES.
(B) EW daily-rebalanced, free (round-1). Single-index: AGG. Benchmark kept at 1x cost for the 2x-cost test (stricter).
Pass bar (PROTOCOL): Sharpe diff vs A, block bootstrap (21d, 2000) 95% CI > 0; net ann return >= A; maxDD <= A + 5pp; survives 2x;
excess return positive in >=3 of 5 folds; >=100 decisions. Any fail = NO-IMPROVEMENT.
Artefact quantification: for each of the 14 variants, OOS-window net Sharpe with cash=0 vs cash=T-bill, and count of sign flips of (variant - benchmark A).
Verdict: PASS / NO-IMPROVEMENT (round-1 verdict survives) / ARTEFACT-CONFIRMED (a pass-bar pass, or majority-material flip that changes the verdict). No tuning after results.
