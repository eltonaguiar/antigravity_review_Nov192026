# ROUND-B DIGEST (outside critique panel) - 2026-12-13

Read-only on inputs. Folder re-listed at start and end: roundB_api has 13 JSON + run.py; roundB_api_rerun has the nemotron rerun (read, see row 12); roundB_fmhy holds only `_raw_ai2.json` + run.py (raw harvest, no 5-part model answers; not digested); roundA/ (blind round) is PENDING, not digested. Main re-harvested ChatGPT mid-task (board note): `answer` now 8767 chars, used below. Scratch scripts live in `%TEMP%\kilo\rb` (nothing written into class dirs).
Re-derivation: Bonferroni N=77, FWER 0.05 two-sided -> per-trial alpha = 0.05/77 = 0.00064935; z = Phi^-1(1-0.00032468) = **3.4101 -> 3.41** (python `statistics.NormalDist`).
Rule applied strictly: worked example must equal 3.41 at 2 dp, else DISCARD. Several wrong answers are within 0.02 of 3.41 (rounding slop) but the rule is the rule.

## 1. Panel table

| # | Pane (requested) | Served model (`served`) | chars | 5-part? | z answer | Correct? | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | apinex free/glm-5.3 | free/glm-5.3 | 5587 | Y (906 words, slightly >900) | 3.41 (hedged "3.40 to 2dp ... 3.41 accurate") | CORRECT | **KEEP** |
| 2 | neo Gemini (browser) | answer field (gemini web, model not reported) | see note* | Y | 3.41 | CORRECT | **KEEP** |
| 3 | apinex free/gemini-3.1-pro | free/gemini-3.1-pro | 5725 | Y (894 w) | 3.22 | INCORRECT | DISCARD |
| 4 | apinex free/claude-opus-4.6 | free/claude-opus-4.6 | 4044 | Y | 3.60 | INCORRECT | DISCARD |
| 5 | apinex free/claude-sonnet-4.6 | free/claude-sonnet-4.6 | 7101 | Y (1198 w, breaks 900 cap) | 3.39 | INCORRECT | DISCARD |
| 6 | apinex free/deepseek-v4-pro-0813 | free/deepseek-v4-pro-0813 | 4461 | Y | 3.36 | INCORRECT | DISCARD |
| 7 | apinex free/kimi-k3 | free/kimi-k3 | 4887 | Y | 3.42 | INCORRECT | DISCARD |
| 8 | apinex free/minimax-m3 | free/minimax-m3 | 5078 | Y | 3.40 | INCORRECT | DISCARD |
| 9 | apinex free/qwen-3.8-max | free/qwen-3.8-max | 5172 | Y | 3.40 | INCORRECT | DISCARD |
| 10 | neo ChatGPT (browser, re-harvested) | answer field (ChatGPT web, model not reported) | 8767 | Y | 3.41 | CORRECT | **KEEP** |
| 11 | freellmapi/auto | zai-org/glm-5.3-flash | 20876 | N (finish=length; chain-of-thought dump, no 5-part answer; reasoning reaches 3.41 but not submitted) | none delivered | n/a | DISCARD (token budget) |
| 12 | nvidia nemotron-3-ultra-550b (original empty; rerun in roundB_api_rerun) | nvidia/nemotron-3-ultra-550b-a55b | 3004 (rerun) | Y | 3.40 | INCORRECT | DISCARD (original FAILED/empty; rerun answered but wrong z) |
| 13 | nvidia step-5-preview | stepfun-ai/step-5-preview | 0 | - | - | - | FAILED (finish=length, empty) |
| 14 | nvidia mistral-large-4-1t | (served empty, status -1) | 0 | - | - | - | FAILED (no response) |
| 15 | nvidia kimi-k3.1-pro | (served empty, HTTP 504) | 0 | - | - | - | FAILED (gateway timeout) |

*Gemini web `answer_len` is inflated by LaTeX-render duplication.
**Kept 3 (glm-5.3, Gemini web, ChatGPT web), discarded 12** (8 wrong z incl. nemotron rerun, 1 truncated reasoning dump, 3 empty: step-5, mistral-large-4, kimi-k3.1-pro; the original nemotron file is also empty but superseded by its rerun). Nothing is read into the empty files.
Same-backend / copy notes: the 8 apinex "free/*" panes go through one gateway; I cannot prove which share a backend. Evidence of shared/copied text: **minimax-m3 and qwen-3.8-max have identical Q4-crypto rule text** (BTC 20d-vol percentile <40% over 60d and >SMA100) and near-identical Q1 (claim 12, "run [GATE] with [MRPY] constants"); **deepseek-v4-pro and minimax share the identical PEAD paragraph** ("monthly PEAD: rank stocks by point-in-time standardized unexpected earnings (SUE)..."); qwen/deepseek share the same Q2 (claim 11 "direct ledger count"). Treat these as one independent wording each. freellmapi/auto served `zai-org/glm-5.3-flash`, apinex served `free/glm-5.3`: same family, different panes; not double-counted (the former delivered nothing).
Because only 3 answers survive, all counts below are reported as "kept/all" and ideas from discarded panes are marked (D). Discarded-pane ideas are leads, not panel findings.

