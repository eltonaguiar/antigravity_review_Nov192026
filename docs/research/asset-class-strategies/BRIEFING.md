# BRIEFING: best / worst strategies, methods and gates per asset class (for outside critique)

Built 2026-12-13 from local files only (read-only). Paper only; no orders; no secrets.
Abbrev: PF = profit factor, WR = win rate, n = trades, net = after per-class round-trip cost, EW = equal-weight buy-and-hold of the same universe,
OOS = out-of-sample, WF = walk-forward, DSR = deflated Sharpe probability, PBO = prob. of backtest overfitting, CI = 95% CI unless stated.
Source tags: [A3] audit3_ledger.json (gen 2026-12-09T12:40Z); [MR] money_ready_verdict.json (gen 2026-12-09T13:24Z);
[GATE] tools/copy_trading_validation_gate.py; [MRPY] alpha_engine/money_ready_verdict.py; [DOS] 26_ASSET_CLASS_DOSSIERS/<file> (snapshot 2026-11-22, OLDER);
[PROT] asset-class-strategies/PROTOCOL.md; [R-<class>] asset-class-strategies/<class>/RESULT.md; [WF] docs/MEASURABLE_IMPROVEMENT_WALKFORWARD_RESULTS_2026-12-13.md.
All files under C:\Users\zerou\ar_meas_wt_20261213 except [A3],[MR],[GATE],[MRPY] (C:\Users\zerou\findtorontoevents_antigravity).

---------------------------------------------------------------------------
## (A) CONSTRAINTS-ONLY SUMMARY (BLIND PROMPT BODY - contains NO measured results)

1. Goal: find, per asset class, a trading rule that beats a same-universe equal-weight buy-and-hold after costs, out of sample. Research and paper trading only; no live orders, no leverage, no shorting unless stated.
2. Classes: CRYPTO, EQUITY, ETF, FOREX, BOND, COMMODITY, FUTURES. Data: public no-key sources only (Binance klines, Yahoo chart, FRED); daily bars unless stated.
3. Costs charged per side: CRYPTO 10 bp taker + 10 bp slippage; EQUITY/ETF 5 bp; FOREX 2 bp; COMMODITY/FUTURES 5 bp; BOND ETF 3 bp. Report net, gross and 2x cost. [PROT]
4. Validation: expanding-window walk-forward, >=4 folds, purge+embargo >= holding period; parameters/variant chosen on train folds only; next-bar execution; every feature unit-tested for causality (truncate and recompute).
5. Pre-registration: list every variant (trial count N) and the pass bar BEFORE running; adding variants increments N; best-of-N chosen on test data is not a result.
6. Benchmark that decides: EW buy-and-hold of the SAME universe and window (single index reported only as a side number).
7. Pass bar (all): net Sharpe above EW with paired block-bootstrap (>=2000 resamples) 95% CI excluding 0; net return >= EW; max drawdown <= EW + 5pp; survives 2x cost; positive excess in >=3 of >=4 folds; >=100 independent decisions.
8. Promotion gate on closed-trade ledgers: min trades 100, min PF 1.30, DSR >= 0.95, PBO <= 0.20, max drawdown 0.35, annualised Sharpe >= 1.0, bootstrap ruin probability <= 0.05; multiplicity counted with the true trial count.
9. Universe caveat to state, not fix: fixed liquid ticker/ETF lists (survivorship), no point-in-time membership rebuild.
10. Forbidden: look-ahead, selection on test data, quoting a PF without n + cost basis + resolution mode, calling a backtest "proven" (strongest label from backtest = CANDIDATE).

---------------------------------------------------------------------------
## (B) PER-CLASS SECTIONS

Common to all classes ([A3] conventions): win = net pnl_pct > 0 after per-class round-trip slippage; edge test = one-sided net-expectancy bootstrap
(2000 resamples, seed 42); verdict tiers by n: n<30 INSUFFICIENT_N, candidate_min_n 30, proven_min_n 100.
PROVEN_T2 rule (quoted, [A3] conventions.promotion_rule): "n>=100, net CI lower bound >= max(0.05%/trade, 50% of the cell's mean round-trip cost),
stable halves, no symbol > 60%, source share <= 90%, BH q <= 0.1, DSR >= 0.95, selection alpha CI lower bound > 0 (G8)". G9: net CI lower bound at 2x slippage must stay > 0.
[A3] summary: n_rows 9348; 334 cells total, 65 tested; 0 PROVEN, 0 CANDIDATE, 56 WEAK, 9 KILL, 269 INSUFFICIENT_N; n_confirmatory_cells 0 (all 334 are "discovery" namespace).
Cell tables below use only cells with n>=30, ranked by net expectancy %. Every "best" cell below has a net CI that includes 0 (verdict WEAK, not an edge).
Columns: strategy | side | n | PF | WR% | net exp % per trade | net CI % | verdict. All [A3] cells[].

