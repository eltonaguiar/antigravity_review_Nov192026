# ETF Backtest→Forward Reversal — Root-Cause Analysis

**Generated:** 2026-12-05 (EST) · read-only analysis; no repo files modified
**Scope:** the ETF class only (reconciliation doc §2/§4 flagged it as the largest outright reversal)

**Sources (all cross-referenced):**
- Reconciliation: `scratch/backtest_vs_live_reconciliation.md`
- Hub: `findtorontoevents_repo/docs/strategy_hub/strategies_hub.json` (284 rows, 36 ETF)
- Forward sim: `forward_capital_sim_2026-12-05.json` → `forward.by_class.ETF`, `forward.groups`, `forward.worst`, `forward.by_side` (report is 29,553 B; all 6 worktree copies + repo copy are byte-identical, md5 `e38250…`)
- Backtest class aggregate: `scratch/backtest_by_asset_class.json`
- Forward→strategy mapping: `alpha_engine/forward_observations_ingest.py` (H-pod→strategies) + `audit_dashboard/data/audit2_forward.json` (pod ownership)

---

## TL;DR Verdict

**Not a systematic inversion, and not a cost artifact.** It is a **population-mismatch + tiny-sample artifact**: the entire 18-trade forward ETF book is **2 long-only TA/trend strategies** (faber_taa ×17, etf_dual_momentum ×1) run through a single ~2-week **down window** for SPY/USO, while the +0.799%/57.5% backtest edge is carried by a **36-strategy blend dominated by high-n cross-sectional momentum sweeps that the forward book never deployed.** The forward result is genuinely negative for those two specific long-only strategies (not a coin-flip fluke, not a cost artifact), but it carries **no evidentiary weight** about whether the 36-strategy ETF backtest edge flipped sign.

---

## 0. Reconciling the 18 forward ETF trades to their strategies (the key fact)

`forward.by_class.ETF` in the report is a 4-field aggregate (`n=18, win 16.7%, mean -1.133%, sum_pnl -203.95`) — it does **not** enumerate the trades. The per-trade population is recovered from `forward.groups` (each forward trade is tagged with a hypothesis/pod `hyp`):

| group (hyp) | pod (owner) | name | class | n | win% | mean_net | sum_pnl |
|---|---|---|---|---|---|---|---|
| **H-2026-11-19-03** | POD-FABER-TAA | faber_taa | ETF/EQUITY, **LONG only** | **17** | 17.6% | -0.9011% | -153.18 |
| **H-2026-11-19-06** | POD-ETF-DUAL-MOMENTUM | etf_dual_momentum | ETF/EQUITY, **LONG only** | **1** | 0% | -5.0766% | -50.77 |
| H-2026-11-19-05 | POD-COMMODITY-ROLL-YIELD | commodity_roll_yield | COMMODITY | 2 | 100% | +2.88% | +57.60 |
| H-2026-11-19-01/02/07 | POD-CRYPTO-* | crypto | CRYPTO | 18 | — | — | — |
| H-119 | POD-CRYPTO-RSI5070 | crypto | CRYPTO | 436 | 42.9% | +0.1476% | +643.70 |

**Exact match:** 17 + 1 = **18** = `by_class.ETF.n`;  −153.18 + −50.77 = **−203.95** = `by_class.ETF.sum_pnl`; 3+0 wins = **16.7%**;  EQUITY forward = **0** so all faber/dual-mom trades count as ETF. There are **no other ETF pods** in the mapping. ⇒ **The 18 forward ETF trades are exactly 17 faber_taa + 1 etf_dual_momentum.** This closes the gap between the class aggregate and the underlying trades.

---

## 1. Q1 — Concentrated or spread out?

**Handful — essentially one strategy.** 17 of 18 (94%) are **faber_taa**; the other 1 is **etf_dual_momentum**. Two strategies, both **LONG-only** TA/trend/TAAs. The forward ETF book is *not* a cross-section of the ETF class; it is effectively a **faber_taa long book that got caught in a drawdown.** This concentration alone makes any class-level comparison to the 36-strategy backtest misleading.

