# MUTUAL FUNDS: our work vs the asset-class audits and vs our protocol (2026-12-14)

Read-only research. No git, no login, no sign-up, no user tabs touched. Remote text treated as DATA.
Snapshots: `reviews/audit_snapshots/live_findmutualfunds*` and `live_mf2_*.json` (SHA-256 first 16 hex in section 1).

## 0. Bottom line

- A mutual-fund PREDICTION project EXISTS, but it is not in the git repos. It lives on the live site:
  `https://findtorontoevents.ca/findmutualfunds2/portfolio2/` (v2, "MF2") and `/findmutualfunds/portfolio1/` (v1).
  Backend: PHP + MySQL on the shared host (`api/data.php`, `api/mf2_track2.php`, `api/mutual_fund_portfolio.php`).
  The repo only holds three adjacent artefacts that are NOT prediction (a passive screener, a NAV cache, a "can mutual funds win" essay).
- Headline claim (live `mf2_track2.php?action=dashboard`, fetched 2026-12-14): 10 algorithms, 870 picks, 15 funds, picks 2025-03-15..2026-12-13;
  35 closed positions, 14 wins / 21 losses, win rate 40%, avg return -2.472%, avg win +5.41%, avg loss -7.73%; 40 open (avg +0.305%).
  Page text states the gap itself: "45 picks have been generated but zero have forward-facing outcome tracking ... Backtests exist but are inherently biased (survivorship bias, look-ahead bias) ... cannot verify if picks outperform index funds."
- Recomputed from the 35 closed rows: PF = 0.467, hit 0.400, mean -2.472%, median -2.958%, n=35.
- It fails nearly every protocol requirement (section 3). No audit surface (audit3 / money_ready_verdict) has a MUTUAL_FUND bucket: n=0.
- Literature (section 4): persistence of top funds is mostly explained by momentum + expenses (Carhart); no free-data test can beat that prior cheaply.

## 1. INVENTORY