### B1. CRYPTO
Class aggregate [A3] classes: n 7525, PF 0.8118 (net, 9.94 bp), WR 39.57%, net exp -0.3814%, CI [-0.6578,-0.1144], DSR 0.0, verdict KILL;
selection alpha -0.2566% CI [-0.5709,+0.0632] on 1602 rows; beta_dominant true; stress_2x_ok false.
Intrabar ("honest first-touch") [MR]: n 3952, WR 0.3593, PF 0.9772. Daily/policy-clean [MR]: n 24098, WR 0.3962, PF 0.2701, expectancy -0.052194, mdd 1.0009.
226 cells total; 22 with n>=30.

| Rank | Strategy | Side | n | PF | WR% | Net exp % | Net CI % | Verdict |
|---|---|---|---|---|---|---|---|---|
| BEST1 | btc-4h-rsi-macd-scout | LONG | 43 | 1.3865 | 48.8 | +0.878 | [-1.492,+3.4966] | WEAK |
| BEST2 | momentum_breakout | LONG | 129 | 1.1793 | 48.1 | +0.628 | [-2.1516,+3.2302] | WEAK |
| BEST3 | vwap_deviation_reversion_eth_v1 | SHORT | 37 | 1.811 | 54.0 | +0.285 | [-0.0971,+0.613] | WEAK |
| WORST1 | crypto_winners | LONG | 50 | 0.1496 | 26.0 | -2.672 | [-4.5781,-1.1374] | KILL |
| WORST2 | crypto-funding-confluence | LONG | 44 | 0.3507 | 36.4 | -2.150 | [-3.8585,-0.2916] | KILL |
| WORST3 | MomentumEMA | LONG | 73 | 0.0 | 0.0 | -2.100 | [-2.0997,-2.0997] | KILL |

Note: MomentumEMA CI is degenerate (every trade lost the same amount: looks like a stop-out artifact, not a strategy measurement).
Methodology now: signal "picks" from many generators (scouts, mutation families) resolved to closed trades; ledger scores net of flat per-class cost.
Gate thresholds: [MR] CRYPTO gates failed: pf_ok false, wr_ok false, dsr_ok false (dsr 0.0, nb_trials 14), mdd_ok false, expectancy_ok false, bootstrap_ci_ok false (CI [-0.048027,-0.042523]), wf_oos_ok false; passed: n_ok, pbo_ok (pbo 0.0 over 87 strategies), fdr_ok. Verdict NOT_READY.
Forward board [WF] (validation_gate_by_class.json 2026-12-09T13:18:47Z): CRYPTO 461 rows -> reject; H-119 n=439, DSR 0.5905 < 0.95, maxDD 0.5226 > 0.35, Sharpe 0.5221 < 1.0.
Known failure modes: [DOS 01_CRYPTO] three PFs published (0.26/0.79/0.92 family) = different cohorts; selection alpha measured on only 24.2% of class rows (snapshot 11-22); top_source_share 0.9983 in [MR] (source concentration capped); mirror duplicates; 59% of closed picks scored.
Round-1 result: see Section B8 (CRYPTO row). NOT TRIED: 4h/1h bars on a trend-filter portfolio, funding-rate carry PnL (UNVERIFIED in [DOS 01_CRYPTO]), order-book/funding features, maker-fill model, delisted coins.

### B2. EQUITY
Class aggregate [A3]: n 972, PF 1.0418, WR 44.65%, net exp +0.0886%, CI [-0.5071,+0.6779], DSR 0.004, verdict WEAK. Intrabar [MR]: n 422, WR 0.5806, PF 1.1507; policy-clean n 286, PF 0.5864, WR 0.2692.
Note [MR] EQUITY expectancy_ok true but bootstrap_ci_lower -0.00936, upper -0.003127 (CI entirely below 0) - two expectancy surfaces disagree in sign.
49 cells; 16 with n>=30.

| Rank | Strategy | Side | n | PF | WR% | Net exp % | Net CI % | Verdict |
|---|---|---|---|---|---|---|---|---|
| BEST1 | donchian-stock-breakout | LONG | 46 | 1.687 | 56.5 | +1.854 | [-0.572,+4.2579] | WEAK |
| BEST2 | Breakout Momentum | LONG | 38 | 2.0395 | 65.8 | +1.308 | [-0.3803,+3.0208] | WEAK |
| BEST3 | vol-contraction-scout | LONG | 64 | 1.321 | 45.3 | +0.674 | [-0.7434,+1.9821] | WEAK |
| WORST1 | rsi-divergence-scout | LONG | 39 | 0.5309 | 38.5 | -1.365 | [-3.7115,+0.5725] | WEAK |
| WORST2 | stoch-rsi-scout | LONG | 46 | 0.5747 | 45.6 | -0.946 | [-2.0776,+0.1303] | WEAK |
| WORST3 | price-accel-scout | LONG | 44 | 0.7382 | 34.1 | -0.680 | [-2.5554,+1.4575] | WEAK |