## 2. Echo test (figures that merely repeat the prompt) and kill-rule direction check

Global echo: **every Q3 flaw in every pane is lifted from briefing section (E) or (C)** (gate constants 1.30/1.5, PBO 0.20/0.55, MDD 0.35/0.20; cost spread 0.0997%/15bp/20bp-per-side; N=77 derived by us in E8; FUTURES missing `class_cost_pct` key = E9; cash=0 = trap 14; flat WR floors). None is an independent discovery. Panes citing "claim 12" as weakest were literally told to attack it ("Reviewer: attack this"). Echo = an instruction-following result, not evidence.
Per kept answer:
- **glm-5.3**: Q1 and Q3(a)(b)(c) restate E1/E2/E8 (5.5x uncharged multiplicity, MDD 0.35 vs 0.20, 0.0997% vs 15 bp vs 20 bp/side). Q2 "28-64x gap, +0.39 bp, +1.09 bp" is a verbatim section B9/E6 figure. Q4 kill thresholds "0.23 (the EW bar)", "0.55 (your EW bar)" are our own FX/commodity EW Sharpes. Original content: "[WF] Bonferroni |t| 3.227 corresponds to N~40" (true: N=40 -> 3.227; own re-derivation OK). Direction: all kills fire when WORSE (net Sharpe < EW bar). Ambiguity: equity kill ("if rebuilt EW Sharpe <0.80 AND strategy does not fall similarly, conclusion confirmed") is a decision rule not a kill rule; crypto "~30 bp/print carry" confuses units (0.03% per 8h print; 20bp RT spot cost does not map to "per print"). Funding "0.03% annualized-equivalent" mislabels a per-8h threshold.
- **Gemini web**: Q1 claim 6 (cash 0%) = trap C14 + R-bond caveat (we told it). Q2 claim 9 and its 10-64x = B9. Q3 "[GATE] drawdown on cumulative sum of unit returns" is G1 text; "MIN_WR 0.55 rejects 35-45% WR trend systems" is a fair original point (MRPY floors are .40-.52 per class, default .55). Direction: kills "net excess Sharpe over DTB3 < EW excess Sharpe", "maxDD > EW maxDD", "net return at 2x < 0" all fire when WORSE. OK. Note: Sharpe over DTB3 is genuinely new as design (we use raw Sharpe with 0 rf).
- **ChatGPT web**: Q1 (claim 1) and Q2 (claim 9: 0.39 bp vs 11-25 bp, 28-64x, AUC 0.5459) restate B9/D-table figures; its Q3 flaws are E1/E2/E8/E9 echoes plus the G1 cumulative-sum drawdown text. Original point: 100 overlapping trades are not 100 independent observations. Kill rules (Sharpe<0.25-0.35, net return < EW/SHY) all fire when WORSE; its funding-carry kill states the cost basis (40 bp RT). Its COT idea flags H-101 look-ahead itself.
Discarded (for the record): gemini-3.1-pro Q1 test "SE ~0.0063% per trade with n=1602 ... ~60 SE" is arithmetic the A3 CI contradicts (class CI half-width ~0.27pp at n=7525 implies SE ~0.14pp, so the -0.38 is ~2.7 SE not 60); its Q2 cites "claim #5" but quotes claim 4's text; its crypto idea "long when SMA200 > SMA50" is an **inverted signal** (that is a down-trend) and EMA(50,200) is already V06 -> inverted+duplicate. Its Q4 kill "OOS Sharpe < 0.400" sits just under our EW 0.415 (echo). sonnet crypto kill "net return < EW spot basket" compares a delta-neutral carry book to a long-only EW basket = category error. kimi Q4 equity kill "return < EW by >50 bp" and minimax/qwen/deepseek kills "CI upper bound <= 0" fire only when significantly WORSE (direction correct but nearly impossible to trigger: weak kills). No kill rule in any pane fires when the metric is better; the only inverted-direction item is gemini-3.1-pro's SMA200>SMA50 signal.

## 3. Q1 tally (weakest claim, cheapest test) and tests I RAN

