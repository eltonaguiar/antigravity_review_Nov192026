# 2026-12-13 - Per-asset-class strategy studies, rounds 1-2 (13 studies, 0 PASS) + outside-AI review tooling

## What was missing / broken

- No pre-registered, same-universe, costed, walk-forward test existed per asset class; prior "edge" claims were signal-pick profit
  factors with no portfolio-level benchmark (equal-weight buy-and-hold of the same universe).
- Round-1 BOND/COMMODITY de-risked variants let cash earn 0%, biasing them against the benchmark.
- FX carry, crypto funding carry, COT positioning and short-horizon equity reversal had never been tested.
- FRED is unreachable over plain HTTP from this PC (timeouts), which stalled two subagents.
- ChatGPT answers were lost by the neo harvester because ChatGPT collapses long prompts.

## What changed

- `docs/research/asset-class-strategies/PROTOCOL.md` (shared pre-registered protocol) and per-class folders: crypto (daily + round2_funding),
  equity_etf (+round2), forex (+round2 carry), bond (+round2 T-bill cash), commodity_futures (+round2), cot. Each has HYPOTHESES.md written
  BEFORE the run, run.py (`--offline` reproducible), test_causality.py, results.json, RESULT.md.
- `tools/neo_ask.py` (BrowserOS neo chat-site driver; marker fix for ChatGPT) and `tools/panel.py` (parallel OpenAI-compatible panel that records the SERVED model).
- `BRIEFING.md`, `reviews/` (Round B critique prompt + 15 answers + `ROUNDB_DIGEST.md`; blind Round A and the fmhy panel are still running and are NOT included).
- `data_fred/` FRED cache fetched through neo (MANIFEST.json with SHA-256 and completeness flags).
- `docs/key_findings_ledger.jsonl` + `docs/KEY_FINDINGS_LEDGER.md`: KF-2026-014..027 appended (ledger now 27 entries).
- NOT committed: `cot/raw/` (32.6 MB raw CFTC zips; SHA-256 in `cot/results.json`, re-download from cftc.gov) and Python caches.

## Results (all NO-IMPROVEMENT vs same-universe equal-weight, 0 PASS)

CRYPTO daily regime Sharpe 0.804 vs 0.415 CI [-0.335,+1.098]; funding carry headline -1.40 (V1 not claimed: ~3.2% on capital < 4.06% cash);
EQUITY 0.957 vs 0.994, round2 0.916 vs 0.994; ETF 0.525 vs 0.832 (significantly worse); BOND 0.366 vs 0.463, round2 with T-bill 0.605 vs 0.458 CI [-0.21,+0.54];
COMMODITY ETF 0.517 vs 0.566, round2 0.832 vs 0.566 CI [-0.17,+0.79]; FOREX spot -0.05 vs 0.23, carry -0.31 vs -0.11; COT 0.790 vs 0.610 CI [-0.06,+0.47].
Cash-at-0% artefact is real (+0.24..0.28 Sharpe) but moves no verdict. Drawdown control is the only consistent benefit (risk, not alpha).

## Verification

- Coordinator re-ran test_causality and `run.py --offline` for crypto, equity_etf (+round2), bond (+round2), commodity_futures (+round2), forex (+round2), crypto round2_funding and cot:
  all tests pass and verdict, N, CIs, fold counts reproduced.
- Ledger validated: JSONL parses, MD index IDs == JSONL IDs (27).
- Caveats carried into every entry: fixed 2026-hindsight universes (survivorship), ETF-not-futures proxies, Yahoo =F series roll-spliced/unadjusted, short commodity ETF window (~7y),
  EUR/GBP OECD rates stale since 2026-01, program-wide multiplicity (N~77+) not charged by the per-study Bonferroni/DSR. Research only; nothing registered forward.

## Addendum 2026-12-14 - Round 3 (pre-registered, N=209, program-wide Bonferroni z=3.6735): 0 PASS, 0 CANDIDATE-EXPLORATORY

Round 3 ran 10 hypotheses from the digest-verified blind-panel shortlist (ROUND3_PREREG.md fixed BEFORE running; program multiplicity 149 + 60 = 209).
All NO-IMPROVEMENT, each reproduced by the coordinator (tests + run.py --offline): BOND TIPS/IEF RV Sharpe diff -0.194 z=-2.07 (significantly worse); FX breakout NEVER TRADED (threshold grid cannot fire,
ratio min 0.79), FX skewness z=0.71, FX reversal diff -0.502 at ~107x turnover; crypto funding tilt z=0.04, reversal gross +47.6% net -16.9%, crowding gate z=-1.46;
low-vol family equity z=-0.40, crypto z=-0.42, commodity z=3.61 (below 3.67, 2/5 folds, weak EW benchmark, mostly T-bill de-risking).
Ledger KF-2026-030..033. Stop rule met (3 consecutive rounds without a PASS): loop stopped; no round 4 started.
Findings: a causality test caught a real look-ahead (funding settlement millisecond jitter); pre-registered threshold grids must be checked against the feature's min/median/max before fixing them (R3-03).