Methodology now: breakout/pattern scouts on a hand-chosen ticker list. Gate: [MR] pf_ok/wr_ok/dsr_ok/mdd_ok false (mdd 1.0, dsr 0.0); WR floor for EQUITY 0.52 [MRPY CLASS_WR_FLOORS].
Failure modes: [DOS 02_EQUITY] split halves disagree (first +0.7663, second -0.5546 at 11-22 snapshot); required_n 22569 vs n 956; zero forward rows for non-CRYPTO; [PROOF_METHODOLOGY] survivorship "fatal" for equity.
Round-1: Section B8. NOT TRIED: survivorship-free/point-in-time universe, PEAD with point-in-time SUE (earlier tools killed: eq1_pead_backtest verdict FAIL, IS Sharpe -0.02 per PROOF_METHODOLOGY.md), sector-neutral benchmark, 40bp+ cost, 60-90d holds.

### B3. ETF
Class aggregate [A3]: n 593, PF 0.9868, WR 43.51%, net exp -0.0155%, CI [-0.4308,+0.4174], DSR 0.0006, verdict WEAK. Intrabar [MR]: n 75, WR 0.0667, PF 0.0796; [MR] policy-clean n 37 PF 1.4269; verdict INSUFFICIENT_DATA.
33 cells; 6 with n>=30.

| Rank | Strategy | Side | n | PF | WR% | Net exp % | Net CI % | Verdict |
|---|---|---|---|---|---|---|---|---|
| BEST1 | rs-breakout-scout | LONG | 85 | 1.6548 | 56.5 | +0.623 | [-0.0884,+1.3525] | WEAK |
| BEST2 | adx-trend-scout | LONG | 46 | 1.4389 | 52.2 | +0.269 | [-0.3116,+0.791] | WEAK |
| BEST3 | rsi-divergence-scout | LONG | 53 | 1.0475 | 41.5 | +0.076 | [-0.7662,+0.8715] | WEAK |
| WORST1 | quality-minus-junk | LONG | 42 | 0.7997 | 33.3 | -0.231 | [-0.9007,+0.3954] | WEAK |
| WORST2 | intermarket-flow-scout | LONG | 107 | 0.9686 | 45.8 | -0.037 | [-0.6694,+0.6024] | WEAK |
| WORST3 | momentum-factor | LONG | 34 | 0.9906 | 47.1 | -0.010 | [-0.7145,+0.7234] | WEAK |

(Only 6 cells exist at n>=30; "worst" cells are near zero, not harmful.)
Gate: [MR] n_ok false (n 37 < 100). Failure modes: [DOS 03_ETF] cost 0.0511% vs gross 0.0449% = cost eats 114% of gross; [MR] ETF intrabar PF 0.0796 vs daily-style PF 1.4269 (the 11-22 dossier quotes 1.8752 vs 0.0187, "100.28x"): daily-bar resolution inflates ETF.
Round-1: Section B8. NOT TRIED: measured (fill-based) ETF slippage, factor/sector rotation beyond the 14 pre-registered variants, NAV-premium mean reversion, expense/tracking-error accounting.

### B4. FOREX
Class aggregate [A3]: n 217, PF 0.6758, WR 34.56%, net exp -0.1025%, CI [-0.2284,+0.0146], DSR 0.0, verdict WEAK. Intrabar [MR]: n 702, WR 0.3034, PF 0.6231; [MR] policy-clean n 401, PF 0.5378; FOREX "NOT_READY".
14 cells; ONLY 2 with n>=30 (so "3 best / 3 worst" is not possible).

| Rank | Strategy | Side | n | PF | WR% | Net exp % | Net CI % | Verdict |
|---|---|---|---|---|---|---|---|---|
| BEST1 (of 2) | london-breakout-scout | LONG | 64 | 0.6741 | 39.1 | -0.084 | [-0.1744,+0.0072] | WEAK |
| WORST1 (of 2) | Breakout Momentum | LONG | 37 | 0.3959 | 40.5 | -0.457 | [-0.8576,-0.0232] | KILL |

No FOREX cell with n>=30 has positive net expectancy. Gate: [MR] n_ok true (n 401) but pf_ok/wr_ok/dsr_ok/mdd_ok false (mdd 0.8178), bootstrap CI [-0.00719,-0.000105].
Failure modes: [DOS 04_FOREX] flat cost 0.02% is lowest of any class and UNMEASURED; fx_prices coverage end date unchecked; DB population 8014 vs ledger 264 (cohort question); [PROOF_METHODOLOGY] effective sample small (few pairs; USDJPY 35-40% of one cell).
Round-1: Section B8. NOT TRIED: carry/swap accrual (spot-only in round 1), PPP value, rate-differential data, session-aware execution, real quotes (FRED noon-NY fixes only).