| Claim named weakest | Panes | Cheapest test proposed |
|---|---|---|
| **12** (gates consistent -> 0/10) | opus(D), sonnet(D), deepseek(D), glm(KEEP), minimax(D), qwen(D), nemotron rerun(D) = 7/12 answering | recompute the 65 A3 cells under [GATE] and [MRPY] constants, count flips; sonnet also re-score DSR under trial counts 14/49/334 |
| 1 | ChatGPT web(KEEP), gemini-3.1-pro(D) | ChatGPT: pre-register 90d TSMOM on the 10 pairs vs EW over our OOS window (already roughly our V01-V03 trend family: CI includes 0, so it does not falsify the claim); gemini-3.1: rerun bootstrap on 1602 rows (its SE arithmetic is wrong) |
| 11 | kimi(D) | dedupe mirror cells, recount distinct cells n>=30 |
| 6 | Gemini web(KEEP) | rerun 14 bond variants with FRED DTB3 credited to cash; excess-return Sharpe over DTB3 |
Defended: claim 4 (gemini-3.1-pro, opus, kimi; all D), claim 9 (glm KEEP, sonnet D, Gemini web KEEP, ChatGPT KEEP, nemotron D), claim 11 (minimax, qwen, deepseek; all D).
The three kept answers split: glm attacks 12, Gemini web attacks 6, ChatGPT attacks 1. Both are checkable; I ran both (claim 12 via the A3 ledger; claim 6 via cached bond CSVs).

### Test A (claim 12, 6 panes): rescore audit3 cells under both gates. RAN on `findtorontoevents_antigravity/audit_dashboard/data/audit3_ledger.json` (read-only, gen 2026-12-09)
Applied each gate to all 334 cells using ledger fields n, pf, wr, dsr: GATE = n>=100 & PF>=1.30 & DSR>=0.95; MRPY = n>=100 & PF>=1.5 & WR>=class floor & DSR>=0.95.
Result: **GATE pass 0, MRPY pass 0, flips 0.** 11 cells have n>=100; **none has PF>=1.30** (0 cells in the 1.30-1.50 disputed band); best DSR among n>=100 is 0.0227 (CRYPTO momentum_breakout n=129). All six class aggregates have PF<1.30 except COMMODITY (PF 3.872, n=5). Verdict counts: 269 INSUFFICIENT_N, 56 WEAK, 9 KILL.
Outcome: **the constant disagreement is REAL (constants differ) but IMMATERIAL to "0/10"**: no cell sits in the band where the two gates disagree, so the headline is not a gate artifact. The six panes' falsifier ("any cell flips") returns "no flip". Side find: A3 uses `dsr_n_trials` = 334 (every cell), not the 14/49 constants - so "three trial counts feed one DSR" (sonnet) is only true across files; inside A3 the count is 334 (conservative). Also "65 tested" = BH family; only 46 cells have n>=30 (briefing's "65 tested" is not "n>=30").

### Test B (claim 6, Gemini web): credit cash with a T-bill proxy. RAN `bond/run.py` functions offline (cached CSVs; FRED timed out 4x, stopped per 2-failure rule)
Baseline reproduced exactly (cash 0): Sharpe 0.366, EW 0.463, ann 1.15% vs 2.32%, maxDD 12.1%, CI [-0.366,+0.184], 2/5 folds.
With de-risked cash earning SHY daily return (proxy for T-bills, slightly duration-longer than a bill; selection re-run on train): **Sharpe 0.508 vs EW 0.463, ann ret 1.73% vs 2.32%, maxDD 11.5%, CI [-0.246,+0.340], 2/5 folds**, selected TREND_210 in all 5 folds.
Outcome: the **0%-cash defect is REAL and material** (strategy Sharpe +0.14, diff point estimate flips from -0.09 to +0.05) **but does not flip the verdict**: CI still contains 0, net return still < EW, folds still 2/5 (pass bar fails 3 of 6 criteria unchanged). Caveat: SHY is a proxy, not DTB3.

### Test C (extra, EW benchmark "rebalanced for free", flaw raised by us in C14, gemini web in spirit). RAN bond
EW daily-rebalanced free (our benchmark): Sharpe 0.4627, ann 2.315%, maxDD 19.06%. EW rebalanced every 21d with 3 bp/side: Sharpe 0.4576, ann 2.283%, maxDD 19.13%. **Defect PRESENT but NEGLIGIBLE (0.005 Sharpe).** Equity/ETF benchmark is already monthly-rebalanced with costs (HYPOTHESES.md); crypto benchmark is no-rebalance with 20 bp entry. NOT-PRESENT for those two.