---

## 2. Q2 — Cost artifact or systematic sign-flip?

**Not a cost artifact.** The reversal happens at the **gross** level, and cost drag is ~27× too small to matter.

| | gross /trade | net /trade | cost drag /trade | n | win% |
|---|---|---|---|---|---|
| Backtest ETF (class, 36 strats) | **+0.870%** | +0.799% | 0.071% | 7,542 | 57.52% |
| Forward ETF (2 long-only strats) | **≈ −1.063%** ¹ | −1.133% | ≈ 0.070% | 18 | 16.7% |
| Swing (backtest→forward) | **+0.87 → −1.06 = 1.93 pp** | | | | |

¹ Forward ETF gross is **estimated** as net + per-trade cost (the report stores only net class aggregates). Bounded by the two visible per-trade ETF closes, both at 8 bps: SPY LONG gross −5.1036% / cost 0.08% / net −5.1836% (H-2026-11-19-03); USO LONG gross −4.9966% / cost 0.08% / net −5.0766% (H-2026-11-19-06). Row `cost_bps_rt`: faber_tactical 8 bps, etf_dual_momentum 6 bps.

- **Gross is negative too** (≈ −1.06%). Costs cannot flip a positive gross to a negative one here.
- Cost drag is ≈ 0.07% /trade in *both* books (backtest 0.071%, forward ≈0.07%) — nearly identical. The 1.93 pp swing is **~27× the cost drag**, and the *change* in cost drag is ~0.00 pp.
- Whole-book check agrees: forward `gross_sum_pnl +1201.9`, `cost_sum_pnl −743.2`, net +458.69; costs are large relative to the *thin overall* edge but are **not** the ETF driver (ETF net −203.95 with only ~0.07%/trade cost ≈ −12 of that).

**Conclusion: the forward ETF book lost on gross returns. This is a sign-flip in the *returns* of the deployed strategies, not a fee/execution artifact.** The remaining question is whether that sign-flip is *systematic* (the whole ETF edge inverted) or an artifact of *which* strategies and *which* window.

Statistical note (for honesty): 3/18 wins vs a 57.5% backtest win rate is **not** a single coin-flip — P(X≤3 | n=18, p=0.575) = **0.0005**. So the deployed strategies *did* genuinely lose. But n=18 is **5.6× under the required_n=100** evidentiary bar, on 2 strategies in one window — real losses, wrong population.

---

## 3. Q3 — Which ETF strategies are forward vs which were backtest-positive?

The forward book and the backtest-positive ETF set **barely overlap on the edge that actually matters.**

| Strategy (hub id) | class/side | in forward book? | forward n | backtest (per-trade) | backtest SPY-bench |
|---|---|---|---|---|---|
| **faber_taa** (CH-B4 faber_tactical_10m_spy / E1-MIMO E1_faber_top2) | ETF / LONG | **YES — 17** | −0.90%/t, 3/17 win | ~0 dated trades in ledger; SPY excess only **~+3%/yr** (thin) | **BEATS** but marginal (+2.8 to +3.1%/yr) |
| **etf_dual_momentum** (HERMES-08) | ETF / LONG | **YES — 1** | −5.08% (USO) | +8.83%/t, 66.7% win, **n=15** | "BEATS" +298.7%/yr **but 2026-only window (2026-01→11), n=15 → overfit-prone** |
| ETF-SWEEP-1 top3_mom126_skip21_hold42 | ETF / LONG | no | — | +1.747%/t, 63.1% win, **n=765** | **BEATS** +65%/yr (edge carrier) |
| ETF-SWEEP-2 top3_mom231_skip0_hold42 | ETF / LONG | no | — | +1.643%/t, 62.9% win, **n=753** | **BEATS** +59%/yr (edge carrier) |
| ET-02 sector_momentum_12_1 | ETF / LONG | no | — | +0.77%/t, 58.3% win, **n=753** | **BEATS** +19.7%/yr (edge carrier) |
| ET-03 trend_filter_200d | ETF / LONG | no | — | +2.26%/t, 31% win, n=113 | BEATS +2.8%/yr |
| ET-10 gold_silver_ratio | ETF / LONG | no | — | +1.92%/t, 57.6% win, n=170 | BEATS +6.7%/yr |
| BH-QQQ / BH-SPY / BH-GLD (buyholds) | ETF / LONG | no | — | +11 to +19%/t | QQQ BEATS +7%, SPY IS_BENCH, GLD LAGS |
| ETF_MOM_126_3_42_21, ETF_SECTOR_ROT_63 | ETF / LONG | no | — | +0.02%, +0.008%/t (≈0) | **LAGS** −12.1%, −10.6%/yr |
| ET-01 dual_momentum, ET-04, ET-09, ET-11, ET-12 | ETF / LONG | no | — | +0.49 to −0.06%/t | **LAGS** SPY |