### B5. BOND
[A3] class aggregate: n 36, PF 0.6434, WR 38.89%, net exp -0.178%, CI [-0.3602,+0.0101], DSR 0.0, verdict WEAK. 10 cells, NONE with n>=30 -> NO usable per-cell data.
[MR] BOND: intrabar n 43, WR 0.0698, PF 0.2925; policy-clean n 0; INSUFFICIENT_DATA; n_ok false.
Failure modes: [DOS 06_BOND] 11-22 snapshot: TLT 100% of symbol sample; daily WR 100% on n=2 vs intrabar WR 7.69% on n=26 (92.3pp inflation); class policy_frozen true (operator block).
Round-1: Section B8. NOT TRIED: carry/curve/roll-down, credit-spread regime with real spread series, cash yield on de-risked legs (cash earned 0 in round 1), duration-matched benchmark.

### B6. COMMODITY
[A3] class aggregate: n 5, PF 3.872, WR 60%, net exp +1.4501%, CI [-0.0602,+3.2012], verdict INSUFFICIENT_N (n=5: noise). 2 cells, NONE with n>=30 -> NO usable per-cell data.
[MR] COMMODITY: intrabar n 251, WR 0.3984, PF 1.0498; policy-clean n 14, PF 0.2101; mdd 0.2194 (passes the class MDD ceiling 0.55); verdict NOT_READY.
Failure modes: [DOS 05_COMMODITY] COT publication-lag look-ahead (H-101) contaminates earlier results; flat cost 0.15% likely optimistic; 64 picks denylisted; 11-22 ledger n 50 PF 0.1505 KILL (snapshot disagrees with 12-09).
Round-1 (ETF + continuous futures): Section B8. NOT TRIED: contract-specific roll-adjusted series, carry/term-structure (roll yield), point-in-time COT, seasonality, commissions at contract level.

### B7. FUTURES
[A3] 12-09 classes list has NO FUTURES row and no FUTURES cells -> NO usable per-cell data. [MR] FUTURES: intrabar n 100, WR 0.41, PF 1.2623; policy-clean n 13, PF 1.0093, DSR 0.2569; mdd 0.1378; verdict NOT_READY (drift: was INSUFFICIENT_DATA on 12-08).
[DOS 07_FUTURES] 11-22 ledger n 4, PF 1.8719 (noise); `class_cost_pct` lacked FUTURES key so 0.15 COMMODITY constant was used though slippage table says 0.1 (EDGE_HUNT_PLAN E0.3); labels contaminated (futures_momentum filed under COMMODITY).
Round-1: Section B8 (11 Yahoo =F series). NOT TRIED: roll-adjusted (back-adjusted) series, carry/basis, margin-aware sizing, intraday index futures.

### B8. ROUND-1 RESULTS (all pre-registered, walk-forward, costs charged, decision benchmark = same-universe EW)
Protocol [PROT]: pass bar = Sharpe-diff CI excludes 0 AND return >= EW AND maxDD <= EW+5pp AND survives 2x cost AND >=3 positive folds AND >=100 decisions.

| Class | Universe | Window (OOS) | N variants | OOS net Sharpe | EW Sharpe | Sharpe diff 95% CI (block bootstrap) | Folds positive | Verdict |
|---|---|---|---|---|---|---|---|---|
| CRYPTO | 10 Binance USDT pairs, daily | data 2020-09-01..2026-12-12; OOS 2022-09-01..2026-12-12 (1564d, 5 folds) | 24 | 0.804 (20bp/side); 0.722 at 40bp | 0.415 | +0.389 [-0.335,+1.098]; 2x: +0.307 [-0.419,+1.020] | 4/5 (1x); 3/5 (2x) | NO-IMPROVEMENT (CI includes 0; DSR 0.376) |
| EQUITY | 38 mega-cap tickers, monthly | test 2010-01-04..2026-12-11, 5 folds | 14 | 0.957 | 0.994 | -0.037 [-0.34,+0.29] | 0/5 | NO-IMPROVEMENT |
| ETF | 14 ETFs, monthly | same window | 14 (shared) | 0.525 | 0.832 | -0.307 [-0.50,-0.10] | 0/5 | NO-IMPROVEMENT (significantly worse than EW) |
| BOND | 10 bond ETFs (SHY IEF TLT AGG LQD HYG TIP MUB EMB BND) | common 2007-12-19..2026-12-11; OOS 2011-12-19..2026-12-11 | 14 | 0.366 | 0.463 | [-0.366,+0.184] | 2/5 | NO-IMPROVEMENT |
| COMMODITY | 8 ETFs (GLD SLV USO UNG DBA DBB CPER PDBC) | OOS 2019-09..2026-12 | 16 | 0.517 | 0.566 | -0.049 [-0.48,+0.47] | 2/5 | NO-IMPROVEMENT |
| FUTURES | 11 Yahoo =F series | OOS 2011-05..2026-12 | 16 | 0.450 | 0.552 | -0.102 [-0.27,+0.06] | 1/5 | NO-IMPROVEMENT (unadjusted roll-spliced data: weak evidence) |
| FOREX | 10 pairs (7 FRED USD pairs + synthetic crosses), spot-only | OOS 2010-02-03..2026-12-04 | 9 | -0.05 (2bp); -0.14 (4bp) | 0.23 | [-1.00,+0.43]; DSR 0.08 | 1/5 | NO-IMPROVEMENT |