### Test D (extra, program-wide Bonferroni, 6 panes + opus/sonnet). RECOMPUTED from results.json
Using z(N=77)=3.41 vs z=(CI midpoint)/(CI width/3.92): crypto +1.04 (2x: 0.82), bond -0.65, forex -0.79, equity -0.14, commodity/futures not extracted (RESULT says CI includes 0), ETF **-2.96** (2x -2.65). **No positive Sharpe-diff approaches significance, so uncharged multiplicity cannot have created a false pass. It does weaken the one significant result: ETF "significantly worse than EW" (CI [-0.50,-0.10]) is NOT significant at N=77 (|z|~2.96 < 3.41)**; per-universe alpha 0.05/14 is also only ~3.0 (still not met by 2.96 either).
Extra finding on claim 4 (defended by 3 panes): for ETF, **net Sharpe diff -0.307 vs gross -0.028** (results.json `gross_0bp` vs `net_5bp`; gross run re-selects variants), so "costs are not the cause" holds for EQUITY (-0.033 gross vs -0.037 net) but is NOT demonstrated for ETF: 0.28 Sharpe disappears between 0 bp and 5 bp. Could be selection of different variants rather than cost; UNVERIFIED mechanism, but the claim's wording is unsupported for ETF.

## 4. Q3 method flaws (deduped). Independent panes counted by distinct wording; identical text = 1.

| # | Flaw | Panes (distinct wordings / all raising) | Check against our code/results | Status |
|---|---|---|---|---|
| F1 | Cross-class multiplicity not charged (alpha 0.05/14,0.05/16,0.05/9 vs N=77) | glm, gemini web, ChatGPT, opus, sonnet, deepseek, kimi, minimax, qwen = 9 panes; 3 kept; ~6 independent wordings (deepseek/qwen/kimi/minimax closely paraphrase E8) | HYPOTHESES: alpha 0.05/N per class (bond 0.05/14 etc.). Test D | VERIFIED-REAL (construct); no pass was produced by it; ETF "significant worse" not significant at 77 |
| F2 | [GATE]/[MRPY] constants conflict (PF 1.30/1.5, PBO 0.20/0.55, MDD 0.35/0.20, WR) | glm, gemini web, ChatGPT, nemotron, deepseek, kimi, minimax, qwen, opus(WR 0.0), gemini-3.1 = 10 (3 kept) | constants real per briefing; Test A | VERIFIED-REAL as inconsistency, IMMATERIAL to 0/10 (0 cells in band) |
| F3 | Flat/unmeasured/unit-inconsistent cost constants; FUTURES key missing | glm, ChatGPT, nemotron, kimi, qwen, deepseek, sonnet, opus, gemini-3.1 = 9 (2 kept); ~7 closely worded | briefing E2/E9 (A3 `class_cost_pct` lacks FUTURES); not re-opened beyond briefing; round-1 used per-side constants in PROTOCOL | UNVERIFIED beyond briefing (documented in A3/E9); not material to round-1 portfolio runs, which charge PROT costs |
| F4 | Cash earns 0% / Sharpe not excess of rf (bond, crypto cash legs, commodity) | Gemini web (kept); glm (Q4 cash fix); sonnet (bond Q4); kimi (0% stated rule) = 4 incl. 1 kept | bond run.py: cash 0 (`pnl` has no cash term), HYPOTHESES says so; Test B | VERIFIED-REAL; moves Sharpe +0.14 in bond, no verdict flip. Applies by construction to crypto V21 (cash when BTC<SMA100) and equity MKT_MA/de-risk variants: UNQUANTIFIED |
| F5 | iid/dependent bootstrap or "independent decisions" undefined | ChatGPT (100 overlapping trades are not independent), opus (blocks overlap), sonnet (bar unsatisfiable) = 3 (1 kept) | round-1 uses paired block bootstrap (10-21d) - NOT iid. "Decisions" = days with turnover (bond run.py: 1421), not independent. Fold gate: P(>=3 of 5 positive | null)=0.5 (computed), no power | PARTLY: iid bootstrap NOT-PRESENT for round-1; "decisions" metric VERIFIED-REAL (counts turnover days); sonnet's "unreachable at monthly equity" NOT-PRESENT (~203 decisions) |
| F6 | Selection on test data | none claims it | bond/crypto/equity run.py: variant = argmax TRAIN net Sharpe, train ends >= embargo before test | NOT-PRESENT (train-only selection) |
| F7 | EW benchmark rebalanced free | none explicit; our C14 | bond: free daily rebalance; Test C | VERIFIED-REAL, negligible (0.005 Sharpe) |
| F8 | DSR trial counts are policy constants (14/49/334) | sonnet, gemini web, minimax, gemini-3.1, ChatGPT, nemotron = 6 (2 kept) | A3 cells carry `dsr_n_trials`=334; MRPY 14 and GATE 49 are separate constants; round-1 DSR uses N=variants (14 bond) | VERIFIED across files; A3 is conservative; no pass depends on it |
| F9 | Cumulative-sum drawdown; PERIODS_PER_YEAR D=365 for equities | Gemini web, ChatGPT = 2 (both kept) | GATE G1 text in briefing; not opened | UNVERIFIED (code in other repo not re-read) |
| F10 | WR floor/`min_win_rate 0.0` decorative / rejects trend systems | opus, Gemini web, gemini-3.1 = 3 (1 kept) | briefing constants only | UNVERIFIED |
| F11 | Survivorship/fixed lists, 100-decisions bar vs 4.3y windows | sonnet, glm(PIT) = 2 | stated caveat in every HYPOTHESES | already disclosed; NOT a new finding |

