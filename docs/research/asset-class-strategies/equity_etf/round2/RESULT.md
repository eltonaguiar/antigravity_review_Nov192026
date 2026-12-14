# RESULT (round 2): momentum vol-scaling, 1-week reversal, combo - 38 US large caps, long-only, paper only

**Verdict: NO-IMPROVEMENT.** N = 10 pre-registered variants (HYPOTHESES.md; none added). Bonferroni alpha = 0.005.
**SURVIVORSHIP CAVEAT (prominent):** fixed 2026-hindsight list of 38 surviving mega-caps; it inflates strategy AND the EW benchmark alike; no point-in-time rebuild.
**Data limit:** cache has adjusted close only, no volume. The volume/size filter was replaced by a price proxy (skip names with 5d drop >10% / >7%); stated in HYPOTHESES.md.
Test window 2010-01-04..2026-12-11, 5 expanding folds, train-only selection (best train net Sharpe), 21d purge/embargo (>= 5d hold).
Execution: signal close t, trade close t+1, earn from t+2. Cost 5 bp/side (also 10 bp, 0 bp). Unused weight earns DTB3 (local CSV). Sharpe rf = 0 as in round 1. No shorts, so no borrow cost.

| net 5bp, test window | Sharpe | Total ret | MaxDD |
|---|---|---|---|
| EW 38, monthly rebal, costed (decides) | 0.994 | +1139% | -33.1% |
| EW 38 daily-rebal, free | 0.991 | +1153% | -33.7% |
| SPY buy-hold | 0.825 | +750% | -33.7% |
| Walk-forward selected | 0.916 | +419% | -18.9% |

Sharpe diff (selected - EW) = -0.078, 21d block bootstrap (2000) 95% CI [-0.378, +0.212]. DSR (N=10) 0.991 = beats zero-skill max of 10 trials, NOT a test vs EW.
At 2x cost: selected 0.900, return +403%, diff CI [-0.392, +0.199]. Selector chose VMOM_10 in all 5 folds; excess return vs EW per fold:
-49.1%, -17.7%, -5.3%, -47.7%, -9.9% (0/5 positive). Pass checks: CI>0 FAIL, return>=EW FAIL, maxDD ok (pass), 2x FAIL, >=3 folds FAIL, decisions >=100 pass (~200 monthly, ~870 weekly).

Fixed variants, whole test window (not selections), net Sharpe / gross Sharpe / return / maxDD / one-way turnover per yr / cost drag per yr:
- MOM_Q (plain 12-1 top quintile): 0.928 / 0.943 / +1767% / -28.5% / 6.3x / 0.38%
- VMOM_10 / 15 / 20: 0.916 / 0.873 / 0.880 Sharpe; returns +419 / +824 / +1202%; turnover 3.7 / 5.3 / 6.0x; drag 0.20-0.35%
- REV_raw: 0.447 / 0.627 / +303% / -51.0% / 93.4x / 5.19%
- REV_f10: 0.543 / 0.743 / +448% / -35.7% / 94.6x / 5.36%;  REV_f7: 0.430 / 0.634 / +242% / -40.2% / 95.3x / 5.25%
- COMBO_raw / f10 / f7: Sharpe 0.894 / 0.927 / 0.901 (gross 0.952 / 0.987 / 0.961); returns +1137 / +1203 / +1086%; turnover ~21.5-21.9x; drag ~1.27%/yr
EW benchmark (Sharpe 0.994) is above every variant net, and above every variant gross too (best gross: COMBO_f10 0.987).

Findings:
1. Volatility scaling did not help: it cut drawdown (-28.5% to -18.9% at 10% target) but lost much return to T-bill cash; Sharpe fell (0.928 -> 0.916 / 0.873 / 0.880 for 10/15/20 targets, not monotonic). Barroso-style benefit is not seen on a long-only top-quintile of 38 hindsight winners.
2. Plain 12-1 momentum has higher total return than EW (+1767% vs +1139%) but lower Sharpe (0.928 vs 0.994) with a more concentrated book (7 names); not train-selected, so it does not count.
3. Reversal: gross-positive (Sharpe 0.63-0.74) but deeply below EW even gross, and ~93-95x annual one-way turnover costs ~5.2-5.4%/yr at 5bp, cutting Sharpe by ~0.2 (0.743 -> 0.543). Dies net: valid NO-IMPROVEMENT. The loss-size filter helped modestly (f10 over raw) but is a price proxy, not the requested volume filter.
4. Combo (80% tilt + 20% reversal): gross Sharpe 0.987 vs EW 0.994 - the reversal overlay adds no gross edge; net 0.927 at 1.27%/yr drag.

Indicative only: not comparable to audit3 pick PFs (EQUITY 1.0418/972, intrabar 1.1507/422); this is portfolio Sharpe vs an EW holding.
Other caveats: rf=0 Sharpe; adjusted-close data; no taxes/shorts/leverage; 5bp flat, no market-impact model; WF selector picked the lowest-vol variant, which is guided by the 2005-09 GFC train window.
Reproduce: `python run.py --offline`; `python test_causality.py` (4 tests PASS; cut date is mid-week/mid-month because the calendar flag at a truncated last bar is unknowable).
Files: HYPOTHESES.md, run.py, test_causality.py, results.json, RESULT.md.