Other numbers: CRYPTO selected V21 (EW when BTC > SMA100 else cash) in every fold; fold net excess +3.3pp, -85.9pp, +28.0pp, +39.8pp, +38.3pp; return +189.9% vs EW +29.3%; maxDD -39.9% vs -77.5%;
in-sample full window best-of-24 trend variants Sharpe 0.97-1.44 vs B&H 0.77 (informational only); SMA200 neighbour 0.44 (parameter-sensitive); survivorship caveat; 4h not tested.
EQUITY/ETF: gross (0 bp) EQUITY 0.963 vs 0.996, ETF 0.805 vs 0.833: no gross edge, costs not the cause; trend/de-risk cut drawdown (equity -18.4% vs -33.1%) but cost much more return.
BOND: maxDD 12.1% vs 19.1%, ann ret 1.15% vs 2.32%; Bonferroni CI [-0.501,+0.307]; DSR 0.77; cash earns 0 (understates de-risked legs).
COMMODITY/FUTURES: DSR 0.58 (ETF), 0.30 (futures); drawdown lower but exposure/return lower.
FOREX: gross Sharpe 0.04, net -0.05; EW 10-pair long-base buy-hold return +13.9%, maxDD -10.0% vs strategy -22.5%; variant VT_252 chosen every fold.
Verdict pattern: 7/7 universes NO-IMPROVEMENT; the only positive Sharpe-diff point estimate is CRYPTO, and its CI spans 0.

### B9. EARLIER MEASURED RESULT: BTC/ETH short-horizon ML [WF]
Data Binance spot 5m, 2026-01-01..2026-12-13, 99,648 bars/symbol; horizons 5m/15m/1h/3h; 5 expanding folds, purge+embargo = horizon; 5 ML families x 2 symbols x 4 horizons = 40 cells.
Best AUC 0.5459 (ETH 15m HGB; folds 0.536-0.554). Gross bp/decision: best 5-60m +0.39 (BTC 15m logreg) vs round-trip costs 11 bp (perp), 20 bp (spot), 25 bp (house) = 28-64x gap.
Pre-registered bar: AUC >= 0.53 AND net@25bp > 0 pooled AND > 0 in >= 3/5 folds -> 0/40 pass. Bonferroni |t| crit 3.227.
Follow-ups (challengers v2): confidence-gated top quartile gross up to +1.09 bp (BTC 15m logreg), net@11bp -9.91, folds >0: 0/5 in all 4 cells; ETH 180m multi-year (2024-2026, 310,176 bars): HGB 2025 gross -2.10 bp / 2026 +0.72 bp, XGB -4.33 / -0.03 bp vs 11 bp bar; watch cell closed.
momentum_r3 baseline AUC 0.465-0.484 (anti-predictive); ridge_reg AUC <= 0.513.

---------------------------------------------------------------------------
## GATE THRESHOLDS (exact constants)

### G1. Forward/closed-trade promotion gate [GATE] THRESHOLDS (line 72)
min_trades 100; min_profit_factor 1.30; min_win_rate 0.0 (informational); min_dsr 0.95; max_pbo 0.20; max_drawdown 0.35 (peak-to-trough of the CUMULATIVE SUM of trade returns, one unit per trade);
min_annual_sharpe 1.0; max_ruin_p 0.05 (bootstrap P(drawdown >= max_drawdown)). PERIODS_PER_YEAR {D:365, W:52, M:12}.
CLASS_TRIAL_ESTIMATES (policy constants for DSR, not measurements): BOND 34, COMMODITY 24, CRYPTO 49, EQUITY 49, ETF 37, FOREX 31, FUTURES 26, INDEX_STOCK 12, MEMECOIN 40.

### G2. money_ready_verdict constants [MRPY]
MIN_N_CLASS 100; MIN_WR 0.55 (default; per-class floors CLASS_WR_FLOORS: COMMODITY .40, FOREX .40, FUTURES .40, ETF .45, BOND .45, MUTUAL_FUND .45, EQUITY .52, CRYPTO .50); MIN_PF 1.5; DSR_THRESHOLD 0.95;
PBO_THRESHOLD 0.55 (needs >= 5 strategies, MIN_STRATEGIES_FOR_PBO); SPA_ALPHA 0.10; MIN_N_STRATEGY 20; FDR_Q 0.10; MAX_SYMBOL_CONCENTRATION 0.60; MAX_SOURCE_CONCENTRATION 0.40;
MDD_GATE_THRESHOLD 0.20 (COMMODITY 0.55); CVAR_GATE_THRESHOLD_PCT 10.0. SLIPPAGE_BPS: CRYPTO 15, EQUITY 10, COMMODITY 12, ETF 8, FOREX 5, BOND 8, MUTUAL_FUND 8, FUTURES 10 (default 10).
NB_TRIALS_BY_CLASS: COMMODITY 3, CRYPTO 14, FOREX 6, EQUITY 19, ETF 12, BOND 2, FUTURES 3. [MR] summary: money_ready [] , watch [], n_classes 10 -> 0/10 money-ready.