## 5. Q4 new ideas per class (every distinct proposal). "Tried?" checked against each class HYPOTHESES.md. Panes: K=kept, (D)=discarded.

Repo/paper/dataset existence check: **no pane named any GitHub repo or paper** (all wrote "unknown" where unsure), so `gh api` was not needed; 0 FABRICATED. Dataset/source checks run by me: Binance `/fapi/v1/fundingRate` BTCUSDT -> HTTP 200 (public, no key; exists). CFTC COT page -> 200. Ken French "Detail for 12 Industry Portfolios" -> 200 (FF12 exists). FRED series DTB3, T10Y2Y, DGS2, IR3TIB01GBM156N: **4 requests timed out; stopped per 2-failure rule; existence UNVERIFIED by fetch** (DGS2/DGS10 are standard; forex round-1 already pulled other FRED CSVs successfully). Flags: gemini-3.1 "CRSP/Compustat point-in-time", "Bloomberg yield", "SEC yield" are not public no-key sources; opus/sonnet "CME/Barchart settlement" and glm "exchange settlement files": free availability "unknown" (they said so).

### CRYPTO
| ID | Proposal (exact rule) | Grid | Data | Kill (direction) | Panes | Tried? |
|---|---|---|---|---|---|---|
| C1 | Delta-neutral funding carry: long spot/short perp when funding exceeds threshold, else cash | glm: thr{0.02,0.03,0.05}%x hold{1,3 prints}; gemini web: f_min{.01,.02,.03}%/8h x{daily,weekly} w/ 3d mean; sonnet: 3 highest funding thr{5,10,15}bp x{weekly,biweekly}; ChatGPT: 5/10/15 bp | Binance fundingRate+klines (verified reachable) | glm: Sharpe<0.5 OR net exp/print<+0.02% at 2x cost (fires when worse); gemini web: excess Sharpe over DTB3<0.50 OR net ret at 2x<0 (worse); sonnet: Sharpe<0.5 OR return<EW basket (category error) | glm K, gemini web K, ChatGPT K, sonnet D = 4 panes / 4 wordings | NOT tried (briefing: funding-rate carry NOT TRIED) |
| C2 | Cross-sectional funding rank: long bottom tercile, short top tercile, dollar-neutral | lookback{3,7,14}d x hold{3,7}d | Binance fundingRate | Sharpe<0.30 OR CI LB<0 (worse) | opus D | Not tried; needs shorts |
| C5 | 4h SMA fast>slow trend filter, top-10 pairs, long else cash | fast{20,50,100}xslow{100,200,300} | Binance 4h | annualised net Sharpe<0.5 (worse; no benchmark in kill) | nemotron rerun D | Briefing NOT TRIED: 4h bars; daily SMA/EMA tried; 4h turnover higher |
| C3 | BTC vol regime gate: long BTC/EW only when 20d realised-vol percentile (60d window) <30-50% AND close>SMA(50-200), else cash | thr{30,40,50}xSMA{50,100,(200)}; kimi: 20d vol<60d MA, BTC/ETH EW, lookback{20,40,60}xMA{60,100} | Binance daily (cached) | CI upper bound of Sharpe-diff vs EW <=0 (minimax/qwen/deepseek: weak, requires significant underperformance); kimi same | minimax D, qwen D (identical wording, 1), deepseek D, kimi D = 4 panes / 3 wordings | PARTIAL: V21-22 (BTC>SMA100/200) and V09-11 (vol-target) tried; the percentile gate itself is new; V21 was chosen in every fold. Qwen says "high cost", minimax "low" - contradiction; with ~few switches/yr, low is right |
| C4 | SMA200>SMA50 cross, long else cash | SMA200{50,100,200}xSMA50{20,25,30} | Binance | Sharpe<0.400 AND CI LB<0 | gemini-3.1 D | **Already tried (EMA(50,200) V06) and signal direction INVERTED** -> drop |

