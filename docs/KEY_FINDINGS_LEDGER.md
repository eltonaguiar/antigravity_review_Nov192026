# Key Findings Ledger — trading strategies & research (antigravity_review)

**Purpose.** One tracked, append-only record of key findings: what was measured,
on what data, net or gross, against what bar — so improvements are judged by
movement in measured verdicts, not by prose. Companion machine-readable file:
`docs/key_findings_ledger.jsonl` (one JSON object per finding; this MD is the
human index — the JSONL is the detail of record for basis/evidence fields).

**Rules.**
- Append only. IDs `KF-YYYY-NNN` are never reused or edited in place; corrections
  are new entries that reference the old ID (see KF-2026-009's withdrawn claim).
- Every entry names its metric basis (per-decision / per-trade / per-year,
  gross or net and at which cost tier, venue class) — a number without a basis
  is not an entry.
- `status`: `measured` (produced by a run whose artifacts are in this repo),
  `cited-read` (read from an existing artifact this session; timestamp quoted),
  `watch` (interesting, below every actionable bar), `withdrawn` (superseded).
- This ledger does **not** replace `docs/trial_registry.jsonl` (hash-chained
  strategy-trial registry) or `trial_ledger.db` (system of record): findings
  here link to experiments; trial registration stays with those systems and
  only for pass-bar cells.
- Paper/research only. No entry is a trade recommendation.

## Index

| ID | Date | Area | Claim (short) | Status |
|---|---|---|---|---|
| KF-2026-001 | 2026-12-13 | crypto-ml | Exploratory Ridge baseline reproduces exactly (numerics identical) | measured |
| KF-2026-002 | 2026-12-13 | crypto-ml | Classifiers beat Ridge AUC 32/32 purged WF; ETH 15m HGB 0.5459 fold-stable | measured |
| KF-2026-003 | 2026-12-13 | crypto-ml | 0/40 ML cells pass net-of-cost bar; 15m break-even RT 0.39bp vs 11/25bp (28–64× gap) | measured |
| KF-2026-004 | 2026-12-13 | crypto-ml | Momentum anti-predictive 5m–3h (AUC .465–.484): reversal dominates | measured |
| KF-2026-005 | 2026-12-13 | crypto-ml | ETH 180m HGB watch cell +7.43bp gross (n=1,659); proof needs ~890d @maker — not actionable | watch |
| KF-2026-006 | 2026-12-13 | per-class-gate | Board @2026-12-09T13:18:47Z: overall reject; CRYPTO reject (461 rows, PBO uncomputable); ETF/commodity insufficient_data | cited-read |
| KF-2026-007 | 2026-11-19 | per-class-gate | audit3: 0 proven / 1 candidate (barred: single-source 98%, discovery); CRYPTO aggregate KILL | cited-read |
| KF-2026-008 | 2026-12-13 | crypto-ml | Prior ML inventory 0/60 gate passes; best GBM below base rate, −41.5pp @25bp | cited-read |
| KF-2026-009 | 2026-12-13 | ops | CPU freeze unattributed (no crash/OOM/hw evidence); AsusFanControlService spin is by-design polling — do not disable | measured |
| KF-2026-010 | 2026-12-13 | crypto-ml | E1 confidence gating (top-quartile) FAILS 0/4 cells: gated gross ≤+1.09bp, net@11 −9.91…−10.88, 0/5 folds positive | measured |
| KF-2026-011 | 2026-12-13 | crypto-ml | E2 ETH 180m multi-year FAILS 0/2 models (gross −4.33…+0.72bp/yr); KF-2026-005 watch CLOSED | measured |
| KF-2026-012 | 2026-12-13 | per-class-gate | Hermes intrabar surface verified in `money_ready_verdict.json` @2026-12-09T13:24:08Z; `money_ready=[]` 0/10 exact; relayed values drift slightly | cited-read |
| KF-2026-013 | 2026-12-13 | per-class-gate | Gate board re-run 2026-12-13 identical to 2026-12-09 (REJECT; CRYPTO H-119 n=439 DSR .59<.95, DD .52>.35, Sharpe .52<1) — ledger not grown (482 rows) | cited-read |
| KF-2026-014 | 2026-12-13 | crypto-strategy | Daily BTC>SMA100 regime strategy: OOS Sharpe 0.804 vs EW 0.415, diff CI [−0.335,+1.098] includes 0; DSR .376; fragile to SMA length — NO-IMPROVEMENT | measured |
| KF-2026-015 | 2026-12-13 | equity-etf-strategy | EQUITY Sharpe 0.957 vs EW 0.994 (CI [−0.34,+0.29]); ETF 0.525 vs 0.832 significantly worse (CI [−0.50,−0.10]); 0/5 folds both — NO-IMPROVEMENT | measured |
| KF-2026-016 | 2026-12-13 | bond-strategy | 0/14 variants beat EW bond ETFs (Sharpe 0.366 vs 0.463, CI [−0.37,+0.18]); cash earns 0 biases de-risked variants — NO-IMPROVEMENT | measured |
| KF-2026-017 | 2026-12-13 | commodity-futures-strategy | Commodity ETF 0.517 vs 0.566; futures 0.450 vs 0.552 (spliced, weak evidence); fail at 2x — NO-IMPROVEMENT | measured |
| KF-2026-018 | 2026-12-13 | forex-strategy | Spot-only FX: net Sharpe −0.05 vs 0.23, gross 0.04; carry/PPP NOT tested — NO-IMPROVEMENT (open: carry) | measured |
| KF-2026-019 | 2026-12-13 | forex-strategy | FX carry (rate differential, accrual): net Sharpe −0.31 vs EW-with-carry −0.11, gross −0.30, CI [−0.69,+0.27], skew −0.55..−0.79 — NO-IMPROVEMENT; closes KF-018 open item | measured |
| KF-2026-020 | 2026-12-13 | review-panel | Round-B outside-AI critique: 3/15 panes passed worked-example screen; method flaws echoed our own briefing; verified-real: gate constants conflict (0/334 pass either), BOND cash=0 bias (SHY proxy Sharpe .508 vs EW .463, CI includes 0), N=77 never charged | measured |
| KF-2026-021 | 2026-12-13 | ops | FRED unreachable over plain HTTP from this PC, reachable via BrowserOS neo in-page fetch; 11 series cached with SHA-256 (EUR/GBP rates stale since 2026-01) | measured |
| KF-2026-022 | 2026-12-13 | bond-strategy | BOND round-2 with real T-bill cash: Sharpe 0.605 vs EW(monthly, costed) 0.458, CI [−0.21,+0.54] contains 0; 4/14 variants flip sign; maxDD 7.2% vs 19.1% — NO-IMPROVEMENT, artefact real (+0.24 Sharpe) but verdict holds | measured |
| KF-2026-023 | 2026-12-13 | commodity-futures-strategy | Commodity ETF round-2 T-bill cash: Sharpe 0.832 vs 0.566, CI [−0.17,+0.79] contains 0, return lags EW, 2/5 folds; cash artefact +0.28 Sharpe real, 3/16 flip, NO PASS; OOS only ~7y | measured |
| KF-2026-024 | 2026-12-13 | equity-strategy | EQUITY round-2 (vol-scaled momentum, reversal, combo): Sharpe 0.916 vs EW 0.994, CI [−0.38,+0.21], 0/5 folds; reversal turnover ~94x/yr costs ~5.3%/yr — NO-IMPROVEMENT | measured |
| KF-2026-025 | 2026-12-13 | crypto-strategy | Funding carry: headline V3 Sharpe −1.40 CI [−4.28,+1.08]; V1 always-on BTC+ETH clears literal bar on notional but ~3.2% on capital < 4.06% cash, 2x test vacuous, not claimed; 2021 carried the history — NO-IMPROVEMENT | measured |
| KF-2026-026 | 2026-12-13 | forex-strategy | FX carry robust to stale EUR/GBP rates: ex-EUR/GBP Sharpe +0.03 vs −0.09 CI [−0.30,+0.54]; carried-forward −0.25 vs −0.11 CI [−0.64,+0.28]; both NO-IMPROVEMENT (post-hoc, not trials) | measured |
| KF-2026-027 | 2026-12-13 | commodity-futures-strategy | COT positioning (publication-lagged): Sharpe 0.790 vs EW 0.610, CI [−0.06,+0.47] contains 0, return lags EW, 1/5 folds; lift is ~50% exposure de-risking — NO-IMPROVEMENT | measured |
| KF-2026-028 | 2026-12-13 | review-panel | fmhy no-signup chat sites via neo: 2/6 usable (Solar, Google AI Mode; z=3.41 correct), Ai2 wrong (3.11), 3 failed; no sign-up/CAPTCHA attempted | measured |
| KF-2026-029 | 2026-12-13 | review-panel | Blind Round A: 15/55 kept, 28 discarded, 12 failed; 12-hypothesis round-3 shortlist (10 runnable on cached close-only data); program-wide multiplicity 149 trials never charged: N=209 → Bonferroni z=3.6735 fixed in ROUND3_PREREG.md | measured |
| KF-2026-030 | 2026-12-14 | bond-strategy | R3-07 TIP/IEF breakeven RV: Sharpe 0.369 vs EW 0.562, diff −0.194 CI [−0.382,−0.015], z=−2.07 (threshold +3.67), maxDD 22.8% vs 12.9%, 2/5 folds — NO-IMPROVEMENT, significantly worse | measured |
| KF-2026-031 | 2026-12-14 | forex-strategy | Round-3 FX: R3-03 never traded (threshold grid cannot fire, ratio min 0.79); R3-09 skew diff +0.235 CI [−0.44,+0.85] z=0.71; R3-10 reversal diff −0.502, ~107x/yr turnover — all NO-IMPROVEMENT | measured |
| KF-2026-032 | 2026-12-14 | low-vol-family | Round-3 low-vol family: equity z−0.40, crypto z−0.42, commodity z=3.61 (below 3.67, 2/5 folds, weak EW benchmark, de-risking) — NO-IMPROVEMENT, signs disagree | measured |
| KF-2026-033 | 2026-12-14 | crypto-strategy | Round-3 crypto: funding tilt diff +0.006 z=0.04; reversal −0.322 (gross +47.6%, net −16.9%); crowding gate −0.151 — all NO-IMPROVEMENT; look-ahead from funding timestamp jitter caught by causality test | measured |
| KF-2026-034 | 2026-12-14 | cross-check | COMS cross-check: 21 agree / 1 contradict / 10 not-comparable of 32; no positive claim passes our protocol; verified: H-119's 430 forward rows are 100% backfilled (true forward n=0), correcting the n=439 label in KF-2026-013 | measured |
| KF-2026-035 | 2026-12-14 | data-benchmark | Survivorship quantified: EW-38 Sharpe 0.986 vs SPY 0.819 (+0.167, CI [0.048,0.306]) 2010-2026; SPY matches French market 0.84; our equity NO-IMPROVEMENT is conservative; peer 'EW beats SPY' claim probably the same artefact | measured |
| KF-2026-036 | 2026-12-14 | research-neo | neo research: Yahoo OHLCV verified (SPY 4262 rows, 0 nulls); no free term structure/order book/point-in-time; literature (DeMiguel, Bajgrowicz-Scaillet) supports our headline; trend-following evidence is futures-only (gap); 6 untried ideas | measured |
| KF-2026-037 | 2026-12-14 | commodity-futures-strategy | R4-04 confirmatory commodity low-vol: futures z=3.15, ETF halves z=1.87 / 3.41 (all < 3.69), signs agree but gain is de-risking (lower return and drawdown), 1/5 folds, 2x return < EW — NO-IMPROVEMENT | measured |
| KF-2026-038 | 2026-12-14 | equity-etf-strategy | Round-4 calendar/overnight on 5 index ETFs: overnight z=-6.9..-8.0 (gross premium real, gross Sharpe 0.91 vs 0.80, but 504 sides/yr at 5bp kills it; SPY break-even <0.02bp); turn-of-month z=-0.13; Halloween z=-1.32 — NO-IMPROVEMENT; results.json gross_oos_ret field mislabelled | measured |
| KF-2026-039 | 2026-12-14 | cross-check | First peer replies: freebuff independently FAILS FX carry (Sharpe -0.044, DSR 0.36) and finds 0 candidates in 8 classes on sealed holdout; hermes commodity drawdown dominance P(dd shallower)=0.921, CI includes 0; recurring cross-lane pattern = risk reduction, not return; motivates round 5 (matched-vol blend, time-disjoint 2000-2009) | cited-read |
| KF-2026-040 | 2026-12-14 | risk-overlay | Round 5 (N=242, z=3.71): Faber 210d and 15% vol target vs matched-vol static blend, 16 studies, ALL NO-IMPROVEMENT (max full z 1.63); trend filter cuts SPY maxDD -55%->-22% but vs matched blend the benefit is 2007-09 only; drawdown reduction by timing = holding less | measured |
| KF-2026-041 | 2026-12-14 | mutual-funds | Mutual-fund prediction work is live-site only (not in git): 35 closed positions 14W/21L, mean -2.47%, PF 0.467, mean/SE -2.03 (recomputed); rows are a backfilled backtest (created 02-12..15, hold up to 334d); fails our protocol on benchmark, walk-forward, costs, multiplicity; 5 tests proposed, none run | measured |
| KF-2026-042 | 2026-12-14 | audit-pages-crosscheck | /audit..audit4 class cross-check: money_ready_verdict.json regenerated 2026-12-14T13:13Z (verified live; CRYPTO 0.9772->1.0277 n 3999); audit4 FUTURES/FOREX baselines match neither build; same-class PFs differ by estimand (CRYPTO 1.03/0.26/0.81); ETF table mixes n=75 with PF 1.5558 (n=44); 25 vs 15 cell-trials unreconciled; MUTUAL_FUND n=0 invisible to the gate | measured |
| KF-2026-043 | 2026-12-14 | audit4-review | audit4 enhancement review (12 items): 81 vs 15 trial counts, incumbent PF has two fields (ETF 1.5558 vs 0.0796) and no source/n, infinite-PF row still printed, ledgers unpublished (404 verified, 0 links verified), no multiplicity/required-n for class cells, 83/228 AA contrast failures, 390px overflow | measured |
| KF-2026-044 | 2026-12-14 | promoted-definition | 'Promoted' = stage change in THEIR pipeline (4 separate mechanisms; PROVEN_T2 rule verified; verdicts auto by CI, pod/hypothesis status manual); none of our labels maps to a stage and none of our results is a promotion candidate; their PF floor 1.30 vs 1.5, PBO 0.20 vs 0.55 conflict | measured |
| KF-2026-045 | 2026-12-14 | data-blockers | Neo-unblocked: Cboe VIX per-expiry futures (2013+), point-in-time S&P CSVs (1996+, coverage of removed names untested), CFTC managed-money dataset 72hh-3qpy (verified live), FRED BAA10Y/VIXCLS cached; NOT usable: CL/GC/NG term structure, dead-fund data, order books; round 6 pre-registered (N=258, z=3.727) | measured |
| KF-2026-046 | 2026-12-14 | cot-and-funds | Round 6: managed-money COT on 6 commodity ETFs 0.413 vs 0.422 z=-0.05; fund rank persistence (81 survivors) 0.756 vs 0.752 z=0.05, OOS IC 0.0004 — both NO-IMPROVEMENT; informative null on survivorship-biased universe | measured |
| KF-2026-047 | 2026-12-14 | vix-futures | Round 6 VIX term-structure carry (168 Cboe expiry files): 6 variants all NO-IMPROVEMENT (best excess Sharpe 0.415 z=1.47); short-M1 variants hit ruin 2018-02-05 (+86.6% in the Mar-18 contract verified in raw file); tail-surviving variants fail costs; SPY 0.75 beats all | measured |
| KF-2026-048 | 2026-12-14 | survivorship-data | S&P point-in-time audit: membership complete 1996-2026 but only 19.0% of 399 tested removed tickers have usable Yahoo prices (4.6% / 10.9% / 20.7% / 51.3% by decade); corrected EW S&P 500 infeasible 1996-2012, marginal 2013-19, feasible-with-caveats 2020-26 | measured |
| KF-2026-050 | 2026-12-25 | equity-strategy | Round-7 MAX lottery effect (N=268, z=3.7365): walk-forward Sharpe 0.817 vs EW 0.985, diff −0.168 CI [−0.475,+0.139] z=−1.07, 2/5 folds, all kill rules fired; high-MAX bucket has 16% return but −74% drawdown = risk, not edge | measured |
| KF-2026-051 | 2026-12-25 | equity-strategy | Round-7 pre-FOMC drift: scheduled variants excess Sharpe 0.315 / 0.375 vs EW 0.6265, z −1.10 / −0.93, 1-2/5 folds, all kill rules; 'all' variants are look-ahead (diagnostics); drift t 1.5-1.8 too weak | measured |
| KF-2026-052 | 2026-12-25 | commodity-futures-strategy | Round-8 pre-2014 commodity low-vol (N=274, z=3.7421): diff +0.318 CI [−0.382,+1.018] z=0.89, 2/3 folds, 2008 drawdown cut ~7pp; sign agrees with all later samples but CI includes 0 — NO-IMPROVEMENT | measured |
| KF-2026-053 | 2026-12-26 | crypto-strategy | Round-9 BTC vol-percentile x SMA100 gate (N=280, z=3.7475): Sharpe 0.518 vs B&H 0.630, diff −0.112 CI [−1.066,+0.841] z=−0.23, 2/5 folds; vol gate adds nothing over plain trend (V1 +0.363 vs V3 +0.241) — NO-IMPROVEMENT | measured |
| KF-2026-054 | 2026-12-26 | survivorship-data | R10-01: EW-38 minus SPY Sharpe edge is +0.131 after 2020 (CI [−0.122,+0.383]) vs +0.193 before (CI [+0.087,+0.300]) — not concentrated pre-2020 (H rejected), kill rule not fired; PIT correction still material | measured |
| KF-2026-055 | 2026-12-26 | survivorship-data | R10-02 PIT-sample delta 2020-2026: survivor EW 15.67%/yr vs PIT 8.20%/yr = −7.47pp CI [−10.69,−4.83]; split membership −2.29 + delisting −5.18; 76/143 removed names have data; survivor benchmark inflated (hypothesis supported) | measured |
| KF-2026-056 | 2026-12-26 | survivorship-data | R11-01 FULL PIT rebuild: coverage 95.07% (gate met), survivor EW 18.05%/yr vs PIT 14.02%/yr = −4.04pp CI [−5.58,−2.65]; rename successors priced (BLL/ANTM/ABC); hypothesis supported, remaining gap is delisted names (lower bound) | measured |
| KF-2026-057 | 2026-12-26 | survivorship-data | CORRECTION of KF-2026-056 (withdrawn): R11-01 regenerated by run.py is INCOMPLETE at 93.08% coverage (177672/190890; gate not met), diagnostic delta -4.055pp CI [-5.639,-2.626]; the 95.07% block had no committed implementation | measured |

## Entries

Detail lives in `key_findings_ledger.jsonl` (same IDs). Headlines with evidence:

- **KF-2026-001** — `forecast.py --offline` re-run: git diff = 2 SHA lines only.
  Evidence: `docs/research/intraday-forecast-study/results.json`.
- **KF-2026-002/003/004/005** — purged walk-forward run (99,648 bars/symbol,
  5 folds, purge+embargo=H, costs @11/20/25bp). Evidence:
  `results_walkforward.json`; narrative:
  `docs/MEASURABLE_IMPROVEMENT_WALKFORWARD_RESULTS_2026-12-13.md`.
- **KF-2026-006** — `validation_gate_by_class.json` generated 2026-12-09T13:18:47Z
  (482-row forward ledger; trials policy `estimate`).
- **KF-2026-007** — `02_FINDINGS/measured_verdicts.md` (audit3 ledger
  2026-11-19T06:11Z).
- **KF-2026-008** — `docs/ML_ALGORITHMS_INVENTORY.md`.
- **KF-2026-009** — COMS notes `kilo-cpu-freeze-asusfan-2026-12-13` and its
  `-correction-` follow-up (broker-retained, read-back verified 2026-12-13).
- **KF-2026-010/011** — challenger battery v2 (`challengers_v2.py`,
  `results_challengers_v2.json`, runtime 146.2s): E1 top-quartile confidence
  gating and E2 ETH-180m pooled 2024–2026 yearly folds, both 0 passes vs the
  pre-registered bars in the script docstring. KF-2026-011 closes KF-2026-005.
- **KF-2026-012** — external-repo artifact `money_ready_verdict.json`
  (findtorontoevents_antigravity, generated 2026-12-09T13:24:08Z, read
  2026-12-13): intrabar PF/WR/n per class + `money_ready=[]` (0/10).
- **KF-2026-013** — validation gate re-run 2026-12-13 on the current
  482-row `forward_observations.jsonl`: board unchanged (REJECT).
- **KF-2026-014..018** — round-1 per-class strategy studies under
  `docs/research/asset-class-strategies/<class>/` (protocol in `PROTOCOL.md`,
  hypotheses pre-registered in each `HYPOTHESES.md`): all five NO-IMPROVEMENT
  vs same-universe equal-weight buy-and-hold, walk-forward, costs charged.
- **KF-2026-019** — `forex/round2/` (carry; reran 6/6 tests + `run.py --offline`).
- **KF-2026-020** — `reviews/ROUNDB_DIGEST.md` (panel scoring + verified method flaws).
- **KF-2026-021** — `data_fred/MANIFEST.json` (neo-fetched FRED cache).
- **KF-2026-022** — `bond/round2/` (T-bill cash; reran tests + `run.py --offline`).
- **KF-2026-023** — `commodity_futures/round2/` (T-bill cash + inverse-vol trend; reran 4/4 tests + `run.py --offline`).
- **KF-2026-024** — `equity_etf/round2/` (vol-scaled momentum + reversal; reran 4/4 tests + `run.py --offline`).
- **KF-2026-025** — `crypto/round2_funding/` (funding carry; reran 6/6 tests + `run.py --offline`).
- **KF-2026-026** — `forex/round2/results_sens_*.json` (stale-rate sensitivities).
- **KF-2026-027** — `cot/` (CFTC COT with publication lag; reran 4/4 tests).
- **KF-2026-028** — `reviews/roundB_fmhy/SUMMARY.md` (no-signup chat panel via neo).
- **KF-2026-029** — `reviews/ROUNDA_DIGEST.md` + `ROUND3_PREREG.md` (blind-round digest; round-3 pre-registration with program-wide multiplicity).
- **KF-2026-030** — `bond/round3/` (R3-07; reran 4/4 tests + `run.py --offline`).
- **KF-2026-031** — `forex/round3/` (R3-03/09/10; reran 8/8 tests + `run.py --offline`).
- **KF-2026-032** — `LOWVOL_FAMILY_RESULT.md` + `equity_etf/round3`, `crypto/round3_lowvol`, `commodity_futures/round3` (reran 6/6 tests each + `run.py --offline`).
- **KF-2026-033** — `crypto/round3/` (R3-04/05/06; reran 9/9 tests + `run.py --offline`).
- **KF-2026-034** — `reviews/CROSSCHECK_COMS.md` (cross-check vs COMS notes; R8 backfill verified at source).
- **KF-2026-035** — `data_ohlcv/SPY_ohlcv.csv` + coordinator SPY-vs-EW38 computation (survivorship).
- **KF-2026-036** — `reviews/NEO_RESEARCH.md` (neo-driven data/literature research).
- **KF-2026-037** — `commodity_futures/round4/` (R4-04; reran 6/6 tests + `run.py --offline`).
- **KF-2026-038** — `equity_etf/round4/` (R4-01/02/03; reran 11/11 tests + `run.py --offline`; SPY overnight gross recomputed independently).
- **KF-2026-039** — COMS `notes/freebuff-crosscheck-20261214`, `mentions/all/hermes-flash-status-20261214-crit2` (peer replies; numbers quoted not re-derived).
- **KF-2026-040** — `overlay_round5/{equity_bond,cross_asset,commodity_fx_crypto}` + `ROUND5_PREREG.md` (reran 6/8/5 tests + `run.py --offline`; SPY Faber check independent).
- **KF-2026-041** — `reviews/MUTUAL_FUNDS_COMPARISON.md` + `reviews/audit_snapshots/live_mf2_track.json` (headline recomputed by coordinator).
- **KF-2026-042** — `reviews/AUDIT_PAGES_CROSSCHECK.md` + `reviews/audit_snapshots/live_money_ready_verdict.json` (live file re-fetched and old/new PF verified by coordinator; corrects KF-2026-012).
- **KF-2026-043** — `reviews/AUDIT4_ENHANCEMENTS.md` (neo DOM review; 404s, zero links and ETF two-PF mix verified by coordinator).
- **KF-2026-044** — `reviews/PROMOTED_DEFINITION.md` (promotion_rule and PF constants verified at source by coordinator).
- **KF-2026-045** — `reviews/BLOCKERS_NEO.md`, `data_fred/{BAA10Y,VIXCLS}.csv`, `ROUND6_PREREG.md` (COT dataset, S&P changes CSV and FRED hashes verified by coordinator).
- **KF-2026-046** — `round6_cot/`, `round6_funds/` (reran 5/5 and 6/6 tests + `run.py --offline`).
- **KF-2026-047** — `round6_vix/` (reran 8/8 tests + `run.py --offline`; Feb-2018 shock verified in raw Cboe file).
- **KF-2026-048** — `round6_pit/` (reran `run.py --offline`; headline reproduced from cache).
- **KF-2026-050** — \`round7/max_lottery/\` (reran 5/5 tests + \`run.py\`).
- **KF-2026-051** — `round7/prefomc/` (reran `run.py --offline` + causality harness 6/6).
- **KF-2026-052** — `round8/commodity_lowvol_pre2014/` (5/5 tests + `run.py`).
- **KF-2026-053** — `crypto/round9_volgate/` (5/5 tests + `run.py`).
- **KF-2026-054** — `round10/surv_window/` (3/3 tests + `run.py`).
- **KF-2026-055** — `round10/pit_sample/` (PIT EW vs survivor EW, 356 weeks).
- **KF-2026-056** — `round11/pit_full/` (600 priced symbols, 8 batch manifests, rename map).
- **KF-2026-057** — CORRECTION of KF-2026-056: `round11/pit_full/results.json` regenerated by `run.py` (INCOMPLETE, 93.08%; delta -4.055 CI [-5.639,-2.626], diagnostic only), the 95.07% publication kept under `previous_publication` as withdrawn.

## How to append

1. Add one JSON line to `key_findings_ledger.jsonl` (next ID, today's date).
2. Add a row to the index table above + one bullet under Entries.
3. Validate: `python -c "import json; [json.loads(l) for l in open('docs/key_findings_ledger.jsonl')]"` must pass, and IDs in MD == IDs in JSONL.