**Read:** the +0.799%/57.5% class edge is carried by **high-n momentum sweeps** (ETF-SWEEP-1/2, ET-02; n≈750 each) **plus buy-hold rows** — none of which the forward book ever traded. The forward book deployed the two **thinnest, long-only TA** rows (faber_taa with ~+3%/yr SPY excess and no dated ledger evidence; dual_momentum with an overfit-looking 2026-only +298.7% figure). So Q3 shows the reversal is a **mixing comparison**: momentum-sweep blend (backtest) vs 2 long-only TA strategies (forward).

---

## 4. Q4 — SPY-benchmarked excess vs class-baseline excess

**Yes — they tell materially different stories, and the forward result matches the honest (SPY-benchmarked) one, not the optimistic per-trade one.**

- **Class-baseline (per-trade pooled) excess:** ETF class `mean_net_pct = +0.7308%`, **pooled t = 8.9**, 36 strategies / 20 with closed evidence, 7,506 closed trades. This looks like a robust, tradeable per-trade edge.
- **SPY-benchmarked (must beat buyhold_spy) excess:** of the 22 ETF rows carrying a SPY verdict, only **13 BEAT** SPY, **8 LAG** SPY, 1 is the benchmark itself. Several **per-trade-positive** rows **lose to SPY**: ET-01 dual_momentum −1.6%/yr, ETF_MOM_126 −12.1%/yr, ETF_SECTOR_ROT_63 −10.6%/yr, ET-11 −5.7%, ET-12 −5.4%, ET-09 −4.3%. So part of the per-trade class edge is **"long equity in an up market"** (buy-hold + some laggards), not true alpha.
- The genuinely **SPY-beating** alpha lives in the momentum sweeps (ETF-SWEEP-1/2 +59/+65%/yr, ET-02 +19.7%) and QQQ buy-hold — the same rows the forward book **never deployed**.

So: per-trade class-baseline says "+0.8%/trade, t=8.9" (optimistic). SPY-benchmarked says "only ~half the rows clear the hurdle; the real alpha is in sweeps the live book ignored." The forward **−1.133%** is consistent with the **SPY-benchmarked/honest** view for long-only TA in a down window — not with the per-trade class-baseline optimism. The class-level per-trade statistic **overstates** the tradeable edge and, because the forward book traded the laggard TA rows, the two views diverge exactly where the live book happened to bet.

---

## 5. Per-strategy forward breakdown (required table)

| Strategy | pod/group | side | fwd n | wins | fwd win% | fwd mean_net | fwd gross (est) | cost/trade | fwd sum_pnl | bt mean_net (n) | bt SPY excess | bt win% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **faber_taa** | H-2026-11-19-03 / POD-FABER-TAA | LONG | 17 | 3 | 17.6% | −0.9011% | ≈ −0.821% | ~0.08% (8 bps) | −153.18 | ~+3%/yr SPY-excess (thin; no dated bt trades) | +2.8 to +3.1%/yr (BEATS, marginal) | n/a (ledger) |
| **etf_dual_momentum** | H-2026-11-19-06 / POD-ETF-DUAL-MOMENTUM | LONG | 1 | 0 | 0% | −5.0766% (USO) | −4.9966% | 0.08% (6 bps row) | −50.77 | +8.83%/t (n=15, 2026-only) | +298.7%/yr (**overfit-risk**, n=15) | 66.7% (n=15) |
| **ETF total** | — | LONG | **18** | **3** | **16.7%** | **−1.133%** | ≈ −1.063% | ~0.07% | **−203.95** | +0.799%/t (n=7542) | 57.52% |