### EQUITY + ETF
| ID | Proposal | Grid | Data | Kill (direction) | Panes | Tried? |
|---|---|---|---|---|---|---|
| E1 | PEAD: top SUE decile/quintile long (some L/S), hold 21-90d, 2 days after earnings | SUE lookback{1,2,4q}xhold{1,3m}/{21,42}/{40,60,90}d | PIT earnings surprise: no free PIT SUE source named; Compustat paid; "unknown" | deepseek: net Sharpe<=EW in >=4/5 folds (worse); minimax: CI of diff entirely <0 (weak); qwen: expectancy CI <0; sonnet: spread<0 OR gross<100bp | deepseek D, minimax D (identical text), qwen D, sonnet D = 4 panes / 3 wordings | **Tried-killed** (briefing B2: eq1_pead_backtest FAIL, IS Sharpe -0.02); PIT SUE data unavailable -> not round-2 runnable |
| E2 | Point-in-time universe rebuild / cap & momentum screened universe | glm: lookback{6,12}xrebal{M,Q}x cost{5,10}; kimi: cap pct{20,30,50}xlb{6,12} | constituent history unknown | glm: EW Sharpe<0.80 (not a kill rule) | glm K, kimi D | **Barred by PROTOCOL item 8** (do not rebuild PIT universe) |
| E3 | L/S 12-1 momentum deciles, sector-neutral, monthly | form{6,12}xskip{0,1}xdecile{10,20} | Yahoo chart (cached 38 tickers) | net L/S Sharpe<0.40 OR maxDD>15% (worse) | opus D | Long-only MOM_126/252 tried; L/S + sector-neutral NOT tried; 38-name universe too thin for deciles |
| E4 | Vol-scaled 12-1 momentum, inverse-vol weights, top 20%/33% | K{20,33}%xlb{126,189,252}-21d | Yahoo adj close (cached) | excess Sharpe vs EW <0 OR net excess at 2x<0 (worse) | Gemini web K | MOM_252 tried; vol-scaling weights new |
| E7 | 10 GICS sector ETF rotation, top N by 3-12m momentum | lookback{3,6,9,12}mxN{2,3,4}xrebal{M,Q} (24, not 6 as stated) | Yahoo XL* ETFs (cached) | net Sharpe<0.8 (worse) | nemotron rerun D | XLx are in our ETF universe, CS momentum tried; grid exceeds 6 |
| E5 | FF-12 industry sector rotation, top momentum quintile | "universe{30,50,100}xlb{6,12,24}" (incoherent for 12 industries) | Ken French (exists) | return<EW AND maxDD>EW+5pp | gemini-3.1 D | Not tried; grid is incoherent as stated |
| E6 | Short-term reversal: buy bottom quintile by 2/5d return, hold 2/5/10d | lookback{2,5}xhold{2,5,10} | Yahoo daily (cached) | net Sharpe<0.25 OR excess CI UB<0 at 10bp (worse) | ChatGPT K | Not tried; high turnover (cost-killed at 5 bp unless edge >~30bp/trade) |

### FOREX
| ID | Proposal | Grid | Data | Kill | Panes | Tried? |
|---|---|---|---|---|---|---|
| X1 | Rate-differential carry: long top-3 / short bottom-3 (or long-only positive carry) by 1-6m differential; accrue differential | rank/lookback{1,3,6}m x vol-target{10,15%} / K{2,3}x structure / band{0,25,50bp} / thresholds | FRED policy or 3m rates + noon fixes (FRED reachability UNVERIFIED now; round-1 already has 7 FRED USD pairs) | opus: Sharpe<0.25 OR gross-to-net decay>50%; sonnet: Sharpe<0.30 OR return<EW (worse); deepseek: Sharpe<=0 with CI UB<=0.10; Gemini web: Sharpe<0.30 OR diff vs EW<0 at 2x; kimi: Sharpe<=0.10; chatgpt: Sharpe<0.30 or negative after accrual | opus D, sonnet D, deepseek D, kimi D, gemini-3.1 D, Gemini web K, ChatGPT K, nemotron D (G10 carry long top N, kill annual net return<1%) = 8 panes, ~7 wordings | **Untried**: HYPOTHESES says carry "SKIPPED"; spot-only |
| X2 | Carry + momentum composite (momentum plus weight x rate diff) | lookback{20,60,120}xweight{0,.5,1} / 63d x weight | FRED | Sharpe<EW-0.10 with CI excl 0; Sharpe<=0 after 2x | minimax D, qwen D = 2 | Untried |
| X3 | Add accrual to the existing 9 variants (test-design fix) | rate source{policy,3m}xcap{none,2%}xrebal{d,w} | FRED | net Sharpe<0.23 in >=3/5 folds (worse) | glm K | Untried; EW benchmark must also accrue |
Note: gemini-3.1 lists "MXNUSD, BRLUSD, SGDUSD" as FRED pairs; FRED uses different IDs (e.g. DEXMXUS) - unverified, drop.

