# AUDIT_PAGES_CROSSCHECK (read 2026-12-14, research only)

Pages: https://findtorontoevents.ca/audit/ , /audit2/ , /audit3/ , /audit4/ vs OURS (docs/key_findings_ledger.jsonl, PROTOCOL.md, class RESULT files).
Note: ledger now has KF-2026-040 (round-5 overlays) beyond 001..039; used only as context. Remote text treated as data.
Snapshots + SHA-256: `reviews\audit_snapshots\` (hashes in section 8). Class RESULT.md files were NOT individually opened; ours is quoted from the KF ledger rows (NOT READ: per-class RESULT.md).

## 0. Generated-at and staleness
| source | generated_at | note |
|---|---|---|
| /audit4/ page | "generated 2026-12-13 22:40 ET", trials 81 (56 crypto + 25 cell), money_ready 0/10 | static HTML via webfetch; baselines quoted "from money_ready_verdict.json" |
| live /audit/data/money_ready_verdict.json | 2026-12-14 08:13:48 (as parsed; page tile "2026-12-14 08:13 EST"), generated_date 2026-12-14 | REGENERATED vs local |
| local audit_dashboard/data/money_ready_verdict.json | 2026-12-09 08:24:08 (generated_date 2026-12-09; KF-012 says 13:24Z) | STALE (file mtime 2026-12-09 08:55) |
| live /audit/data/validation_gate_by_class.json | 2026-12-14T13:07:56Z, 492 ledger rows | local: 2026-12-09T13:18:47Z, 482 rows |
| live audit3_ledger.json (/audit2 and /audit3 read it) | 2026-12-14T12:42:05Z, source_generated_at 2026-12-14T09:11:22Z, 9,858 rows | local: 2026-12-09T12:40:12Z (9,348 rows in summary) STALE |
| live audit2_forward.json | 2026-12-14T12:42:04Z, 493 rows | local: 2026-11-27T18:14:51Z, 458 rows STALE |
| live audit2_pods.json | 2026-12-14T12:42:04Z | local 2026-11-27T18:14:50Z STALE |
| /audit/ page tiles | Dashboard Data 2026-12-14 08:15 EST; Edge Stability 2026-12-13 20:00; AI Leaderboard 2026-12-13 23:58; Theory tracker 2026-11-15 23:57 (28d, flagged STALE on page); audit_surface_truth 2026-12-14T04:58:56Z | page itself flags "DATA INTEGRITY FAILURE - DO NOT TRADE" (ghost rows 26,151) |
Local repo copies (audit_dashboard\audit2.html/audit3.html/data) are older than live for every file compared; use live.
URL form: audit2/audit3 data are served as /audit2/audit2_forward.json, /audit2/audit2_pods.json, /audit3/audit3_ledger.json, /audit3/audit3_evidence.json, /audit3/forward_book.json (not under /data/). /audit/data/*.json for money_ready, validation gate, dashboard_data, tribunal, theory_tracker.

## 1. Per-class tables
Columns: page | headline metric | n | window | cost basis | benchmark | verdict | generated_at.
Estimands differ by page (this matters for section 2): /audit4 = challenger backtest PF per trade; /audit money_ready = incumbent signal-pick PF (intrabar first-touch); /audit3+/audit2 = closed-pick net expectancy/PF + selection alpha vs hold; OURS = walk-forward net Sharpe difference vs same-universe equal-weight.

### CRYPTO
| page | metric | n | window | cost | benchmark | verdict | gen |
|---|---|---|---|---|---|---|---|
| /audit4 | MA50200_LS OOS PF 1.353 (IS 1.458); mean/trade +1.82% CI [-0.83%,+4.64%]; DSR 0.405; class PBO 0.20 | 149 OOS | 8 majors 4h, 2023-12..2026-12; OOS ~5 mo | 40 bps round trip | class baseline PF 1.028 | NOT PROVEN, CI crosses zero | 2026-12-13 22:40 ET |
| /audit4 other | DONCH20_S 0.776/1.024 n=314; KELT_LS 1.096/0.995 n=573; BBZ2_LS 0.655/0.831 n=934; DONCH20_L 1.306/0.815 n=264; TSMOM30 0.955/0.775 n=2238; RSI2_L 0.815/0.522 n=446 (IS/OOS) | as listed | same | same | | none beat 1.028 except MA50200_LS | same |
| /audit money_ready | intrabar PF 1.0277 (old 0.9772); policy-clean PF 0.2648 (n 24,796); expectancy -0.051889; CI [-0.048396,-0.043136]; WF OOS PF 0.2775 | 3,999 intrabar | not stated | class slippage (not printed) | none | NOT_READY (basis intrabar_truth) | 2026-12-14 08:13 |
| /audit page class table | n=3993 WR 39.5% PF 0.258 NOT money-ready | 3,993 | n/s | n/s | none | NOT money-ready | audit_surface_truth 2026-12-14T04:58:56Z |
| /audit gate board | H-119 n=440 DSR 0.5719 maxDD 0.5226 Sharpe 0.3476 PF 1.3067 | 440 (471 rows) | fwd after 2026-11-19 | n/s | none | REJECT | 2026-12-14T13:07:56Z |
| /audit shadow tile | crypto_rsi5070_us net PF 1.07 @16bp, CI-LB 0.88 (bar 1.15), n 457, IS/OOS 1.05/1.10 | 457 | live | 16 bp | none | SHADOW, never sized | sidecar 2026-12-14 13:15Z |
| /audit3 | PF 0.81 (n=7,946 net 9.8bp); net -0.37%/trade CI [-0.634,-0.114] ; sel. alpha -0.42% [-0.76,-0.11] n=1605; DSR 0.000; required_n 1293 | 7,946 | 2026-02-17..2026-12-14 (all classes) | 0.0997% RT measured | hold of same instrument | KILL | 2026-12-14 12:42Z |
| /audit2 | same ledger: KILL, -0.3674, DSR 0.000; forward H-119 n=440 net PF 1.146 CI-LB 0.9473 IR 0.054, bench coverage 79.8% (gate needs 90%) | 7,946 / 440 | | | BTC-USD hold | KILL; pod DECLINED; accruing | 2026-12-14 12:42Z |
| OURS KF-014 | OOS net Sharpe 0.804 vs EW 0.415, diff +0.389 CI [-0.335,+1.098], DSR 0.376, 4/5 folds (3/5 at 2x) | N=24 variants | daily 2020-09-01..2026-12-12, OOS 2022-09-01 (1564d) | 20bp per side (=40bp RT) | EW buy-hold 10 USDT pairs | NO-IMPROVEMENT | 2026-12-13 |
| OURS KF-025/033 | funding carry V3 Sharpe -1.40 CI [-4.28,+1.08]; low-funding R3-04 diff +0.006 z=0.04; R3-05 reversal diff -0.322 z=-1.88 | N=7 / program 209 | 2022-2026 | 20bp/side | EW monthly | NO-IMPROVEMENT | 2026-12-13/14 |
| OURS KF-032 | crypto low-vol 0.497 vs 0.605, diff -0.107 CI [-0.621,+0.405] z=-0.42 | 18 (family) | OOS 2022+ | 20bp | EW | NO-IMPROVEMENT | 2026-12-14 |

### EQUITY
| page | metric | n | window | cost | benchmark | verdict | gen |
|---|---|---|---|---|---|---|---|
| /audit4 | best KELT OOS PF 0.925 n=59 (win 39.0%, mean -0.28% CI [-2.649,2.323]); DONCH20 0.566 n=70; MA50200 0.284 n=11; incumbent PF 1.146 | 59-70 (max 70) | daily ~10y; OOS ~5 mo | 10 bps RT | incumbent PF | UNDER-POWERED | 12-13 22:40 ET |
| /audit money_ready | intrabar PF 1.146 (old 1.1507) n=431 (old 422); policy PF 0.6011 n=325; exp +0.009357; CI [-0.008981,-0.003295]; WF OOS PF 0.4148 | 431 | n/s | n/s | none | NOT_READY | 12-14 08:13 |
| /audit page | n=431 WR 27.8% PF 0.5344 | 431 | | | | NOT money-ready | 12-14 04:58Z |
| /audit3 | PF 1.03 n=989 net 5.1bp; net +0.07% CI [-0.537,0.657]; sel. alpha -0.11% [-0.46,0.24] n=768; DSR 0.003; required_n 48,326 | 989 | 2026-02-17..12-14 | 0.05% | hold | WEAK | 12-14 12:42Z |
| /audit2 | same; pod POD-EQUITY-BREAKOUT DECLINED (cites OOS Sharpe +0.61 on 33 folds); 0 forward rows | | | | SPY TR | WEAK | 12-14 |
| OURS KF-015/024/032 | EW 38 large caps: net Sharpe 0.957 vs 0.994 diff -0.037 CI [-0.336,+0.290], 0/5 folds; round-2 VMOM_10 0.916 vs 0.994; low-vol 0.957 vs 1.035 z=-0.40 | N program 209-242 | 2010-2026 | 5bp/side | EW same 38 stocks | NO-IMPROVEMENT | 12-13/14 |

### ETF
| page | metric | n | window | cost | benchmark | verdict | gen |
|---|---|---|---|---|---|---|---|
| /audit4 | best MA50200 PF 3.515 n=8 (CI [-6.766,38.463]); KELT 1.510 n=52 mean +0.65% CI [-0.462,1.907]; DONCH20 0.795 n=54; incumbent PF 0.080; headline "best challenger 1.510 KELT n=52" | 8-54 | daily; OOS ~5 mo | 10 bps RT | incumbent 0.080 | UNDER-POWERED | 12-13 22:40 ET |
| /audit money_ready | intrabar PF 0.0796 n=75 (unchanged); policy PF 1.5558 n=44 (old 1.4269 n=37); exp -0.019026 CI [-0.018074,+0.009101] | 75 / 44 | n/s | slippage 8 bps (details) | none | INSUFFICIENT_DATA | 12-14 08:13 |
| /audit page | n=75 WR 41.3% PF 1.5558 (mixes policy PF with intrabar n) | 75 | | | | NOT money-ready | 12-14 04:58Z |
| /audit3 | PF 1.01 n=599; net +0.02% CI [-0.408,0.435]; DSR 0.001; required_n 278,150 | 599 | | 0.05% | hold | WEAK | 12-14 |
| /audit2 | same; gate board ETF n=19 INSUFFICIENT_DATA; H-2026-11-19-03 n=18 PF 0.177 (gate) vs 0.154 (forward) | 19 | | | SPY TR | | |
| OURS KF-015/038 | ETF 14: Sharpe 0.525 vs 0.832, diff -0.307 CI [-0.500,-0.101] (significantly worse than EW); overnight family z -6.9..-8; 0/5 folds | | 2010+ | 5bp | EW | NO-IMPROVEMENT | |

### FOREX
| page | metric | n | window | cost | benchmark | verdict | gen |
|---|---|---|---|---|---|---|---|
| /audit4 | best MA50200 OOS PF 0.714 n=14; DONCH20 0.459 n=35; KELT 0.352 n=35; incumbent PF 0.629 | 14-35 | daily; OOS ~5 mo | 4 bps RT | incumbent | UNDER-POWERED | 12-13 22:40 ET |
| /audit money_ready | intrabar PF 0.6265 (old 0.6231) n=712 (old 702); policy PF 0.1795 n=458; exp -0.018521 CI [-0.027223,-0.008254] | 712 | | | | NOT_READY | 12-14 08:13 |
| /audit page | n=710 WR 31.9% PF 0.2661 | 710 | | | | NOT money-ready | 12-14 04:58Z |
| /audit3 | PF 0.56 n=262 net 2.9bp; net -0.20% CI [-0.402,-0.026]; DSR 0.000; required_n 197 | 262 | | 0.02% | hold | KILL | 12-14 |
| /audit2 | same; pod POD-FOREX-USDJPY-MOMENTUM OBSERVE (lab PF 2.03 n=42), 0 forward rows | | | | DXY | KILL | |
| OURS KF-018/019/031/026 | spot TSMOM net Sharpe -0.05 vs EW 0.23, DSR 0.08; carry -0.31 vs -0.11 CI [-0.69,+0.27]; round-3 all NO-IMPROVEMENT; gross Sharpe ~0 (no edge pre-cost) | | 2010-2026 | 2bp/side | EW basket | NO-IMPROVEMENT | |

### COMMODITY
| page | metric | n | window | cost | benchmark | verdict | gen |
|---|---|---|---|---|---|---|---|
| /audit4 | best KELT PF 4.529 n=15 (mean +6.18% CI [-0.318,14.788]); DONCH20 1.322 n=16; MA50200 PF "inf" n=2 (excluded, flagged as artifact); incumbent 1.066 | 2-16 | OOS ~5 mo | 8 bps RT | incumbent | UNDER-POWERED | 12-13 22:40 ET |
| /audit money_ready | intrabar PF 1.0662 (old 1.0498) n=255 (old 251); policy PF 0.2532 n=45 (old 14); exp -0.011104 CI [-0.032918,-0.006749]; WF OOS PF 0.89 | 255 | | | | NOT_READY (page text still says WATCH from 2026-11-16 snapshot) | 12-14 08:13 |
| /audit page | n=255 WR 23.7% PF 0.1894 | 255 | | | | NOT money-ready | 12-14 04:58Z |
| /audit3 | PF 0.28 n=20 net 15bp; net -2.22% CI [-5.656,0.354]; sel. alpha -4.15% [-8.57,-0.61] n=12 | 20 | | 0.15% | hold | WEAK | 12-14 |
| /audit2 | same; local old ledger showed COMMODITY PF 3.872 n=5; gate H-2026-11-19-05 n=2 (PF null in gate, 99.0 in audit2_forward) | 2 | | | GSG | WEAK / INSUFFICIENT | |
| OURS KF-017/023/032/037 | ETF EW Sharpe 0.517 vs 0.566; round-2 0.832 vs 0.566 diff +0.266 CI [-0.172,+0.790], 2/5 folds; low-vol 1.021 vs 0.179 diff +0.842 z=3.61 (2/5 folds) fails bar z 3.67; confirmatory: sign agrees, size not at z 3.69 | N 226 | ~2014+ | 5bp/side | EW | NO-IMPROVEMENT (sign-positive lead) | |

### FUTURES
| page | metric | n | window | cost | benchmark | verdict | gen |
|---|---|---|---|---|---|---|---|
| /audit4 | best KELT OOS PF 0.632 n=33; DONCH20 0.471 n=42; MA50200 0.061 n=6; incumbent PF 1.286 | 6-42 | OOS ~5 mo | 6 bps RT | incumbent | UNDER-POWERED | 12-13 22:40 ET |
| /audit money_ready | intrabar PF 1.333 (old 1.2623) n=103 (old 100); policy PF 1.6253 n=18; exp +0.011548; no CI, DSR null | 103 | | | | NOT_READY | 12-14 08:13 |
| /audit page | n=101 WR 38.9% PF 1.6253 | 101 | | | | NOT money-ready | 12-14 04:58Z |
| /audit3 | PF 2.38 n=5; net +3.28% CI [-1.131,7.089]; req n 60 | 5 | | 0.1% | GSG | INSUFFICIENT_N | 12-14 |
| /audit2 | same | 5 | | | GSG | INSUFFICIENT_N | |
| OURS KF-017/037 | futures net Sharpe 0.450 vs 0.552 diff -0.102 CI [-0.27,+0.06] DSR 0.30; low-vol confirmatory 1.354 vs 0.610 z=3.15 (below 3.69), 1/5 folds, lags EW return | 11 series | | 5bp | EW | NO-IMPROVEMENT | |

### BOND
| page | metric | n | gen |
|---|---|---|---|
| /audit4 | NOT SHOWN (no BOND cell; 10-class gate count only) | - | - |
| /audit money_ready | intrabar PF 0.2925 n=43 (unchanged); policy n=0; WR 0 | 43 | INSUFFICIENT_DATA |
| /audit page | n=43 WR 0% PF 0 | 43 | NOT money-ready |
| /audit3 / /audit2 | PF 0.58 n=37 net 5.2bp; net -0.23% CI [-0.432,-0.023]; sel. alpha -0.02% [-0.33,0.30]; required_n 132; benchmark AGG/T-bills | 37 | KILL (n=37 < proven_min 100 but KILL uses CI) |
| OURS KF-016/022/030 | BOND ETF 10: OOS Sharpe 0.366 vs EW 0.463; round-2 T-bill cash 0.605 vs 0.458 diff CI [-0.214,+0.539]; TIP/IEF breakeven diff -0.194 CI [-0.382,-0.015] | 14 variants | NO-IMPROVEMENT |

### MUTUAL_FUND / MEME / PENNY_STOCK
| page | metric | n | verdict |
|---|---|---|---|
| /audit4 | not shown | - | - |
| /audit money_ready | MUTUAL_FUND n=0; MEME n=10 PF 0.0234 exp -0.065758; PENNY_STOCK n=4 PF 0.1779 (all legacy_fallback, no intrabar) | 0/10/4 | INSUFFICIENT_DATA |
| /audit page | same rows; MEME WR 10%, PENNY 50% | | INSUFFICIENT_N |
| /audit3 / /audit2 | no rows for these classes in `classes` (cost model lists MEME 0.3%, PENNY 0.3%, MUTUAL_FUND 0.08%); /audit2 graveyard: "Meme / gainer ML: forward claims (580%) contradict live results (5% WR v2)" | - | not scored |
| validation gate | class_trial_estimates list MEMECOIN 40, INDEX_STOCK 12 (names differ from MEME/PENNY/MUTUAL_FUND) | | |
| OURS | none (out of scope) | | NOT READ / not studied |
Mutual-fund pages findmutualfunds*.html were also fetched incidentally into audit_snapshots (live_findmutualfunds*) but are NOT analyzed here (out of scope).

## 2. AGREE / CONTRADICT / NOT-COMPARABLE per class
Unit = one cross-source comparison of a verdict or number.
CRYPTO (AGREE 3, CONTRADICT 3, NOT-COMP 3)
- AGREE: all five sources deny a proven edge (audit4 NOT PROVEN, audit KILL/REJECT, audit3 KILL, ours NO-IMPROVEMENT). Audit4 CI [-0.83%,+4.64%] includes 0 <-> our KF-014 diff CI [-0.335,+1.098] includes 0. DSR 0.405 (audit4) vs 0.376 (KF-014): both far below 0.95. Cost basis agrees: 40bp RT = our 20bp/side.
- CONTRADICT (same class, same day): class PF 1.0277 (money_ready intrabar, audit4 baseline) vs 0.814 (audit3) vs 0.2648 (policy-clean) vs 0.258 (/audit table); H-119 PF 1.146 (audit2) vs 1.3067 (validation gate); audit4 "winner" PF 1.353 sits inside a class audit3 labels KILL (net -0.37%/trade).
- NOT-COMP: audit4 OOS ~5 months vs our 4.3-year OOS; PF per trade vs Sharpe diff vs EW; audit3 cost 10bp RT vs 40bp RT.
EQUITY (AGREE 2, CONTRADICT 2, NOT-COMP 2)
- AGREE: nobody proves edge; audit4 best OOS PF 0.925 (<1) and ours diff -0.037 both say no improvement.
- CONTRADICT: PF 1.146 (intrabar) vs 0.6011 (policy) vs 0.5344 (/audit table) vs 1.0336 (audit3); audit4 labels EQUITY incumbent PF 1.146 as the bar while the /audit page shows PF 0.53 for the same class.
- NOT-COMP: PF vs Sharpe vs EW; audit2 pod text cites "OOS Sharpe +0.61 on 33 folds" vs ours -0.04 diff.
ETF (AGREE 1, CONTRADICT 3, NOT-COMP 2)
- AGREE: no proof.
- CONTRADICT: incumbent PF 0.080 (money_ready intrabar, audit4) vs 1.5558 (same file, policy, shown on /audit table next to n=75) vs 1.013 (audit3); audit4 "best challenger 1.510" is a PF on n=52 vs our ETF diff -0.307 CI [-0.500,-0.101] (significantly worse than EW); MA50200 PF 3.515 n=8 is noise.
- NOT-COMP: monthly cadence (audit2) vs daily.
FOREX (AGREE 3, CONTRADICT 1, NOT-COMP 2)
- AGREE: PF<1 on every page (0.629/0.6265/0.556/0.714 best challenger n=14), ours gross Sharpe ~0 (no edge). Direction of verdict is consistent.
- CONTRADICT: PF 0.6265 (intrabar) vs 0.1795 (policy) vs 0.2661 (/audit table) vs 0.5563 (audit3).
- NOT-COMP: PF vs Sharpe; carry not in audit4.
COMMODITY (AGREE 1, CONTRADICT 3, NOT-COMP 3)
- AGREE: UNDER-POWERED/WEAK agree with ours "sign-positive lead, size does not confirm".
- CONTRADICT: incumbent PF 1.066 (intrabar, audit4) vs 0.2532 (policy) vs 0.1894 (/audit table) vs 0.2777 (audit3 n=20) vs old audit3 3.872 (n=5); audit4 best challenger PF 4.529 n=15 vs audit3 net -2.22%/trade; /audit page text still says COMMODITY is the only WATCH (2026-11-16 snapshot) while live money_ready has none (watch: []).
- NOT-COMP: n 2-16 vs ours N 226 trials.
FUTURES (AGREE 1, CONTRADICT 2, NOT-COMP 2)
- AGREE: UNDER-POWERED; ours low-vol z 3.15 below bar.
- CONTRADICT: PF 1.333/1.286 (intrabar) vs 1.6253 (policy n=18) vs 2.38 (audit3 n=5); audit4 best challenger 0.632 (n=33) vs ours futures low-vol Sharpe diff +0.744 (positive).
- NOT-COMP: n=5 (audit3) is not evidence.
BOND (AGREE 2, CONTRADICT 1, NOT-COMP 1): audit4 absent; money_ready PF 0.2925 n=43 vs audit3 PF 0.58 n=37 (CONTRADICT in magnitude); both and ours say no edge (AGREE).
MUTUAL_FUND / MEME / PENNY (AGREE 0, CONTRADICT 0, NOT-COMP 3): only money_ready/legacy; no audit3 rows; no audit4; not ours.

## 3. money_ready_verdict.json: regenerated? YES
Live generated_at 2026-12-14 08:13:48 (date 2026-12-14) vs local 2026-12-09 08:24:08. summary identical: money_ready [], watch [], n_classes 10; "source: alpha_engine/money_ready_verdict.py --json". Local SHA-256 927F08DF...84; live EB37A69C...130 (full below). Intrabar PF (the "incumbent PF" audit4 cites):
| class | old (12-09) PF / n | live (12-14) PF / n | audit4 value | matches |
|---|---|---|---|---|
| CRYPTO | 0.9772 / 3952 | 1.0277 / 3999 | 1.028 | live |
| EQUITY | 1.1507 / 422 | 1.146 / 431 | 1.146 | live |
| FUTURES | 1.2623 / 100 | 1.333 / 103 | 1.286 | neither (intermediate regen, inferred) |
| COMMODITY | 1.0498 / 251 | 1.0662 / 255 | 1.066 | live |
| FOREX | 0.6231 / 702 | 0.6265 / 712 | 0.629 | neither (intermediate, inferred) |
| ETF | 0.0796 / 75 | 0.0796 / 75 | 0.080 | both |
| BOND | 0.2925 / 43 | 0.2925 / 43 | not shown | - |
Verdict labels unchanged (ETF/BOND/MEME/PENNY/MUTUAL_FUND INSUFFICIENT_DATA; CRYPTO/EQUITY/COMMODITY/FOREX/FUTURES NOT_READY). Drift block in live file: baseline 2026-12-13T16:01:00-05:00; per-class n_delta CRYPTO +7, FOREX +2, FUTURES +2, others 0; pf_delta (policy PF) ETF +0.0569, FOREX -0.0163, EQUITY -0.0214, COMMODITY +0.0638, CRYPTO +0.0023, FUTURES 0.
Reading: audit4 (written 12-13 22:40 ET = 12-14 03:40Z) used a build between our 12-09 copy and the 12-14 08:13 regen. Local copy (and our KF-012/PROTOCOL numbers) is stale; the CRYPTO baseline crossed 1.0 (0.9772 -> 1.0277) just from 47 new rows. FUTURES 1.286 and FOREX 0.629 are not in either file I hold; the intermediate file itself is NOT READ.
Policy-clean PF (other field, same file) moved more: ETF 1.4269->1.5558, FOREX 0.5378->0.1795, EQUITY 0.5864->0.6011, COMMODITY 0.2101 (n14)->0.2532 (n45), CRYPTO 0.2701->0.2648, FUTURES 1.0093 (n13)->1.6253 (n18).

## 4. Coverage gaps and thin n
- BOND: on /audit, /audit2, /audit3, money_ready, OURS; NOT on /audit4. MUTUAL_FUND/MEME/PENNY_STOCK: only /audit (table + money_ready); absent from /audit3 classes, /audit2 table, /audit4, ours.
- Verdict without enough n: ETF money_ready verdict from n=44 policy / 75 intrabar (<100); BOND n=43/37; COMMODITY audit3 n=20; FUTURES audit3 n=5, money_ready 103 intrabar but policy n=18; MEME 10; PENNY 4; MUTUAL_FUND 0; validation-gate COMMODITY n=2, ETF n=19, CRYPTO H-2026-11-19-07 n=19, -02 n=9, -01 n=3.
- audit4: every challenger cell n < 100 except crypto TSMOM30 (2238), BBZ2_LS (934), KELT_LS (573), RSI2_L (446), DONCH20_S (314), DONCH20_L (264) in OOS; all five non-crypto classes max n=70; the page admits "largest OOS sample any cell reached was 70".
- audit4 shows 5 classes (ETF/EQUITY/FOREX/COMMODITY/FUTURES) + CRYPTO = 6 while headline says money_ready "0 / 10 classes".
- Class naming: validation-gate estimates use MEMECOIN and INDEX_STOCK, money_ready uses MEME/PENNY_STOCK/MUTUAL_FUND.
- audit3 page caveat: coverage bias, 21.27% of closed picks covered by selection path, 59.25% scoreable; 8,049 of 17,907 closed picks unscored.

## 5. Internal inconsistencies (same class/day)
1. ETF PF: money_ready intrabar 0.0796 n=75 vs the same file's policy_clean 1.5558 n=44; /audit table prints "n=75 PF 1.5558" (n from one basis, PF from another); audit3 PF 1.0131 n=599 (all live files 2026-12-14).
2. CRYPTO PF: 1.0277 (n 3,999, money_ready intrabar) vs 0.2648 (n 24,796 policy) vs 0.258 (n 3,993, /audit table) vs 0.814 (n 7,946, audit3) vs 1.3067/1.146 for H-119 (n 440) in gate vs audit2. Page text on /audit still prints a 2026-11-16 snapshot "CRYPTO 35.8% PF0.92 n=3716" and "COMMODITY only WATCH".
3. H-119: validation gate PF 1.3067, DSR 0.5719, Sharpe 0.3476 vs audit2 net PF 1.146, CI-LB 0.9473; H-2026-11-19-02 PF 4.9461 (gate) vs 3.2571 (audit2); H-2026-11-19-03 0.177 vs 0.154; H-2026-11-19-07 0.195 (n=19) vs 0.1477 (n=20); H-2026-11-19-05 PF null vs 99.0.
4. Cost basis: CRYPTO 0.0997% RT (audit3) vs 16bp (rsi5070 tile) vs 40bp RT (audit4) vs 20bp per side (ours). Equity/ETF 10 bps RT audit4 = ours 5/side but audit3 0.05% RT (10x lower).
5. Window: audit4 OOS ~5 months vs audit3 2026-02-17..12-14 vs money_ready undefined vs ours OOS 2022-09..2026-12 (crypto), 2010+ (equity/FX/ETF).
6. COMMODITY: audit3 old PF 3.872 n=5 -> new 0.2777 n=20; audit4 PF 4.529 n=15; money_ready 1.0662/255; /audit table 0.1894/255 (same n, PF 1.066 vs 0.189).
7. Class-level WATCH: "money_ready 0/10, 0/9 classes" (page text) vs sentences like "0/10 ... COMMODITY is the only WATCH"; audit4 says 0/10; live JSON watch [] (so the page's WATCH sentence is stale).
8. /audit says "0/9 asset classes" in one block and "0/10" in another.
9. audit2 pod text "EQUITY OOS Sharpe +0.61 on 33 folds, ETF +0.21 on 53" vs /audit WF table "EQUITY 0.020 (35 folds), ETF 0.495 (54 folds)".
10. Trial counts: audit4 "trials 81 (56+25)" and "66 configs collapsed into 15 cells" (15 cells shown ~ 12 cells of 3; 25 cell trials NOT reconciled), audit3 67 tested/379 cells, ours 209-242 program N.

## 6. How audit4 relates to ours
Crypto MA50200_LS (OOS PF 1.353, n=149, mean +1.82% CI [-0.83,+4.64], DSR 0.405, class PBO 0.20):
- vs KF-2026-014 (daily regime V21 hold EW while BTC>SMA100): same family (trend filter) different estimand: audit4 = long/short per-trade PF on 4h bars vs class incumbent PF 1.028; ours = long-only EW-gated portfolio Sharpe vs EW buy-hold. Both: CI includes 0, DSR < 0.5, parameter fragility (ours V22 SMA200 0.544 vs V21 1.44; audit4 trend MA50200 wins and ISL/OOS spread across 7 variants, 1 of 7 beats 1.0 OOS ex-MA50200 and DONCH20_S 1.024 n=314). Agree on "not proven".
- audit4 per-symbol concentration (OOS from BNB, ETH, LINK, SOL; BTC -11%, XRP -55%) is consistent with our KF-014 fold-2 (2023-24 bull) losing 86pp excess; not directly comparable.
- Funding carry (KF-025/033): audit4 has no funding/carry strategy; not comparable. Their trend/mean-reversion set is OHLCV only. Our funding V1 "always-on BTC+ETH" Sharpe 4.01 not claimed (below cash rate on capital); no overlap.
- Low-vol (KF-032): audit4 tests none; our crypto low-vol 0.497 vs 0.605 negative. Not comparable.
- OOS window: audit4 ~5 months (their own words "too short to tell") vs ours 1564 days; audit4 chose in-sample champion among 56 trials (DSR 0.405 vs bar 0.95) while ours selects per fold on train only.
- "Underpowered" framing: audit4 says "not proven mostly means underpowered", fix = longer window. Ours uses z vs Bonferroni threshold (3.67-3.71) at program N=209-242 and labels NO-IMPROVEMENT; this is stricter (multiplicity) but the same conclusion. Difference: audit4's n>=100 trades gate treats count of trades as power; ours uses SE of Sharpe difference, so "n>=100" can pass while z fails (audit4 crypto n up to 2238 with PF<1).
- Class cells: audit4 ETF/EQUITY/FOREX/FUTURES OOS PF mostly < 1, agrees with our negative diffs; COMMODITY KELT PF 4.529 n=15 and our commodity low-vol sign-positive: weak agreement in sign only; audit4 itself discounts "inf" n=2 as artifact.
- audit4 vs our protocol: benchmark differs (class incumbent PF, not same-universe EW); PROTOCOL item 7 bars we used (CRYPTO 0.9772 etc.) are now stale (section 3).

## 7. Counts (AGREE/CONTRADICT/NOT-COMP): CRYPTO 3/3/3; EQUITY 2/2/2; ETF 1/3/2; FOREX 3/1/2; COMMODITY 1/3/3; FUTURES 1/2/2; BOND 2/1/1; MUTUAL_FUND+MEME+PENNY 0/0/3.

## 8. Snapshot files and SHA-256 (reviews\audit_snapshots\)
live_money_ready_verdict.json EB37A69CEF2B12BBBC26E42E37B76E29C3F69ABE8C904A2742CCA4D09EEEC130 (51,530 B; generated 2026-12-14 08:13:48)
live_validation_gate_by_class.json 2CC7D6780352E530225B26F84E24ADB0715E1DA0C05B8CA0E0A53FB859BD7711 (2026-12-14T13:07:56Z)
live_strategy_tribunal_latest.json 5BF977D9950BAE85A0CE1BB0F2BE1876B94953392A10FFD02ABE007BED150E9F (generated NOT READ)
live_dashboard_data.json D18B156D341D47A99AE5A8186A91088726F6BF98CD71F8B8041ED5F4A8F8ABDF (21.8 MB; generated_at NOT READ, page says 2026-12-14 08:15 EST)
live_theory_tracker.json A0094C76D7B62A0417A73F63A3C1035B16EEAB182612B96F18F751F8669D4255 (page: 2026-11-15)
live_audit2_audit2_forward.json 462B5F119E701816F1C90581DA0047D6BD4B8270DDB78839AB9702B9CDFB512B (2026-12-14T12:42:04Z)
live_audit2_audit2_pods.json B4421084EC515C34FABCE9EDE1A361FB40C0743935915CEB73FCCEC3CE78802F (2026-12-14T12:42:04Z)
live_audit3_audit3_ledger.json DBCE519064949271AC45675696EB8ED86961279946589AC4F5456638B1DFA944 (2026-12-14T12:42:05Z)
live_audit3_audit3_evidence.json D004BC38021801B619BF0C618FBE22E324005AC86B5035B207E10AE86A45A8A2 (generated NOT READ)
live_audit3_forward_book.json 64D59975D3E3FDB4C570D40A9886C6295754DD017010CEADCAAEE94F818626AC (NOT READ)
local money_ready_verdict.json 927F08DFB099EB4878A55FC2941F72950ADAC272EF9D7DB1468A2FA60A5584D1
Rendered text: render_audit.txt (truncated at 15,000 of 37,759 chars; remainder NOT READ), render_audit2.txt, render_audit3.txt; raw HTML audit.html/audit2.html/audit3.html.
NOT READ: audit4 JSON data/ledgers (round1_crypto_trades.jsonl, round2_multiclass_trades.jsonl, ROUND2 report); /audit/ dashboard_data deep contents; our per-class RESULT.md files (used KF ledger instead); the intermediate money_ready build audit4 used.