## Addendum 2026-12-14 - Cross-check, neo research, Round 4 (OHLCV lever; pre-registered N=226, z=3.6934): 0 PASS, 0 CANDIDATE-EXPLORATORY

- Cross-check vs COMS notes (reviews/CROSSCHECK_COMS.md): 21 agree / 1 contradict / 10 not-comparable; no positive claim passes our protocol; H-119 430 'forward' rows verified 100% backfilled at source (true forward n=0), correcting the n=439 label in KF-2026-013 (KF-2026-034).
- Survivorship quantified: EW-38 Sharpe 0.986 vs SPY 0.819 (+0.167, CI [0.048,0.306]) (KF-2026-035). Yahoo OHLCV lever confirmed via BrowserOS neo in-page fetch (SPY/QQQ/IWM/EFA/EEM in data_ohlcv/, 0 nulls) (KF-2026-036).
- Round 4 (ROUND4_PREREG.md before running): confirmatory commodity low-vol on 11 futures + two disjoint ETF halves: signs agree, z 3.15 / 1.87 / 3.41 all below 3.69, de-risking not alpha (KF-2026-037);
  overnight vs intraday on SPY/QQQ/IWM (gross premium real, 504 sides/yr at 5bp kills it, SPY break-even < 0.02bp), turn-of-the-month and Halloween all NO-IMPROVEMENT (KF-2026-038; results.json gross_oos_ret field is mislabelled, verdict independent of it).
- No replies yet to notes/kilo-xcheck-ask-2026-12-14. Ledger KF-2026-001..038. Nothing registered forward.

## Addendum 2026-12-14 (later) - Round 5: fixed risk overlays vs matched-vol static blend (N=242, z=3.7108): 16 studies, 0 PASS, 0 RISK-OVERLAY-CANDIDATE

ROUND5_PREREG.md before running. Rules (no grid): Faber 210d trend filter and 15% vol target, per class (equity, sector equity, bond, commodity, FX, crypto) and cross-asset, time-disjoint halves incl. 2007-09, judged vs a matched-volatility static blend (does timing beat holding less?).
All 16 NO-IMPROVEMENT on both objectives; largest full-period z = 1.63. A trend filter cuts SPY max drawdown -55% -> -22% vs buy-and-hold (independently recomputed) but vs the matched blend the benefit is the 2007-09 crisis only. KF-2026-040.
Long-history OHLCV (37 ETF/crypto files, 1993-2007 start) fetched via BrowserOS neo into data_ohlcv/. Peer replies (freebuff, hermes) agree FX carry / crypto funding fail; commodity drawdown effect = same phenomenon (KF-2026-039).
Pending (not committed here): /audit4 vs /audit /audit2 /audit3 class cross-check and mutual-fund comparison (two agents running).

## Addendum 2026-12-14 (later) - /audit..audit4 class cross-check and mutual-fund comparison (KF-2026-041, 042)

- /audit4 (Challenger Ledger) agrees with our headline (nothing survives; 5-month OOS underpowered) but is a different estimand (signal-pick PF vs incumbent, not same-universe EW). money_ready_verdict.json was REGENERATED 2026-12-14T13:13Z (verified by coordinator against the live file; CRYPTO intrabar PF 0.9772 -> 1.0277); this corrects KF-2026-012. Same-class PFs differ by estimand across pages (CRYPTO 1.03 / 0.81 / 0.26); the /audit ETF table mixes n=75 with PF 1.5558 (policy n=44); audit4 trial count 81 vs 15 cells unreconciled.
- Mutual-fund prediction work is live-site only (findmutualfunds2), invisible to all audit pages (n=0 INSUFFICIENT_DATA in the gate); its 35 closed positions are a backfilled backtest (created 02-12..15, hold up to 334d): 14W/21L, mean -2.47%, PF 0.467 (recomputed). Five tests proposed, none run.
- Snapshots under reviews/audit_snapshots/ (small ones); NOT committed: live_dashboard_data.json (21.8MB), live_audit3_audit3_evidence.json (4MB), audit.html (1.4MB); SHA-256 in AUDIT_PAGES_CROSSCHECK.md.

## Addendum 2026-12-14 (later) - Round 6 (ROUND6_PREREG.md, N=258, z=3.727): 0 PASS, 0 CANDIDATE-EXPLORATORY; neo-unblocked data

Cboe VIX futures term-structure carry (6 variants; short-M1 hit ruin 2018-02-05, +86.6% in the Mar-18 contract verified in the raw file; SPY 0.75 excess Sharpe beats all), CFTC managed-money COT on 6 commodity ETFs (z -0.05), mutual-fund rank persistence on 81 survivors (z 0.05, OOS IC 0.0004; informative null), S&P point-in-time audit (only 19.0% of tested removed tickers have usable Yahoo prices; corrected EW S&P 500 infeasible before ~2020). KF-2026-045..048. Also KF-2026-043/044 (audit4 review, 'promoted' definition). Not committed: round6_pit/raw (12.7MB CSVs, SHA-256 in results.json), data_funds (81 NAV CSVs).