### BOND
| ID | Proposal | Grid | Data | Kill | Panes | Tried? |
|---|---|---|---|---|---|---|
| B1 | Curve-slope-conditioned duration: hold TLT/IEF/7-10y when 10y-2y slope > thr (or rising), else SHY/cash(T-bill) | thr{-0.5,0,+0.5}%xconfirm{1,3m} / {25,50,75}bpx exit / s_min{0,.5}xL{63,126,252} | FRED DGS2/DGS10/T10Y2Y (existence UNVERIFIED via fetch) + Yahoo ETFs (cached) | chatgpt: Sharpe<0.35 OR return<SHY; sonnet: Sharpe<IEF OR maxDD>IEF+5pp; opus: Sharpe<EW+0.10 OR folds<3/5; Gemini web: excess Sharpe<EW excess OR maxDD>EW; deepseek: Sharpe<=EW-0.10 | opus, sonnet, deepseek, minimax, Gemini web K, ChatGPT K = 6 panes / 5 wordings | **Untried** (round-1: trend/XSMOM/voltgt/credit/ddguard) |
| B2 | Roll-down / yield-ranked carry across ETFs | maturity bucket{2,5,10}xrebal / hold{3,6,12}m | "FRED CMT + ETF" or "SEC yield, Bloomberg" (not public no-key) | return<EW-100bp (qwen); Sharpe<0.25 (gemini-3.1) | qwen D, gemini-3.1 D, nemotron D (distribution yield minus expense ratio) | Untried; ETF yield data not free (qwen's roll-down estimate not constructible from named sources) |
| B3 | Yield-level regime: EW bonds when 10y yield < 12m MA else cash | MA{6,12}mxseries{10Y,2Y} | FRED+Yahoo | Sharpe<=EW-0.10 | kimi D | Untried |
| B4 | Test-design: credit cash at T-bill; duration-matched benchmark (IEF/blend) | cash{0,T-bill}xdur-match{on,off}xcost{3,8} | DTB3 + ETFs | strategy Sharpe - benchmark<0 after cash credit | glm K, sonnet D, Gemini web K = 3 | **Partly RUN by me (Test B)**: cash credit alone does not pass |

### COMMODITY + FUTURES
| ID | Proposal | Grid | Data | Kill | Panes | Tried? |
|---|---|---|---|---|---|---|
| K1 | Term-structure/roll-yield carry (long backwardation, short/flat contango), weekly/monthly | many, <=6 | needs front AND 2nd contract prices: **Yahoo =F continuous does NOT contain the 2nd contract**; deepseek, minimax, qwen, kimi propose it on =F -> not computable. opus/sonnet/glm name contract-level data "unknown" free | deepseek: Sharpe<=0 AND maxDD>EW+5pp (needs both: weak); minimax: CI of diff <0; qwen: maxDD>EW+5pp; kimi: Sharpe<=0.20 at 2x; opus: Sharpe<0.35 OR 2x<0; sonnet: Sharpe<0.40 OR return<EW | deepseek, minimax, qwen, kimi, glm K, opus, sonnet, gemini-3.1 D, nemotron D = 9 panes (1 kept); nemotron calls Yahoo =F "roll-adjusted": false, it is unadjusted | Untried; **infeasible with cached data** |
| K2 | Managed-money COT change/open-interest ranking, 4-26w lookback, hold 2-4w | lookback{4,13,26}wxhold{2,4}w | CFTC disaggregated COT (site verified), use publication dates (Tue data, Friday release) | Sharpe<0.30 OR excess vs EW<0 (worse) | ChatGPT K = 1 | Untried but **H-101 COT lag look-ahead history**; same-universe EW required |
| K3 | Inverse-vol trend on 8 commodity ETFs, top K positive excess over DTB3, T-bill for empty slots | K{2,3}xL{63,126,252} | Yahoo ETFs (cached) + DTB3/SHY proxy | excess Sharpe<EW excess OR net excess at 2x<0 | Gemini web K | Partly tried (TSMOM, inverse-vol weighting separate); new = excess-over-rf + T-bill cash |

## 6. TOP-10 round-2 hypotheses (EV = P(pass bar) x payoff, ranked with cost to test; all use PROTOCOL bar: net Sharpe diff vs same-universe EW with block-bootstrap(>=2000) 95% CI >0; net return >= EW; maxDD <= EW+5pp; survives 2x cost; >=3 of >=5 folds positive; >=100 independent decisions; N counted. Probabilities are my judgement; the 7/7 round-1 NO-IMPROVEMENT prior says all are low.)

1. **Cash-credited rerun of all six round-1 universes** (cached data, ~1h). Def: re-run each run.py with cash earning DTB3 (fallback SHY proxy), benchmark EW unchanged; selection on train net Sharpe. Pass bar: the protocol bar. Kill: CI lower bound <= 0 OR net return < EW (direction: worse). Bond already measured: Sharpe 0.508 vs 0.463, CI [-0.246,+0.340], return 1.73% vs 2.32% -> already fails on return and CI; crypto V21 and equity MKT_MA de-risk are the unmeasured ones. Source: Gemini web (K), glm (K), sonnet (D).
2. **FX carry accrual added to existing spot variants + EW benchmark accrues too** (FRED rates ~2h). Def: same 9 variants plus daily rate differential, EW long-base benchmark accrues its own carry. Kill: net Sharpe diff CI LB <= 0 OR fewer than 3/5 folds (worse). Source: glm (K), 6 others (D).
3. **FX rate-differential carry long top-3/short bottom-3 monthly, G10 subset of FRED USD pairs** (grid 1/3/6m x vol-target 10/15%). Kill: net Sharpe < 0.25 OR < EW(0.23)+margin. Source: opus (D), sonnet (D), Gemini web (K), deepseek (D).
4. **Bond curve-slope duration timing with T-bill cash** (monthly; slope thr {-0.5,0,+0.5}% x confirm {1,3}m). Benchmark EW and IEF; kill: Sharpe < EW OR return < EW OR folds < 3/5. Source: ChatGPT (K), Gemini web (K), opus/sonnet/deepseek/minimax (D).
5. **Crypto delta-neutral funding carry** (Binance funding+spot/perp klines; thr {0.02,0.03,0.05}%/8h x hold {1,3}; include perp-spot basis P&L and 2x cost; decided against cash/T-bill and against EW as secondary). Kill: net Sharpe < 0.5 OR net return at 2x < 0 (worse). Source: glm (K), Gemini web (K).
6. **Crypto BTC vol-percentile x SMA100 gate on EW 10 coins** (thr {30,40,50} x SMA {50,100}; cached; trivial cost). Kill: Sharpe-diff CI LB <= 0 vs EW and vs V21 (the already-selected variant, to avoid re-selecting a V21 clone). Source: minimax/qwen/deepseek/kimi (all D).
7. **Commodity ETF inverse-vol trend with T-bill cash, top K** (cached). Kill: excess Sharpe < EW OR net at 2x excess < 0. Source: Gemini web (K).
8. **Vol-scaled 12-1 momentum, inverse-vol weights** (cached 38 stocks + 14 ETFs; K {20,33}% x lookback {126,189,252}-21d). Kill: Sharpe diff CI LB <= 0 OR net excess at 2x < 0. Source: Gemini web (K).
9. **COT positioning, publication-date lagged** (CFTC disaggregated; 6 variants; same-universe EW). Kill: Sharpe < 0.30 OR excess vs EW < 0 AND any look-ahead audit failure (truncate/recompute test must pass first). Source: ChatGPT (K). Needs a new data pull: higher cost.
10. **Short-horizon reversal, long-only bottom quintile 2-10d** (cached, 6 variants; test 5/10/20 bp). Kill: net Sharpe < 0.25 OR excess CI UB < 0 at 10 bp. Source: ChatGPT (K). Cost-fragile prior: cost eats 5 bp x ~50 turns/yr.
Dropped: E1 PEAD (killed earlier, no PIT SUE source), E2 PIT rebuild (PROTOCOL item 8), K1 on =F (2nd contract absent), C4 (inverted + already tried), B2 yield-roll-down (no free yield series).

## 7. Unverified / caveats
- Only 3 of 15 panes pass the strict z gate; the panel is thin. Gemini web `answer` has LaTeX duplication. ChatGPT was re-harvested mid-task: I read the first ~3.8k chars of the final `answer` plus the earlier body_tail (rest of Q3, Q4, Q5); not a verbatim read of all 8767 chars.
- FRED unreachable (timeouts) at digest time: DTB3/T10Y2Y/DGS2/IR3TIB01* existence not fetch-confirmed; bond Test B uses SHY as T-bill proxy.
- Gate-code details (cumulative-sum drawdown, PERIODS_PER_YEAR 365) were taken from the briefing, not re-read in `copy_trading_validation_gate.py`.
- fmhy folder has only a raw harvest; roundA pending; mistral-large-4 (status -1), kimi-k3.1-pro (504) and step-5 are empty failures (no step-5 rerun file present).
- ETF "costs are not the cause" mechanism (0.28 Sharpe between 0 and 5 bp) not decomposed.