Two worst ETF closes (from `forward.worst`): **SPY LONG** opened 2026-11-15 → closed 2026-11-20, gross −5.1036%, net −5.1836% (H-2026-11-19-03); **USO LONG** opened/closed 2026-11-04 intrabar stop, gross −4.9966%, net −5.0766% (H-2026-11-19-06). Both are **long-only** exposure lost in the 2026-11 drawdown.

---

## 6. Verdict (one line + why)

**Population-mismatch + tiny-sample (long-only-TA-in-a-drawdown) artifact — NOT a systematic sign-flip of the ETF edge, NOT a cost artifact.**

- **Not cost:** gross is negative (≈ −1.06%); cost drag ~0.07%/trade in both books, ~27× too small.
- **Not a systematic inversion:** the forward 18 = **2 long-only TA strategies** (94% faber_taa), a population that is *not* the 36-strategy, momentum-sweep-dominated blend producing the +0.799%/57.5% backtest. Comparing them is not like-for-like.
- **Genuinely negative, but underpowered:** 3/18 wins is a real loss (P=0.0005 vs 57.5%), yet n=18 is **5.6× under required_n=100**, on **one ~2-week down window** for SPY/USO where a long-only SMA/TA sleeve is *structurally* meant to bleed (and is only marginally SPY-beating, ~+3%/yr). It reflects the broad forward **LONG-side weakness** (LONG −0.297%/t across all classes), not "ETF edge inverted."

Net: the live forward ETF record **does not falsify** the ETF backtest edge; it measures two thin long-only TA strategies in one bad window and found them negative.

---

## 7. Recommended next steps

1. **Do not demote/eliminate the 36 ETF backtest strategies on 18 forward trades on 2 of them.** Below required_n (100), 2 strategies, 1 window → no evidentiary weight against the class edge. Log this forward slice as a *negative for faber_taa / dual_momentum only*.
2. **Forward-test the actual edge carriers.** The class edge is carried by ETF-SWEEP-1/2, ET-02 (n≈750, BEATS SPY +19 to +65%/yr) — but the forward book deployed **none** of them. Pre-register forward gates for the momentum-sweep rows so the forward record tests the same population as the backtest (like-for-like, same horizon, stratified by backtest n so high-n rows get weight).
3. **Treat the faber/dual-momentum result as a long-only-TA regime finding, not an ETF finding.** Both are LONG-only. Either add a **flat-out / 200d-SMA cash sleeve** (the TA they're based on) or a **short hedge**, and re-test OOS. The two single-hold losers (SPY −5.18%, USO −5.08%) are the real lesson: long-only TA with no out-of-market state bleeds in a drawdown.
4. **Fix the report so this is visible.** `forward.by_class.ETF` hides which strategies generated the 18 trades (it's one class aggregate). Emit **per-strategy and per-side** forward breakdowns (the H-pod split proves it's 2 strategies/long-only) — the reconciliation already flagged that class-level blending masks the LONG/SHORT asymmetry; the same masking hid the strategy concentration here.
5. **Adopt the SPY-benchmarked hurdle as the promotion bar for ETFs, not per-trade class mean.** 8/22 ETF rows LAG SPY, and the per-trade class mean (+0.73–0.80%/t) overstates tradeable alpha by including buy-holds and laggards. Require "BEATS_BENCHMARK with adequate n" (the leaderboard `flag=SHORT_WINDOW` rows — e.g., dual_momentum's 2026-only +298.7% — should be discounted).
6. **Re-examine on the next forward close.** If SPY stabilizes and the faber/dual-momentum sleeves stop bleeding, that further supports the *regime* (not strategy-inversion) reading; if they keep bleeding with a flat-out fix in place, *then* reconsider the specific TA rows.