### G3. audit3 ledger constants [A3] conventions
wr_floor_n 20; proven_min_n 100; candidate_min_n 30; fdr_q 0.1; dsr_threshold 0.95; bootstrap_resamples 2000 (seed 42); max_symbol_share 0.6; max_source_share 0.9; persistence_runs 2.
slippage_pct_by_class: CRYPTO 0.0997, EQUITY 0.05, COMMODITY 0.12, ETF 0.05, FOREX 0.02, BOND 0.05, FUTURES 0.1, MEME 0.3, PENNY_STOCK 0.3, MUTUAL_FUND 0.08 (round-trip %, flat constants; cost_basis.class_cost_pct has no FUTURES key).
Kill criteria: "net expectancy 95% CI entirely < 0"; "BH harm q <= 0.1 across killed cells"; "PF < 0.8 at n >= 50 is a WATCH flag, never a kill on its own"; "WR < 40% (diagnostic, not sufficient alone)".
Recency: trailing 25% of closes (min 5) must have non-negative net mean for PROVEN_T2.

### G4. "PROVEN" definition [26_ASSET_CLASS_DOSSIERS/PROOF_METHODOLOGY.md section 4] and plan gates [EDGE_HUNT_PLAN.md]
PROVEN only on forward rows after registration: n >= 100 forward rows with 100% intrabar first-touch; net PF CI lower bound > 1.0 OR IR >= 0.5; selection alpha CI lower bound > 0; 2x-cost net CI lower bound > 0;
both halves positive, no symbol > 60%, no source > 90%; benchmark coverage >= 90%; DSR >= 0.95 with true trial count; persists across 2 runs; survivorship-free and point-in-time universe.
EDGE_HUNT_PLAN E4 screening advance gate: "net PF CI-LB > 1.0 AND alpha CI-LB > 0 AND split halves stable AND no symbol >60% AND n >= 100". Minimum forward time-box 8 weeks; kill at day 30/60 if forward CI-LB <= 0.
Strongest backtest label is CANDIDATE ("Nothing is called PROVEN from backtest data. Ever.").
NOTE: a PBO/drawdown/PF/MDD threshold exists in two gates with DIFFERENT values (see disagreements, section E).

---------------------------------------------------------------------------
## (C) GLOBAL KNOWN TRAPS (each documented in a source above)

1. Same class, three or four PFs: CRYPTO [MR] daily 0.2701 (n 24098) vs intrabar 0.9772 (n 3952) vs [A3] 0.8118 (n 7525); cohorts and cost bases differ. A PF without n, cost basis, cohort, resolution mode is meaningless.
2. Daily-bar resolution inflates or deflates classes: ETF daily vs intrabar inversion (11-22: 1.8752 vs 0.0187); EQUITY the opposite direction (intrabar WR higher). Use intrabar first-touch.
3. Tiny-n artifacts: COMMODITY PF 3.872 on n=5; FUTURES 11-22 PF 1.8719 on n=4 ("only positive alpha in the system"); BOND daily WR 100% on n=2.
4. Beta passes as edge: all classes' selection alpha CI lower bound <= 0; CRYPTO beta_dominant true. Same-universe EW buy-and-hold must be the bar (EW of 96 US large caps had Sharpe 1.01 vs SPY 0.71 with no signal [PROT]).
5. Survivorship: all round-1 universes are fixed lists of today's survivors; inflates EW and momentum arms; not corrected.
6. Multiple testing: 334 cells x discovery namespace only; round-1 N 9-24; best-of-N on test data is not a result; DSR depends on the trial count chosen (estimated, not measured, in [GATE]).
7. Resolver-grade sleeves with huge PF are not evidence: [MR] CRYPTO top_sleeves PF 11.77/7.76/5.95/4.96/49.37 (n 46-394) are audit3 "NOT_SCORED"; the PF 49.37 sleeve (mega_mut_macd_rsi_m084) is single-source and policy_blocked.
8. Concentration: [MR] CRYPTO top_source_share 0.9983 (source_concentration_capped true); single-source strategies 30 of 31 profitable ones.
9. Costs: flat per-class constants, not measured fills; they differ across surfaces ([A3] 9.97 bp RT vs [MR] 15 bp CRYPTO). Costs are not the cause for equity/ETF (no gross edge), but dominate short-horizon ML (28-64x).
10. AUC != money: ML direction models gain AUC 0.53-0.55 but 0.39 bp gross per decision; momentum_r3 anti-predictive at 5m-stepped decisions (reversal).
11. Forward evidence: no non-CRYPTO forward rows exist; ledger has 482 rows, essentially one hypothesis (H-119, n=439) in CRYPTO; backtests cannot clear the forward gate.
12. Look-ahead: COT publication lag (H-101); mega_mutation kline order bug (time-reversed provider bars; 1,404 rows unrecoverable) per AGENTS.md; in-sample "validation" splits ([EDGE_HUNT_PLAN] section 4 cites a 2026-04-02..2026-06-11 in-sample split).
13. Data artifacts: Yahoo =F series roll-spliced and unadjusted; CL negative-price day set to 0; FRED noon fixes not tradable; range=max silently returned monthly bars once (caught by day count).
14. Cash earns 0% and EW benchmarks are frictionless or daily-rebalanced in some round-1 arms, biasing relative comparisons (bond: benchmark slightly favoured; de-risked strategies hurt).
15. Operator freezes: BOND/FOREX/COMMODITY/FUTURES policy_frozen true in the 11-22 [DOS] snapshot, so a verdict is partly a freeze, not only data.