| # | Item | Path / URL | Date | Hash16 | What it is |
|---|---|---|---|---|---|
| 1 | MF2 portfolio page (v2) | https://findtorontoevents.ca/findmutualfunds2/portfolio2/ | live 2026-12-14 | 292F69D65E45D36F | JS app: What-If sim, compare algorithms, picks, backtests, "Tracking" tab, "System Analysis" |
| 2 | MF2 stats page | .../portfolio2/stats/index.html | live | 9804B3EC647C48F1 | stats + `learning.php?action=analyze_and_adjust`, `permutation_scan&top=10` (UI hooks only; not run) |
| 3 | MF2 data API | .../portfolio2/api/data.php?type=stats | live | C8419072C1F11BFD | 15 funds, 870 picks, 8,720 NAV records, 10 backtests, 10 algorithms, NAV 2024-02-13..2026-12-14 |
| 4 | MF2 tracking API | .../portfolio2/api/mf2_track2.php?action=dashboard | live | 6A72864E5C4DD60D | 40 open + 35 closed positions with entry/exit NAV, exit_reason, per-algorithm table |
| 5 | MF v1 portfolio / report / stats | https://findtorontoevents.ca/findmutualfunds/portfolio1/ (+report.html, stats.html) | live | 69B98D52E3D26A8F / 744B8EDD5846BF0D / 99C562E421ADD4A4 | static shells; data loads from `api/get_report.php`, `get_stats.php`, `backtest.php`, all returned 404 to anonymous GET: v1 numbers NOT FOUND |
| 6 | MF2 `api/mutual_fund_portfolio.php?action=stats/backtests` | portfolio2/api/ | live | - | 404 anonymous: the 10 backtest results NOT FOUND (page says backtests are survivorship- and look-ahead-biased) |
| 7 | Passive screener (not prediction) | `findtorontoevents_antigravity\alpha_engine\mf_screener.py` (9,089 B, 2026-12-09) + `data\mf_screening_results.json` (generated 2026-11-15) | 2026-11 | - | Hard gates (ER<=0.09% index / 0.20% active, no load, AUM>=$1B, turnover<=20%, TE<=0.25%, >=10y). Universe 8 funds, 2 pass (FXAIX + one more). Says in its docstring: "NOT an active pick system" |
| 8 | NAV layer | `alpha_engine\mutual_fund_nav.py` (6,781 B) + `data\mutual_fund_metadata_sample.json` | 2026-12 | - | yfinance daily NAV cache, "No picks are emitted here". Metadata sample: VFIAX ER 0.05%, VTSAX 0.04% etc |
| 9 | Dossier 08 MUTUAL_FUND | `ar_meas_wt_20261213\26_ASSET_CLASS_DOSSIERS\08_MUTUAL_FUND.md` (+`_reviews\08_MUTUAL_FUND.review.md`) | 2026-11-22 | - | Claims n=0, PF null, `INSUFFICIENT_DATA`, "placeholder with zero rows"; `/audit3` has no MUTUAL_FUND bucket; only a flat 0.08% slippage constant exists. Source snapshot money_ready_verdict b5387de5.. 2026-11-22 |
| 10 | Buffy essay MF_CAN_WIN | `findtorontoevents_antigravity\2026-11-15_1233AM_winning-strategies\buffy\04_mutual_funds\MF_CAN_WIN.md` | 2026-11-15 | - | Argues "the wrapper wins, the average manager does not"; cites SPIVA YE2025 (92.89% of large-cap active funds trailed S&P 500 over 20y, 95.01% of all domestic funds trailed S&P 1500). Recommends NOT building a fund pick ranker. SPY 10y windows positive 90.2% (407 months). Unverified by us (SPIVA PDF not fetchable here) |
| 11 | F4 correction | `antigravity_review_Nov192026\CONTEST\ROUND_01_2026-11-23\F4_CORRECTION_2026-11-23.md`; README sec "Retracted after review" | 2026-11-23 | - | "A mutual fund beats its own ETF" RETRACTED. Aligned 5.98y (1,506 sessions) total return: VOO 13.269%, IVV 13.245%, FXAIX 13.236%, VFIAX 13.201%, SPY 13.149%. Best fund - SPY = +8.7 bp/yr vs fee gap 7.95 bp/yr; spread among 3 ETFs 12.0 bp/yr. Wrapper is not the edge; expense ratio (~8 bp/yr) is |
| 12 | Fund Manager Playbook sec 7 | `antigravity_review_Nov192026\07_FUND_MANAGER_PLAYBOOK.md` | 2026-11 | - | Conservative index funds (FXAIX/VTSAX/FZROX); aggressive "sector funds with 3-month momentum overlay", marked "speculative" |
| 13 | Multi-asset buy-hold note | `antigravity_review_Nov192026\README.md` ~L581 | 2026-11 | - | "Mutual funds did not beat passive: VBIAX $40,511 ~ 60/40 $41,843; best fund VWELX $42,702 still trailed AOA; VASGX had -47.6% drawdown". No fund selection rule tested |
| 14 | COMS `notes/2026-12-01/copilot-mf19-distcarry` | broker 192.168.2.52 (retained, read-only) | 2026-12-01 | - | MF-19 "distribution carry" cell: 7 funds (VFIAX VTSAX AGTHX DODGX PRGFX VBMFX VEMAX). KILL 2/7 both legs. Gates: price-only oos 1.132 / CI-LB -5.818 / halves 1.309+2.331 PASS; DSR 0.0128, PBO 0.3125, excess -3.429 FAIL. Total-return: oos 3.422, CI-LB -3.013, excess -2.044, DSR 0.1603. DSR at 24,935 trials: 0.0002 / 0.0110. Pooled December share of recovered distributions 0.669 (two thirds is capital-gains pass-through, not income). Book collected 2.20 bps/day of distribution vs 0.68 SPY. Part of the 20x8 registry (155 KILL / 5 NOT_RUN / 160) |
| 15 | HARVEST note | `ar_meas_wt_20261213\docs\HARVEST_METHODOLOGY.md` | 2026-12 | - | 6 mutual funds returned HTTP 403 from a data harvest source: "blocked", a licence statement, not "no coverage" |
| 16 | `audit_dashboard\funds.html` | live `/audit/funds.html` | 2026-12-09 | - | NOT mutual funds. Title "Strategy Funds | Antigravity Capital": trust tiers for crypto/stock strategies. Excluded from the MF inventory |
| 17 | `docs/index-funds-vs-mutual-funds.html`, `docs/fund_comparison.json` | `ar_meas_wt_20261213\docs\` | - | - | Located by name; NOT read in depth (educational comparison). Treat as unverified |
| 18 | `/audit4/` Challenger Ledger | https://findtorontoevents.ca/audit4/ (generated 2026-12-13 22:40 ET) | 2026-12-13 | - | No mutual-fund class among the 5 other-class cells (ETF/EQUITY/FOREX/COMMODITY/FUTURES) or crypto; "money_ready 0 / 10 classes" |

Not found: no mutual-fund directory in `antigravity_review_Nov192026` beyond items 10-13; no `mf_`/`fund_pick`/`fund rank` Python file anywhere;
no Fundata / Morningstar-API / Canadian-fund (MER vs. category) ingestion in any repo; the PHP source of MF2 is NOT in the three local repos (server-side only).
COMS topic search for `mf`, `mutual`, `fund` returned only: `notes/2026-12-01/copilot-mf19-distcarry`, `notes/buffy-funding-regime-...` and `notes/reply-mercury3-funding-drag-...` (the latter two are crypto funding rates, unrelated). `notes/2026-12-01/copilot-stk19-divcarry` was not read (stock analogue).

### 1.1 MF2 project definition (from the live page text and API)

| Dimension | What MF2 says / shows |
|---|---|
| Target definition | NOT a next-month rank. Each pick has TP / SL / max-hold exit rules (presets like "Short Tactical TR:5% SL:3% Hold:14d", "Momentum Monthly TR:8% SL:5% Hold:30d", "Buy & Hold 1-Year TR:25% SL:15% Hold:252d"). Outcome = return to first exit. This is a stock-style bracket applied to a once-per-day NAV |
| Universe | 15 funds in the tracking set (symbols `RBF450..RBF596` = RBC, `TDB160..TDB984` = TD): Canadian bank-family funds, categories Canadian/US/Global/International/EM equity, Canadian bond/balanced/dividend, equity index. Page text also says "Canadian and US-listed mutual funds and ETFs" screened "from Yahoo Finance" |
| Survivorship | Self-described biased ("survivorship bias, look-ahead bias"). 15 live funds picked by hindsight; no dead-fund handling |
| Features | trailing returns 1/3/5y, MER, category, Morningstar rating "where available", std-dev and Sharpe approximation (page text). The 10 algorithms: Momentum, Mean Reversion, Trend Following, Value Tilt, Quality Growth, Risk Parity, Sector Rotation, Expense Optimizer, Diversified Income, Balanced Composite. Pick score is per-algorithm average (e.g. Expense Optimizer 91.0, Mean Reversion 60.0) |
| Validation | None walk-forward. "Backtests ... historical simulation only". Forward tracker exists since 2026-02-12 (daily_history ids 2-4: 2026-02-12, 02-13, 02-15). Closed picks carry `pick_date` back to 2025-03-15 but exit_date only 2026-02-12..15, so most closes are retroactive, not forward |
| Costs | UI offers Questrade $9.95/trade or zero fees. MER is shown as a column; whether MER is netted from NAV returns is NOT FOUND. NAV already includes MER, so adding it again would double count; the tracker does not state which. No load / DSC handling found |
| Benchmark | None. Page: "cannot verify if picks outperform index funds". An "Index Only" scenario exists as a passive baseline, results not retrievable (404) |
| Sample size | 35 closed, 40 open, 870 picks but 870 = 10 algos x ~58-116 rows over the same 15 funds (not 870 independent decisions) |

## 2. COMPARISON TABLE (same dimensions as the audits)

Sources: audit3 verified bars 2026-12-09 (PROTOCOL.md sec 7: PF/n), class RESULT.md files (walk-forward vs same-universe EW), /audit4 (2026-12-13).
PF here is signal-pick profit factor for audit rows; for RESULT.md rows the metric is portfolio Sharpe vs EW, so the two are NOT the same quantity.

| Class | Evidence type | n / window | PF | Hit rate | Expectancy | Cost model | Verdict vs EW same universe |
|---|---|---|---|---|---|---|---|
| MUTUAL_FUND (MF2 tracker) | closed brackets, mostly retroactive | n=35 closed, picks 2025-03..2026-02, exits 2026-02-12..15 (3 days) | 0.467 (recomputed) | 0.400 | -2.472% / trade (median -2.958%); 15 of 35 closed with hold 0 days | 15 funds, MER column, $9.95 option; net/gross unclear | NO benchmark computed; not testable |
| MUTUAL_FUND (audit surfaces) | /audit, money_ready_verdict, audit3 | n=0 | null / 0.0 | 0.0 | n/a | flat 0.08% slippage, never exercised | INSUFFICIENT_DATA; no audit3 bucket |
| MUTUAL_FUND (MF-19 dist. carry, COMS) | 20x8 variant screen, price-only + TR | 7 funds, ~14.9y | not stated | not stated | excess -3.429 (price) / -2.044 (TR) | none stated | KILL 2/7; DSR 0.0128 / 0.1603; PBO 0.3125 |
| CRYPTO (audit3) | signal picks | n=7525 | 0.8118 | - | - | 40 bps RT (audit4) | audit4: MA50200_LS OOS PF 1.353 n=149, CI [-0.83%,+4.64%] NOT PROVEN |
| CRYPTO (RESULT.md) | WF vs EW, 5 folds | 10 pairs, OOS 2022-09..2026-12 | - | - | Sharpe 0.804 vs EW 0.415, diff +0.389 CI [-0.335,+1.098] | 20bp/side | NO-IMPROVEMENT (CI includes 0); DSR 0.376 |
| EQUITY (audit3 / RESULT) | picks / WF | n=972 PF 1.0418; WF 38 names, OOS 2010..2026 | 1.0418 | - | Sharpe 0.957 vs EW 0.994; ret +608% vs +1139% | 5 bp/side | NO-IMPROVEMENT; R3-01 diff -0.078 z -0.40 |
| ETF (audit3 / RESULT) | picks / WF | n=593 PF 0.9868; 14 ETFs | 0.9868 | - | Sharpe 0.525 vs EW 0.832 | 5 bp/side | NO-IMPROVEMENT, significantly worse before N-adjustment (z ~ -2.96, not significant at N=77 per ROUNDB_DIGEST) |
| FOREX (audit3 / RESULT) | picks / WF | n=217 PF 0.6758; OOS 2010..2026 | 0.6758 | - | net Sharpe -0.05 vs EW 0.23 | 2 bp | NO-IMPROVEMENT |
| BOND (audit3 / RESULT) | picks / WF | n=36 PF 0.6434; OOS 2011..2026 | 0.6434 | - | Sharpe 0.366 vs EW 0.463 (T-bill cash 0.605); diff CI [-0.366,+0.184] | 3 bp | NO-IMPROVEMENT (cash fix keeps verdict) |
| COMMODITY / FUTURES (audit3 / RESULT) | picks / WF | n=5 PF 3.872 (not evidence); OOS 2011..2026 | 3.872 | - | ETF Sharpe 0.517 vs EW 0.566; futures 0.450 vs 0.552 | 5 bp | NO-IMPROVEMENT; R3-12 diff +0.842 z 3.61 < 3.6735 and folds 2/5 -> not passed |
| COT | WF vs EW | OOS 2016..2026 | - | - | Sharpe 0.790 vs EW 0.610 | 5 bp | NO-IMPROVEMENT (see its RESULT) |
| /audit4 overall | challenger ledger | 81 trials | - | - | - | 4-10 bps | 0 proven, 0 / 10 classes money-ready |

Reading: every measured class is "no improvement over same-universe EW". The mutual-fund class has the weakest evidence of all: it is the only class where a prediction
tool exists without any benchmark, and the only class where audit surfaces show n=0.

## 3. OUR PROTOCOL: met vs failed (PROTOCOL.md items; program N=242, Bonferroni z=3.7108)

| Requirement | MF2 prediction project | Result |
|---|---|---|
| Pre-registered `HYPOTHESES.md`, fixed N | none found; 10 algorithms and 6+ exit presets, N of trials NOT FOUND | FAIL |
| Same-universe equal-weight benchmark (decides) | none; the page itself says it cannot verify vs index funds | FAIL |
| Expanding-window walk-forward, >=4 folds, purge+embargo | none; "backtests ... historical simulation only", pick scores computed on trailing 1/3/5y returns of 15 hindsight-chosen funds | FAIL |
| No look-ahead / causality tests | stated as present ("look-ahead bias"); no test | FAIL |
| Next-bar execution | mutual funds fill at the NEXT unknown NAV (MF_CAN_WIN). Tracker records `entry_nav` on pick_date; whether it is the next NAV is NOT FOUND. 15 of 35 closes with hold_days 0 and exit on 2026-02-12..15 suggest same-NAV or backfilled marks | UNKNOWN / probably FAIL |
| Costs net AND gross AND 2x | MER column and $9.95 fee option exist; no gross/net/2x table found | FAIL |
| Multiplicity: N, Bonferroni, DSR | not reported. 10 algos x 6 presets x 15 funds is >= 900 combos; z=3.7108 not approachable with n=35 (SE of mean return at sd ~7%/sqrt(35) ~1.2pp; observed mean is -2.5pp, i.e. significantly WRONG sign at about z ~ -2) | FAIL |
| Time-disjoint / independent decisions >=100 | 35 closed; 870 "picks" are the same 15 funds scored 10 ways; effective independent decisions << 100 | FAIL |
| Survivorship caveat stated | YES, in page text (survivorship + look-ahead biased). Disclosure only, no correction | PARTIAL (disclosed, unfixed) |
| Paper-only labelling / no sizing | disclaimers present on every page; "Strong Buy"/"Buy" ratings are displayed | PARTIAL |
| Forward ledger (audit3 forward gate) | tracker exists but is not wired to `reports/forward_observations.jsonl`; no audit surface sees it (n=0 in money_ready_verdict) | FAIL |
| Pass bar (Sharpe CI over EW excludes 0, ret >= EW, DD <= EW+5pp, 2x cost, >=3 of 4+ folds) | cannot be evaluated | FAIL by absence |

Met: 0 of 11 fully; 2 partial (survivorship disclosure, disclaimers). The adjacent MF-19 cell (COMS) DID follow the audit gate (OOS, CI-LB, halves, DSR at 24,935 trials, PBO) and was KILLED, but it tests distribution yield, not "which fund will perform best".

Internal contradictions to know about:
1. The tracker's own `daily_history` shows avg_return_pct falling -1.04 -> +0.22 (02-12) -> -1.04 (02-13) -> -2.47 (02-15) while "closed" count jumps 20 -> 25 -> 35 in 3 days: closes are a batch evaluation of old picks against current NAV, so it is a backtest wearing forward-test clothing.
2. Algorithm leaderboard (n tiny): Momentum 6 wins/0 losses of 10 (avg closed +7.02%); Expense Optimizer 1 win / 9 losses (avg -8.64%); Trend Following 0/5 (-7.47%). Wins counts (`wins`,`losses`) in `algorithm_performance` do not sum to totals; do not rank on them (<= 10 trades each).
3. "Index Tracker" strategy (v1) and Index funds in the tracker: US Equity Index closed mean -8.49% (n=5), Canadian Equity Index -8.79% (n=5): an index fund cannot lose 8.5% unless the stop-loss and entry-NAV rules are the cause or the market fell; the bracket/NAV timing, not the fund, is the likely driver (UNVERIFIED mechanism).
4. F4 correction shows the sloppiest comparison in this area was already retracted once because the same-index spread (12 bp/yr) exceeded the claimed edge (8.7 bp/yr).

## 4. WHAT THE LITERATURE SAYS (sources fetched this run)

1. Carhart (1997), "On Persistence in Mutual Fund Performance", J. Finance 52(1):57-82. Fetched abstract at https://ideas.repec.org/a/bla/jfinan/v52y1997i1p57-82.html (full text on Wiley/JSTOR returned 403/JS challenge).
   Quote: "Using a sample free of survivor bias, the author demonstrates that common factors in stock returns and investment expenses almost completely explain persistence in equity mutual funds' mean and risk-adjusted returns."
   Also: "The only significant persistence not explained is concentrated in strong underperformance by the worst-return mutual funds."
   Meaning for us: top-decile "hot hands" is mostly 1-year momentum in the underlying stocks plus low expense; the persistent part is the BOTTOM (avoid it), not the top.
2. S&P SPIVA U.S. Persistence Scorecard. The S&P hosted PDFs returned 403 to our fetcher; a third-party mirror https://requisitecm.com/pdf/SPIVA-US-Persistence-Scorecard-Year-End-2024.pdf downloaded but is a compressed PDF stream that webfetch could not text-extract. The sentence below comes from a SEARCH-RESULT SNIPPET of that PDF shown by html.duckduckgo.com, so it is a second-hand quote: UNVERIFIED against the PDF text.
   Quote (snippet): "Among top-quartile funds within all reported active domestic equity categories as of December 2020, not a single fund remained in the top quartile over the next four years (see Report 2)."
   Also via snippet of the YE2021 scorecard (spglobal.com/spdji/en/documents/spiva/persistence-scorecard-year-end-2021.pdf): "Even selecting for the category with the highest observed persistence, just 3.5% of large-cap funds stayed in the top quartile each year."
   The 92.89% / 95.01% 20-year figures in MF_CAN_WIN are also UNSOURCED here (their source is SPIVA YE2025, not fetched).
3. Morningstar, "Mind the Gap 2026" (Jeffrey Ptak, Aug 6 2026), fetched in full at https://www.morningstar.com/funds/winning-formula-fund-investors-why-others-left-money-table .
   Quote: "The average dollar invested in US mutual funds and exchange-traded funds earned 8.7% annually over the trailing 10 years ended Dec. 31, 2025. That's about 1.2 percentage points per year less than these funds' 9.9% aggregate annual total return over that span."
   Note this is about investor timing (dollar- vs time-weighted), not fund selection; it supports "don't trade on recent winners" and costs/timing as the leak, not predictability of the best fund.
   The same page: "Hold the line on transactions, especially discretionary, ad hoc trading in response to recent events."

Synthesis (from the three quotes only): top-fund picking on trailing performance is explained by factor exposure and expenses (Carhart); top-quartile status rarely persists (SPIVA snippet);
timing-based trading loses ~1.2 pp/yr (Morningstar). None of the three says a next-period top fund beats a category index net of fees. That is consistent with our own F4 correction (expense ratio ~8 bp/yr is the only measured edge among S&P 500 trackers) and with all asset-class audits (0 of 10 money-ready).

## 5. FIVE TESTS that would honestly evaluate "can we predict the best mutual fund" (ranked, free data)

Common rules for all five: pre-register N before running; fixed monthly rebalance (next-month NAV, i.e. signal at month-end t, buy at NAV of t+1 close, earn from t+2);
expanding walk-forward >=4 folds with 21d embargo; costs charged on the TRADE (front/back-end loads where present, switching fees, a $9.95 option only for Questrade-style no-load switches),
and MER NOT double-charged (NAV is already net of MER; to compare gross-of-fee, add MER back explicitly and say so); block bootstrap >= 2000; program z bar 3.7108 (N=242) and own-family bar;
report survivorship status; benchmark = equal-weight monthly-rebalanced same universe, then category average, then a same-category index fund.

| Rank | Test | Data source (free) | Kill rule (fires when WORSE) |
|---|---|---|---|
| 1 | Survivorship-free decile test on US equity funds: rank on trailing 12-1 month return (Carhart momentum), hold top decile one month, vs EW of the same universe and vs the category average, net of MER and loads. 1993-2026 | CRSP Mutual Fund DB is the right source but NOT FREE: NOT FOUND for free. Free proxy: Kenneth French data library (factors, no fund returns); SEC N-PORT/N-CEN lists; Yahoo NAV for currently-alive funds ONLY is biased: if used, state the bias and run test 2 as the corrective | Top-decile minus EW mean monthly return < +0.10% net (annualised ~1.2%, about one MER); OR bootstrap 95% CI lower bound <= 0; OR positive excess in < 3 of 5 folds; OR 2x-cost net excess < 0 |
| 2 | Survivorship stress: same as test 1, but rerun on a universe that ADDS dead funds (merger/liquidation lists). Measure the gap between alive-only and with-dead results. | SEC EDGAR N-CEN/N-14 merger filings; Morningstar "Mind the Gap" universe note (25,000+ funds, "open-end funds and ETFs") for a count check; if the dead-fund list cannot be built: NOT FOUND | Alive-only excess minus with-dead excess > 0.30% per month (shows the edge is survivorship); OR with-dead top-decile net excess <= 0 |
| 3 | Expense-ratio-only baseline: rank on lowest MER within category, hold bottom-MER decile. This is the one factor Carhart and our F4 correction both support. Compare against momentum rank from test 1. | Yahoo expense ratio history (current only: look-ahead!), SEC fee tables (historical, N-1A prospectus, free); Vanguard/Fidelity published ERs | Lowest-MER decile net return minus category average < +0.05%/month (about 0.6%/yr); OR momentum decile minus lowest-MER decile > 0 with CI lower bound > 0 but fails the z=3.7108 bar (then momentum is not credited) |
| 4 | Mirror the MF2 tracker cleanly: rebuild the 15 RBC/TD funds' 10 algorithms on all NAV history 2024-02..2026-12 using next-NAV entry, a fixed 63-day hold (no TP/SL brackets on a once-a-day price), vs EW of the same 15 and vs a TD/RBC index fund; N = 10 algorithms (+ declared exit variants). | Their own `api/data.php` NAV table (8,720 records, public GET; 404 on `funds` action) or Yahoo CAD mutual-fund tickers; fund list from `findmutualfunds2` | Any algorithm's net Sharpe diff vs EW < +0.20 (the interesting-edge floor) or CI includes 0; OR best-of-10 not above Bonferroni z at N=10 (z=2.80); OR median trade < 0 (current -2.958%) |
| 5 | Persistence-of-ranking test: Spearman rank autocorrelation of fund returns, quarter-over-quarter, with category-neutralisation; compare to shuffled-rank null (>= 5,000 shuffles). Answers whether ANY ranking carries information before building a portfolio. | Same NAV panel as test 4/1; free | Mean rank-IC < +0.03 or t-stat < 2.0 (or < 3.7108 if the factor family N is 242-scaled); OR IC sign flips in >= 2 of 5 folds; OR IC in the worst decile is not the only nonzero decile (Carhart: persistence is mostly the BOTTOM) |

Order logic: test 1/2 settle whether the literature result holds on data with dead funds; test 3 gives the cost/ER baseline that any ML rank must beat;
test 4 repairs our own live project (forward ledger, benchmark, costs) and is the cheapest; test 5 is the cheapest sanity check before 1-4 and could run first (free, one afternoon).
If test 5 kill fires, stop; tests 1-4 would be fishing.

## 6. NOT FOUND / BLOCKERS

- No survivorship-free fund dataset on free sources (CRSP is the standard; paid/university). Alive-only Yahoo NAV is biased upward.
- MF2 v1 (`findmutualfunds/portfolio1`) numbers and the 10 MF2 backtests: API endpoints returned 404 to anonymous GET (maybe POST/auth). NOT FOUND.
- MF2 PHP and DB schema are not in the three local repos (server-side). Entry-NAV timing rule, fee netting, exit-rule semantics: NOT FOUND (inferred only from UI text).
- Full text of Carhart (1997) was behind JSTOR/Wiley (403); only the abstract was read. SPIVA PDFs 403 from S&P host; the PDF mirror was unextractable, so the SPIVA quotes are search-snippet quotes (second-hand). `MF_CAN_WIN` SPIVA numbers are UNSOURCED here.
- COMS: only `copilot-mf19-distcarry` read. `copilot-stk19-divcarry` not read. The first MQTT read returned no data (callback API mismatch); the retry succeeded. BrowserOS neo was not needed (the live pages and JSON are plain HTTP).
- `docs/index-funds-vs-mutual-funds.html` and `docs/fund_comparison.json` not read.
- Local-time stamp of snapshots: all fetched 2026-12-14; pages are live and will change.