---------------------------------------------------------------------------
## (D) CLAIMS TABLE (attack these; "name the ONE claim most likely wrong and the cheapest test")

| # | Claim | Method behind it | Source |
|---|---|---|---|
| 1 | CRYPTO signal-pick portfolio has negative net expectancy (-0.3814% per trade, CI [-0.6578,-0.1144]) and is KILL, so no crypto pick generator carries edge. | One-sided bootstrap (2000 resamples) on closed picks, flat 9.94 bp round-trip cost, n=7525; pooled across cells and sources. | [A3] classes[CRYPTO] |
| 2 | Honest intrabar PF for CRYPTO is 0.9772 (n 3952), i.e. roughly break-even before the 15 bp cost, while the daily-bar PF 0.2701 is the "inflated/deflated" artifact. | at_signal_outcomes intrabar first-touch resolution vs daily resolution of the same picks. | [MR] CRYPTO |
| 3 | A simple BTC>SMA100 trend filter on an EW basket of 10 coins does NOT beat EW buy-and-hold in a statistically established way (Sharpe diff +0.389, CI [-0.335,+1.098]) despite OOS Sharpe 0.804 vs 0.415 and 4/5 positive folds. | 24 pre-registered variants, 5 expanding folds, train-only selection, 20 bp/side, paired block bootstrap on 4.3 years OOS. | [R-crypto] |
| 4 | Equity/ETF trend and momentum rules have no gross edge over monthly-rebalanced EW (equity -0.037 [-0.34,+0.29]; ETF -0.307 [-0.50,-0.10]); costs are not the cause. | 14 variants on 38 stocks / 14 ETFs, month-end signal, WF 2010-2026, 5 bp/side, block bootstrap 21d. | [R-equity_etf] |
| 5 | The walk-forward selector's choice of defensive variants (equity MKT_MA200/MA150, ETF TREND_MA100_SHY) was driven by the 2005-2009 GFC train window and did not transfer. | Inspection of selected variant per fold; 0/5 positive folds for both. | [R-equity_etf] |
| 6 | Bond ETF timing (trend, vol-target, credit regime) does not improve on EW (Sharpe 0.366 vs 0.463, CI [-0.366,+0.184]) and credit-regime variants are the worst (full-OOS Sharpe 0.20). | 14 variants, 10 ETFs, 3 bp/side, cash 0%, ~15 years OOS in effectively few rate regimes. | [R-bond] |
| 7 | FX momentum/vol-targeted TSM has zero gross edge on spot (gross Sharpe 0.04, net -0.05) vs EW long-base 0.23, so FX has no spot trend edge at 2 bp. | 9 variants, 10 pairs, FRED noon fixes, no carry/swap accrual, OOS 2010-2026. | [R-forex] |
| 8 | Commodity and futures trend/vol-target rules do not beat EW (ETF -0.049 [-0.48,+0.47]; futures -0.102 [-0.27,+0.06]); the drawdown cut is de-risking, not alpha. | 16 variants, 8 ETFs / 11 unadjusted continuous =F series, 5 bp/side. | [R-commodity_futures] |
| 9 | Short-horizon (5m-3h) OHLCV ML on BTC/ETH has real ranking skill (AUC up to 0.5459) but 0/40 cells survive 11-25 bp costs (best ungated gross +0.39 bp at 5-60m); the direction is closed for OHLCV features. | 5 model families, purged WF with embargo = horizon, non-overlapping decisions, 99,648 bars/symbol, 2026 only. | [WF] |
| 10 | The ETH 180m "watch cell" (+7.43 bp gross in 2026 folds) was a regime artifact: 2025 gross -2.10 bp (HGB), -4.33 bp (XGB); would fail even at 4 bp maker RT. | Pooled 2024-2026 data, train 2024 -> test 2025, train 2024-25 -> test 2026, purge/embargo 36 bars. | [WF] challengers v2 |
| 11 | No class has a PROVEN_T2 or CANDIDATE cell: 0 proven, 0 candidate, 56 weak, 9 kill of 65 tested cells; 269 of 334 cells have n<30. | audit3 tiering on discovery-only namespace; no confirmatory cells exist. | [A3] summary |
| 12 | The gates are mutually consistent enough that "0/10 money-ready" is a real finding rather than a gate artifact. (Reviewer: attack this - [GATE] and [MRPY] use different PF/PBO/drawdown thresholds, and [MR] CRYPTO passes PBO 0.0 and FDR while failing DSR 0.0.) | Comparison of thresholds across [GATE], [MRPY], [A3]. | see section E |

---------------------------------------------------------------------------
## (E) DISAGREEMENTS BETWEEN SOURCES (found while building this file)

1. PF / PBO / drawdown thresholds: [GATE] min PF 1.30, max PBO 0.20, max drawdown 0.35, min Sharpe 1.0; [MRPY] MIN_PF 1.5, PBO_THRESHOLD 0.55, MDD 0.20 (COMMODITY 0.55), MIN_WR 0.55; DSR 0.95 agrees in both.
2. Cost constants: [A3] CRYPTO 0.0997%, EQUITY 0.05%, ETF 0.05%, FOREX 0.02%, COMMODITY 0.12%, BOND 0.05%, FUTURES 0.1% (round-trip, %); [MRPY] CRYPTO 15 bp, EQUITY 10 bp, ETF 8 bp, FOREX 5 bp, BOND 8 bp; [PROT] per side CRYPTO 20 bp (=40 RT), EQUITY/ETF 5 bp, FOREX 2 bp, COMMODITY/FUTURES 5 bp, BOND 3 bp. Unit conventions (per-side vs round-trip) differ.
3. Same-class snapshots differ by date: [DOS] (2026-11-22) CRYPTO n 6926 PF 0.7886; EQUITY n 956 PF 1.0499; ETF n 590 PF 0.9947; FOREX n 264 PF 0.8496; BOND n 37 PF 0.806; COMMODITY n 50 PF 0.1505 KILL; FUTURES n 4 PF 1.8719. [A3] (2026-12-09) CRYPTO 7525/0.8118; EQUITY 972/1.0418; ETF 593/0.9868; FOREX 217/0.6758; BOND 36/0.6434; COMMODITY 5/3.872 (INSUFFICIENT_N); no FUTURES row. [PROT] quotes the [A3] values.
4. [MR] CRYPTO: "n" 24098 / PF 0.2701 (policy-clean) vs intrabar n 3952 / PF 0.9772; [WF] notes Hermes relayed CRYPTO 1.028 / n 3,990 (later snapshot) vs file 0.9772 / 3,952.
5. [MR] EQUITY: expectancy_ok true (+0.009705) but bootstrap CI [-0.00936,-0.003127] entirely negative (internal inconsistency in the file; units possibly fractional vs %). [MR] ETF policy-clean PF 1.4269 (n 37) vs intrabar 0.0796 (n 75).
6. [WF] internal: table lists ETH 180m XGB gross implied +5.42 bp (net@11 -5.58) while the text cites +7.43 bp gross for the ETH 180m HGB watch cell (different best-model rows; not reconciled). Also user brief quoted "gross <= 1.09 bp": the 1.09 bp is the confidence-GATED BTC 15m figure; the UNGATED best at 5-60m is +0.39 bp.
7. [R-crypto] states "20bp/side" as 1x; [PROT] states 10 bp taker + 10 bp slippage (consistent only if per side). Crypto RESULT "908 days with turnover" is not independent decisions (own caveat).
8. [R-equity_etf] and [R-commodity_futures] share a common N (14 and 16) across two sub-universes; Bonferroni alpha computed per universe set (0.05/14, 0.05/16), not across the whole 7-universe program (cross-class multiplicity not charged; combined N = 24+14+14+16+9 = 77 variants, derived by me).
9. [A3] FUTURES: dossier says class_cost_pct lacked a FUTURES key; [A3] 12-09 conventions.cost_basis.class_cost_pct also lacks FUTURES while slippage_pct_by_class lists FUTURES 0.1 (still unfixed at 12-09).
10. [PROT] item 8 says EW of 96 US large caps Sharpe 1.01 vs SPY 0.71; round-1 [R-equity_etf] EW of 38 tickers Sharpe 0.994 vs SPY 0.825 (different universes/windows; both show EW > SPY).

NOT FOUND (not located in the files read): [A3] per-cell rows for BOND, COMMODITY, FUTURES with n>=30; any FUTURES class row in [A3] 12-09; bootstrap-ruin results per class (only the CRYPTO H-119 maxDD/DSR/Sharpe via [WF]); round-1 `validation_gate_by_class.json` raw file was not opened (values quoted via [WF] only).
