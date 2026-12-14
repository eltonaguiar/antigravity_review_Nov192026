# ROUND-A DIGEST (blind strategy-proposal panel) - 2026-12-13

Read-only on inputs; this is the only file written. Inputs: `reviews/roundA/promptA_*.txt` (5 blind prompts) + `roundA/<class>/*.json`. Commodity folder re-listed at start (0 files), mid-run (8, 9, 10) and just before writing (10 files: 9 answers + nvidia kimi-k3.1-pro 542 chars/HTTP 503). A `mistral-large-4` file exists for crypto/bond/equity/forex (empty, status -1) but NOT for commodity: if a background run adds it later it will be an unread late arrival.
Method: `served` field used for model names; text hashed after lower-casing and whitespace collapse (sha1); worked examples recomputed by hand from the model's own listed inputs. Counts: 55 files = **15 kept / 28 discarded / 12 failed**.
Rule used for "CORRECT": every net figure reproduces from the model's own inputs with cost charged on turnover at the stated per-side cost (crypto 20 bp, equity 5, FX 2, bond 3, commodity 5), no same-day return on a same-day signal, and the model applies its own rule. Wrong cost basis (round-trip charged on one side, cost on no-trade days, crypto cost on equity/commodity) = INCORRECT. The `shift(1)` convention (signal at close t earns r(t+1)) is accepted.
Re-derived: Bonferroni two-sided z = Phi^-1(1 - 0.05/(2N)): N=77 -> 3.4101 (matches ROUNDB_DIGEST); N=149 -> 3.5862; **N=161 -> 3.6063**; N=221 -> 3.6878 (python `statistics.NormalDist`).

## 1. Panel table (per class; `served` name; usable = text >=1000 chars and finish=stop)

Same-backend test: **no two files have identical normalised text** (the only shared hash is the empty string, i.e. the failed files). Near-duplicates by word-trigram Jaccard (within class; all unrelated pairs 0.04-0.07): equity DeepSeek-Qwen **0.169** (same S1 and S2 titles/rules: one voice), equity Sonnet-GLM **0.101** (same PEAD S1 and numerically identical worked example: one voice), commodity Sonnet/DeepSeek/Qwen share the titles "Calendar roll pressure" and "Basis momentum term structure" with different rules (counted separately, flagged). All apinex `free/*` panes go through one gateway; freellmapi/auto served `qwen3-8-27b` (crypto, bond, equity, commodity) and `zai-org/glm-5.3-flash` (forex).

`hash` = first 6 hex of sha1; `ex` = worked-example verdict after my recomputation.

### CRYPTO (kept 4 / discarded 4 / failed 3)
| served | chars | usable | hash | ex | reason |
|---|---|---|---|---|---|
| free/claude-opus-4.6 | 6088 | Y | 5c2052 | INCORRECT | 40 bp charged on a one-side entry (per side is 20 bp); other arithmetic checks (0.0085, 0.006428) |
| free/claude-sonnet-4.6 | 4109 | Y | a79707 | CORRECT | vacuous: all five z < threshold, position 0; z values 4-dp correct; no cost shown |
| free/gemini-3.1-pro | 4482 | Y | e85160 | CORRECT | example is for S2, not S1 as asked; nets -0.0210, +0.0090 reproduce |
| free/glm-5.3 | 5138 | Y | 6e3690 | INCORRECT | picks longs A,C,D; the worst three are D,C,B (either proxy); days 4-5 flat though weekly hold |
| free/kimi-k3 | 3421 | Y | aefcbc | INCORRECT | no signal/cost computation; "net of costs" asserted; simple sum |
| free/minimax-m3 | 4953 | Y | a56c73 | CORRECT | nets 0.0030/-0.0040/-0.0020/0.0010 reproduce; cost per side right |
| free/qwen-3.8-max | 4453 | Y | 3484f2 | INCORRECT | cost 0.0020 charged on 0.5-weight changes; day-5 f=-0.0004 > -theta so w should stay 0.5, not 1.0 |
| qwen3-8-27b (freellmapi) | 9005 | Y | ef5726 | CORRECT | scratch-work leaks into answer, grid exceeds 6 then self-restricts, >800 words |
| FAILED: free/deepseek-v4-pro-0813 (4286, finish=length, example truncated), nvidia mistral-large-4 (empty, -1), nvidia kimi-k3.1-pro (empty, 503) | | N | | | |

### BOND (kept 2 / discarded 7 / failed 2)
| served | chars | usable | hash | ex | reason |
|---|---|---|---|---|---|
| free/claude-opus-4.6 | 4270 | Y | c5b104 | CORRECT | 6 bp per switch (3 bp x 2 sides x one EW swap) reproduces 0.0006/0.0019 |
| free/claude-sonnet-4.6 | 3920 | Y | 63d805 | CORRECT | returns 1.0000/-0.4950/-1.4925/-0.5051% and nets +0.97, -1.5225, +0.0707 reproduce |
| free/deepseek-v4-pro-0813 | 4856 | Y | 192e1e | INCORRECT | earns day-2 return on a day-2 signal; day-3 z=0.48 should rebalance to 50/50 |
| free/gemini-3.1-pro | 5617 | Y | 6d8815 | INCORRECT | turnover 0.5+0.1+0.1+0.7 = 1.4 not 1.30; IEF return absent (SHY return used for IEF) |
| free/glm-5.3 | 5136 | Y | 22594e | INCORRECT | 3 bp charged on no-trade days 2 and 5 |
| free/kimi-k3 | 4899 | Y | 9bc439 | INCORRECT | day-4 holds IEF 1.0 though rule gives TLT.5/IEF.5; day-3 switch cost 3 bp not 6 |
| free/minimax-m3 | 3168 | Y | 0cf61d | INCORRECT | 6 bp charged on every day incl. holds |
| free/qwen-3.8-max | 3433 | Y | fc1122 | INCORRECT | cost on a no-trade day; exit to cash assumed free |
| qwen3-8-27b (freellmapi) | 7520 | Y | b3d2eb | INCORRECT | product drops last factor (-0.0001, not -0.0002); slope series inconsistent with returns |
| FAILED: nvidia mistral-large-4 (empty), nvidia kimi-k3.1-pro (empty, 503) | | N | | | |

### EQUITY + ETF (kept 4 / discarded 5 / failed 2)
| served | chars | usable | hash | ex | reason |
|---|---|---|---|---|---|
| free/claude-opus-4.6 | 3608 | Y | e3881f | INCORRECT | day-5 entry cost omitted (0.0010); weights +1/-1 = gross 2.0 vs stated 1.0 |
| free/claude-sonnet-4.6 | 5167 | Y | b8f798 | CORRECT | 0.0115-0.0040+0.0060+0.0030-0.0020 = 0.0145 |
| free/deepseek-v4-pro-0813 | 3961 | Y | cc745d | INCORRECT | 10 bp on 0.5-weight changes; exit cost omitted; asset return contradicts stated |
| free/gemini-3.1-pro | 4171 | Y | c671e2 | CORRECT | 99.50/98.00-1 = 0.0153, -0.0005 entry, +0.0148 |
| free/glm-5.3 | 4690 | Y | bf2fe1 | CORRECT | numbers identical to Sonnet's example (same backend suspected) |
| free/kimi-k3 | 4216 | Y | f48728 | INCORRECT | crypto 10+10 bp costs on equity; short's gain given as loss |
| free/minimax-m3 | 6596 | Y | bb4108 | INCORRECT | day-1 resid: most negative is B (-0.015) but example longs D |
| free/qwen-3.8-max | 4345 | Y | 89c2e2 | INCORRECT | full flip turnover 4.0 charged as 2.0; cost on day 5 with no turnover |
| qwen3-8-27b (freellmapi) | 6004 | Y | ef5662 | CORRECT | 0.0010-0.0005 etc. reproduce |
| FAILED: nvidia mistral-large-4 (empty), nvidia kimi-k3.1-pro (empty, 504) | | N | | | |

### FOREX (kept 3 / discarded 5 / failed 3)
| served | chars | usable | hash | ex | reason |
|---|---|---|---|---|---|
| free/claude-opus-4.6 | 3848 | Y | 253323 | INCORRECT | charges 2 x 4 bp on two 0.5 weights (should be 2 bp on 1.0 notional) |
| free/claude-sonnet-4.6 | 5721 | Y | 98b50a | INCORRECT | 4 bp (round trip) at entry then exit again |
| free/deepseek-v4-pro-0813 | 6241 | Y | 816af4 | CORRECT | table cost column first wrong, self-corrected: 0.0019/-0.0008/0.0017/0.0005/-0.0013, sum 0.0020 |
| free/gemini-3.1-pro | 2634 | Y | 4c9cd0 | INCORRECT | no worked example at all |
| free/glm-5.3 | 3243 | Y | 743d88 | INCORRECT | no cost/gross calc; short earns negative when price falls |
| free/kimi-k3 | 5131 | Y | acbc64 | CORRECT | 0.0033, -0.0020, 0.0015, -0.0009 (flip = 4 bp), -0.0025; sum -0.0006 |
| free/minimax-m3 | 2921 | Y | ef6d60 | CORRECT | nets reproduce; signal/return row alignment ambiguous (flag) |
| free/qwen-3.8-max | 3101 | Y | 98d868 | INCORRECT | gap uses next-day open at close t (look-ahead) |
| FAILED: zai-org/glm-5.3-flash (freellmapi, 26658, finish=length), nvidia mistral-large-4 (empty), nvidia kimi-k3.1-pro (empty, 503) | | N | | | |

### COMMODITY + FUTURES (kept 2 / discarded 7 / failed 2)
| served | chars | usable | hash | ex | reason |
|---|---|---|---|---|---|
| free/claude-opus-4.6 | 5829 | Y | 5ed3b3 | INCORRECT | day-3 turnover 2.0 charged as 1.0; every row uses same-row returns |
| free/claude-sonnet-4.6 | 4590 | Y | 31066e | INCORRECT | narrative sum -0.0010 vs table -0.0015 |
| free/deepseek-v4-pro-0813 | 2817 | Y | f75dcd | INCORRECT | 10 bp round trip charged at entry and exit again |
| free/gemini-3.1-pro | 3538 | Y | e17711 | INCORRECT | 20 bp crypto cost; flat day earns return; 0.0210-0.0020 shown wrong |
| free/glm-5.3 | 6000 | Y | ea498e | INCORRECT | 10 bp on a two-leg change of 1/6 weights (~3 bp) |
| free/kimi-k3 | 4701 | Y | df58c7 | CORRECT | round trip 10 bp charged once; -0.0030, 0, +0.0020, 0, -0.0020 |
| free/minimax-m3 | 5634 | Y | 1e828c | CORRECT | 0.0065/-0.0040/0.0020/0.0055/-0.0020 = 0.0080 |
| free/qwen-3.8-max | 4155 | Y | afa683 | INCORRECT | day-4 return omitted from a "5-day" sum; long the most-contango names, opposite to its own rationale |
| qwen3-8-27b (freellmapi) | 4945 | Y | 2795fb | INCORRECT | "L=2" momentum computed with L=1 on day 2 |
| FAILED: nvidia kimi-k3.1-pro (empty, 503), nvidia mistral-large-4 (empty, -1) | | N | | | |

## 2. Echo / inversion test

- **Prompt-constant echo** (a number from constraints 7/8 or the cost line used as the kill bar, not a finding): DeepSeek crypto S3 (Sharpe<1.0, ruin>0.05); GLM crypto S3 (PF<1.30, n>=100); Gemini crypto S1 (positive excess in <3/4 folds); Gemini equity S2 (PF<1.30 n>=100); Sonnet bond S2/S3 (Sharpe<1.0, PF<=1.30, DSR<0.95); Kimi bond S3 ("<100 decisions"); Kimi/DeepSeek/Minimax/Qwen kills quoting "EW maxDD+5pp". These are accepted as bars only where the direction is right; none is evidence. Cost echoes that corrupted answers: Kimi equity (crypto 10+10 bp), Gemini commodity (20 bp/side). Both already discarded.
- **Inverted signal** (rule trades opposite to its stated rationale): Qwen commodity S1 (long the most-contango names, rationale says long backwardation); Gemini commodity S3 (+1 when contango, -1 when backwardated, rationale says contango bleeds); Gemini commodity S1 "term-structure momentum" is plain 12m TSMOM (a tried family). **Discarded.** Minimax crypto S1: rule stands aside when basis is rich while the rationale says rich basis pays the long-spot holder: kept only the rule (contrarian crowding), rationale text dropped.
- **Kill rule direction.** No kill rule fires when results are BETTER. Defective ones (discard the rule, keep the idea): GLM FX S1 ("<0 for 10 consecutive folds": only 4-5 folds exist, can never fire); GLM FX S2 ("trade duration >45 d and turnover <10%": behavioural, not performance); Minimax commodity S2 ("sign of conditional mean not negative": no numeric bar); Opus bond S1 ("Sharpe diff < -0.10 abandon" vs "must exceed +0.10 or die": two incompatible bars, the stricter +0.10 is used); GLM crypto S2 ("< EW-0.10" vs "must be >= EW+0.10", same defect); Opus FX S2 ("CI includes zero in fold 1": fires on any noise, effectively always). Absolute-only kills (Sonnet crypto "total return<0", Kimi crypto S1 same) have the right direction but no benchmark.
- **Figure copied as a finding**: none of the 15 kept answers states a measured result; all numbers are made-up examples. Rationale claims of "documented" anomalies (low-vol in crypto, PEAD, carry) are priors, not findings.

## 3. Idea inventory (clusters of near-duplicates)

Legend: K = kept model(s) that proposed it (name = `served`), D = proposed only by discarded models (leads, weight 0.5 in the ranking), indep = number of independent kept voices (Sonnet+GLM equity counted as 1 where they share the same text). Tried = checked against `HYPOTHESES.md` in `crypto`, `crypto/round2_funding`, `bond`, `bond/round2`, `commodity_futures`, `commodity_futures/round2`, `forex`, `forex/round2`, `equity_etf`, `equity_etf/round2`, `cot`. **All cached price files are close-only (columns date,close[,adjclose]; equity cache is adj close only): no open, high, low or volume anywhere**, which makes every gap, ATR, range, volume and open-interest idea NEEDS-NEW-DATA. Cached FRED: DTB3, DGS3MO, DGS10, 8 x IR3TIB01 (3m rates), 7 DEX spot series; **DGS2 is not cached**.

### CRYPTO (data: `crypto/{BTC,ETH,BNB,XRP,ADA,LTC,LINK,TRX,DOGE,SOL}USDT_1d.csv`; `crypto/round2_funding/<SYM>_{funding,perp_8h,spot_8h}.csv`)
| ID | Idea / exact rule | Grid | Data | K (indep) / D | Tried? | Verdict |
|---|---|---|---|---|---|---|
| CR1 | **Low-vol selection**: month/week-end close, hold EW the bottom-k of 10 by trailing-W-day daily-return std, rest cash | k{3,5} x W{30,60}; auto: bottom 30%, W{20,40}, daily/weekly | cached 1d closes | K: Gemini (monthly, k{3,5}, W{30,60}), qwen3-8-27b (bottom 30%) = 2 / D: Opus (L/S beta-neutral), DeepSeek (K{3,5}), Qwen = 3 | No (vol-targeted EW is sizing, not selection) | FEASIBLE-NOW. Gemini cites Liu-Tsyvinski "Risks and Returns of Cryptocurrency": paper EXISTS (crossref: Liu, Tsyvinski, 2018), the low-vol claim attributed to it is UNVERIFIED |
| CR2 | **Funding/basis crowding gate**: daily, per symbol f = L-day mean of 8h funding settled before the bar; weight 0.5/10 if f > own expanding quantile q else 1/10 | q{70,80,90} x L{3,7} (Gemini S2) | cached funding + spot | K: Gemini = 1 / D: Qwen (basis 7d mean > theta -> cash) | Round-2 used funding only for delta-neutral carry (V3 threshold gate, V4 top-3): different position (spot-only) | FEASIBLE-NOW |
| CR3 | **Low-funding / low-basis tilt**: weekly, hold EW k pairs with lowest 7d mean funding, or lowest z of perp/spot-1 | k{3,5} x signal{funding 7d, funding 14d, basis 7d} | cached funding, perp_8h, spot_8h (Minimax's `premiumIndex` endpoint is live-only; use the cached 8h bars) | K: Minimax (basis z, k{2,3,5}), qwen3-8-27b (bottom 30% funding, 7d/14d) = 2 / D: Opus argues the OPPOSITE sign (weights proportional to positive funding), Kimi (short high funding, needs shorts) | No | FEASIBLE-NOW. Sign conflict K vs Opus(D): pre-register the contrarian sign, report the other as a sensitivity |
| CR4 | Short-horizon reversal, long-only: weekly, hold bottom-k by 5-7d return, or z-score dip (z<-2 vs SMA20) | lookback{3,5,7,10} x k{2,3} | cached closes | K: Sonnet (z<-2 dip, also shorts) = 1 / D: DeepSeek, GLM, Kimi(RSI) = 3 | Not in crypto (momentum 30/60/90 tried; reversal is opposite horizon and sign) | FEASIBLE-NOW; cost-fragile (20 bp/side) |
| CR5 | Overnight/weekend gap reversal (open_t vs close_t-1, z>2 / Friday-gated) | z{1.5,2,2.5} x hold{1,2} | needs OPEN | K: Minimax (Friday-gated) = 1 / D: Opus, GLM, Qwen(uses close-close) = 3 | No | NEEDS-NEW-DATA and INFEASIBLE(premise): Binance trades 24/7, daily open is the first print of the UTC day and equals the prior close within a tick; Opus and Minimax both concede stale opens |
| CR6 | Stablecoin-premium gate + 7d momentum (premium = USDCUSDT-1) | k{3,5} x 7d/14d x thr | USDCUSDT klines (BUSD delisted) | K: Gemini = 1 | 7d momentum is a variant of tried cross-sectional momentum | NEEDS-NEW-DATA; premium |.002| triggers a handful of times (Gemini admits 2-3 crash events) |
| CR7 | Volume-share divergence (long lowest vol-share) | k{2,3,5} x 10/20d | needs volume | K: Minimax (admits it is a repackaged reversal) | partly CR4 | NEEDS-NEW-DATA |
| CR8 | Exchange net-flow / order-book imbalance | | Glassnode/CryptoQuant paid; Binance depth has no history | K: qwen3-8-27b | No | INFEASIBLE (no free history) |
| CR9 | BTC dominance rotation | SMA{10,20,40} | CoinGecko /global is current-only | D: GLM | partly BTC-regime (V21-22) | INFEASIBLE (no free dominance history) |
| CR10 | Vol-spike short / vol-percentile cash gate on EW | pctile{85,90,95} x {5,10}d | cached | K: Sonnet (short version) | V09-11 vol-target, V18-20 drawdown, V21-22 BTC regime | DUPLICATE (long-only version = tried family); short version breaks no-short rule |
| CR11 | "Carry-roll slope" filter (forward rate vs spot per pair) | | no forward curve per spot pair | K: Sonnet | | INFEASIBLE (ill-defined; spot USDT pairs have no forward) |
| CR12 | Cross-venue / RSI / volume-breakout (Kimi S1,S2) | | cached/volume | D: Kimi | trend/mean-reversion families | not pursued (D, thin) |

### EQUITY + ETF (data: `equity_etf/cache/*.csv`, 52 files: 38 stocks + SPY QQQ IWM EFA EEM XLF XLE XLK XLV XLU XLP XLY TLT GLD SHY; adj close only; `data_fred/DTB3.csv`)
| ID | Idea / exact rule | Grid | Data | K (indep) / D | Tried? | Verdict |
|---|---|---|---|---|---|---|
| EQ1 | **Low-vol / low-beta selection** (long-only): month-end, hold EW bottom tercile/quintile by 60-120d vol (or 250d beta vs EW) | W{60,120} x metric{vol,beta} (Gemini 6); Sonnet quarterly tercile with quality; GLM ETF sleeve top-5 of -vol60 | cached adj close (price part). Quality = ROE, D/E needs SEC EDGAR companyfacts (verified 200, no key) | K: Sonnet, Gemini, GLM (Sonnet+GLM may be one backend, so 2-3 indep) / D: DeepSeek (idio-vol), Qwen (exclude top IVOL decile), Opus (L/S) = 3 | Inverse-vol scaled EW is sizing; selection untried | FEASIBLE-NOW (price-only); quality leg NEEDS-NEW-DATA |
| EQ2 | PEAD: SUE (EPS - EPS 4q ago)/std over 8q, top decile long, hold 20-60d from the day after release | thr{0.75,1,1.5} x hold{10,20,60}; Sonnet drift window{20,40,60} | EDGAR companyfacts (`data.sec.gov`, 200 verified) give EPS facts with `filed` dates; 10-Q filing lags the earnings release by days to weeks, so an 8-K Item 2.02 date feed is needed for the true event day | K: Sonnet+GLM (one voice), qwen3-8-27b = 2 / D: Opus, Minimax, Kimi(reversal) = 3 | **Tried-killed externally** (ROUNDB_DIGEST: eq1_pead_backtest FAIL, IS Sharpe -0.02); free PIT consensus does not exist, only the seasonal-random-walk SUE | NEEDS-NEW-DATA (EDGAR pull of 38 CIKs); low prior, mega caps show little drift |
| EQ3 | Short-horizon reversal (weekly bottom decile/quintile, volume-shock conditional) | lookback{3,5,10} x hold{3,5}; GLM volz{1,1.5,2} x r5{-3,-5%} | closes cached; volume NOT cached | K: Sonnet, Gemini, GLM, qwen3-8-27b = 4 | **DUPLICATE**: round 2 variants 5-10 (REV_raw/f10/f7, COMBO) with a price-only proxy of the volume filter | DUPLICATE (only GLM's true volume-shock filter is new: NEEDS-NEW-DATA) |
| EQ4 | Gap-continuation PEAD proxy (|gap|>2 sigma and volume>2x median, hold 10d) | 1.5-2.5 sigma x {5,10}d | needs open, volume | K: Gemini = 1 | No | NEEDS-NEW-DATA |
| EQ5 | ETF sector rotation (momentum/vol top-3, weekly) | L{60,120} x K{2,3,4} | cached | K: qwen3-8-27b / D: DeepSeek, Qwen, Opus (identical texts) | 12-1, dual momentum, cross-sectional momentum tried | DUPLICATE (trivial variant) |
| EQ6 | ETF creation/redemption flow | | issuer shares-outstanding CSVs, no unified API | D: Minimax | No | NEEDS-NEW-DATA (heavy); not pursued |
| EQ7 | Earnings-momentum reversal / quality-momentum L/S (Kimi S1,S3) | | needs shorts, fundamentals | D: Kimi | | not pursued |

### FOREX (data: `forex/data/DEX{USEU,USUK,JPUS,USAL,USNZ,CAUS,SZUS}.csv`; `forex/round2/data/IR3TIB01*M156N.csv`)
| ID | Idea / exact rule | Grid | Data | K (indep) / D | Tried? | Verdict |
|---|---|---|---|---|---|---|
| FX1 | Rate-differential carry (L/S top-3/bottom-3 by differential) | lag, legs | cached 3m rates | K: DeepSeek (cites Fama 1984, Lustig-Roussanov-Verdelhan) / D: Opus, Sonnet, Gemini, Qwen, Minimax | **DUPLICATE: forex/round2 (11 variants)** | DUPLICATE |
| FX2 | **Compression-then-breakout**: long if close > max of prior N closes and range-compression ratio < thr, short on the mirror; exit on opposite or 10d timeout | thr{0.6,0.7,0.8} x N{10,20} (DeepSeek) | needs OHLC for the stated range metric; a close-only proxy (std/mean of abs daily return over 20d; half-normal value 0.756, so 0.6-0.8 straddles the median) is computable | K: DeepSeek, Kimi (Donchian 20/55 + compression), Minimax (1.5-sigma band) = 3 / D: Gemini (ATR band) | TSMOM sign tried; Donchian untried in FX; compression gate is the new part. Overlap with TSM_21/63 must be reported | FEASIBLE-NOW only with the close-only proxy (stated deviation) |
| FX3 | **Cross-sectional skewness**: month-end, long the 2-3 most negative 252d-skew currencies, short the most positive | lookback{126,252,504} x legs{2,3} | cached DEX + rates for accrual | K: DeepSeek (cites Brunnermeier-Nagel-Pedersen 2008, Menkhoff et al. 2012: both EXIST) = 1 | No | FEASIBLE-NOW; negative-skew currencies are mostly high-carry ones: must include accrual and report correlation with round-2 CARRY_LS |
| FX4 | Cross-sectional 5d reversal (L/S bottom3/top3, daily re-rank) | lookback{3,5,7,10} x {eq, inv-vol} | cached | K: Kimi (admits it likely fails 2x cost) = 1 | XSM 21/63/252 tried (different horizon and sign) | FEASIBLE-NOW; cost-fragile |
| FX5 | USD-basket momentum (all 7 pairs follow 63d DXY proxy) | 21-252d | cached | K: Kimi | **DUPLICATE** TSM/XSM family | DUPLICATE |
| FX6 | Change in 10y real-rate differential (sign of 21d change, EURUSD) | 5-126d | foreign 10y yields not cached (FRED OECD long-rate series are monthly; DGS10 only for US) | K: Minimax / D: Opus | Differential LEVEL carry done; change-in-differential untried | NEEDS-NEW-DATA |
| FX7 | Minimax "FX carry slope" = 21d cross-sectional momentum | | | K: Minimax | **DUPLICATE** (XSM_21), mislabelled | DUPLICATE |
| FX8 | Overnight gap reversal (Qwen, Sonnet) / REER mean reversion (Gemini, BIS) | | FRED noon fix has one price per day, no gap; BIS REER monthly | D | | INFEASIBLE (no gap in a single daily fix; Qwen's gap uses the next open = look-ahead); REER NEEDS-NEW-DATA |

### BOND (data: `bond/{SHY,IEF,TLT,AGG,LQD,HYG,TIP,MUB,EMB,BND}.csv`, adjclose; `bond/round2/DTB3.csv`, `DGS10.csv`, `data_fred/DGS3MO.csv`)
| ID | Idea / exact rule | Grid | Data | K (indep) / D | Tried? | Verdict |
|---|---|---|---|---|---|---|
| BD1 | Curve-slope-conditioned duration (DGS10-DGS2 >= theta -> long duration basket, else short duration + credit; or TLT-SHY percentile) | theta{0.10..0.50} | DGS10 + DTB3/DGS3MO cached; DGS2 NOT cached | K: Opus (FRED), Sonnet (TLT-SHY price difference: not scale-free, ill-posed) = 2 / D: DeepSeek, Gemini, GLM, Kimi, Qwen, Minimax, qwen3-8-27b = 7 | **DUPLICATE: bond/round2 variant 15 TERMSPREAD (DGS10-DTB3 > 0 -> IEF/TLT else T-bill)** | DUPLICATE (theta and "falling" condition are minor ablations) |
| BD2 | Skip FOMC and CPI event days (cash that day) | 6 skip sets | FOMC calendar (federalreserve.gov) and BLS CPI schedule: pages not fetched, manual list | K: Opus = 1 | No | NEEDS-NEW-DATA (small); 8-9% of days removed, so any Sharpe change is tiny against bootstrap noise; claim "removes variance without drift" is unverified |
| BD3 | FRED OAS (BAMLH0A0HYM2) z-score regime: stress -> Treasuries, else HYG/LQD/EMB | z{126,252,504} x thr{1,1.5} | FRED BAML OAS not cached; ICE history on FRED is licence-limited (UNVERIFIED) | K: Opus = 1 | **DUPLICATE** (round-1 CREDIT HYG/IEF regime) | DUPLICATE; data risk |
| BD4 | **TIP/IEF breakeven relative value**: z of log(TIP/IEF) over W; MR sign: z<-1 -> TIP, z>1 -> IEF/SHY; MOM sign reversed | W{60,126,252} x sign | cached TIP, IEF, SHY, DTB3 | K: Sonnet (z-score MR, price difference form) = 1 / D: DeepSeek proposes the OPPOSITE sign (63d momentum), Qwen(TLT-TIP) | No | FEASIBLE-NOW (log ratio, not Sonnet's price difference); pre-register both signs |
| BD5 | HYG/LQD log-ratio z-score: z>1.5 -> LQD, z<-1.5 -> HYG (MR) | z{1,1.5,2} x W{126,252} | cached | D: DeepSeek, GLM | Partly tried (HYG/IEF trend switch) | FEASIBLE-NOW; D only, sign conflicts with Opus' OAS regime |
| BD6 | Cross-sectional roll/carry or momentum/vol top-2 | | | D: Gemini, GLM, Minimax | **DUPLICATE** XSMOM | DUPLICATE |
| BD7 | Month-end flow reversal (MUB/TLT) ; HYG/TLT vol-ratio gate; AGG-vol filter; CPI-surprise switch (CPIAUCSL vintages) | | cached / ALFRED vintages | D: Kimi, Kimi, Minimax, Gemini | vol filter = tried VOLTGT family | not pursued (D; CPI needs vintage data) |

### COMMODITY + FUTURES (data: `commodity_futures/cache_*.csv` = 8 ETFs + 11 =F; close + adjclose)
| ID | Idea / exact rule | Grid | Data | K (indep) / D | Tried? | Verdict |
|---|---|---|---|---|---|---|
| CM1 | Roll-yield / term-structure carry: slope = (front-second)/second, rank, long backwardated (L/S in 9 of 9 answers) or z-score mean-reversion (Kimi) | many | needs the SECOND contract: Yahoo `=F` is a single spliced front series (our cache has only close/adjclose); no free historical per-contract source verified (CME settlements not scriptable, Stooq JS-gated) | K: Kimi, Minimax = 2 / D: Opus, Sonnet, DeepSeek, GLM, Qwen, Gemini(inverted), qwen3-8-27b = 7 | Untried (round-1 notes carry missing from unadjusted splice) | NEEDS-NEW-DATA; strongest model consensus in the panel but not runnable; Minimax itself warns the spliced series makes the signal circular |
| CM2 | EIA inventory surprise: z = (weekly stock - median same-week prior 5y)/MAD, build above norm -> cut exposure, hold 5d | lookback{3y,5y} x hold{3,5,10} | EIA weekly crude stocks WCESTUS1 and NG storage NW2_EPG0_SWO_R48_BCF: both pages return 200 (verified); needs release dates (Wed 10:30 ET crude, Thu gas); prices CL=F, NG=F, USO, UNG cached | K: Minimax = 1 | No | NEEDS-NEW-DATA (2 EIA CSV pulls); only 4 instruments, so benchmark is EW of those |
| CM3 | Futures vs ETF basis (log(CL=F/USO) z-score, convergence) | z{.5,1} x 10-40d | cached, but USO changed structure and reverse-split, ratio is non-stationary | K: Kimi / D: Sonnet, DeepSeek, Qwen | No | INFEASIBLE-ish (level ratio of ETF to continuous future drifts with splits and roll drag; Kimi concedes) |
| CM4 | Overnight vs intraday ETF decomposition; overnight gap reversal on futures | 10-60d | needs OPEN | K: Minimax, Kimi / D: DeepSeek, Opus | No | NEEDS-NEW-DATA; futures gap contaminated by unadjusted roll jumps |
| CM5 | **Cross-sectional low-vol tilt** (long bottom tercile by 20-60d vol, monthly) | W{10,20,60} x {monthly,quarterly} | cached futures/ETF closes | D: GLM (L/S) = 0.5 | No | FEASIBLE-NOW (long-only variant); cross-class replication of CR1/EQ1 |
| CM6 | Relative mean-reversion of ETF vs PDBC; seasonality; OI divergence; calendar roll pressure (short before roll) | | OI/roll calendar not free | D: Opus, Gemini, Qwen, Sonnet | | INFEASIBLE/NEEDS-NEW-DATA (OI and roll calendars); not pursued |

Verification notes: named papers checked by title via crossref: "Risks and Returns of Cryptocurrency" (Liu, Tsyvinski) EXISTS; "Common Risk Factors in Currency Markets" (Lustig, Roussanov, Verdelhan) EXISTS; "Forward and spot exchange rates" (Fama, J. Monetary Econ. 1984) EXISTS; "Carry Trades and Global Foreign Exchange Volatility" (Menkhoff, Sarno, Schmeling, Schrimpf, JF 2012) EXISTS; "Carry Trades and Currency Crashes" (Brunnermeier, Nagel, Pedersen, 2008) EXISTS; "Bid-ask spreads and volatility in the foreign exchange market" (Bollerslev, Melvin 1994) EXISTS but is about bid-ask spreads, not "FX volatility persistence" as DeepSeek says (mis-description, not fabrication). **FABRICATED: none.** No repo was named by any model, so `gh api` was not needed. Datasets: Binance `fapi/v1/fundingRate` and `api/v3/klines` HTTP 200; SEC EDGAR companyfacts 200; EIA pages 200; FRED series cached. Not verified: BIS REER, FOMC/BLS calendars, ICE OAS licence status, FRED OECD long-rate IDs. ROUNDB_fmhy SUMMARY/solar/google-aimode answer the earlier method-critique prompt (z of Bonferroni), not strategy ideas, so they add no independent opinion on these topics and were not used.
Counts (40 inventory rows): **FEASIBLE-NOW 11** (CR1-CR4, EQ1, FX2 with proxy, FX3, FX4, BD4, BD5, CM5), NEEDS-NEW-DATA 10 (CR6, CR7, EQ2, EQ4, EQ6, FX6, BD2, CM1, CM2, CM4), INFEASIBLE 7 (CR5, CR8, CR9, CR11, FX8, CM3, CM6), DUPLICATE-of-tried 9 (CR10, EQ3, EQ5, FX1, FX5, FX7, BD1, BD3, BD6), not rated (thin D-only) 3 (CR12, EQ7, BD7).

## 4. ROUND-3 SHORTLIST (<=12; ranked by score = support x feasibility)

Score = (independent kept voices + 0.5 x discarded voices) x feasibility (1.0 cached, 0.8 cached with a stated proxy, 0.6 light new data, 0.4 heavy new data). Cheapness = cached and a few lines of code. Every hypothesis: signal at close t, trade/earn from close t+1, 1x and 2x cost, same-universe EW benchmark with the class's own costs, expanding walk-forward 5 folds with 21d embargo, block-bootstrap 2000 resamples, one variant chosen on train net Sharpe. "Kill" = bar below which the idea is dropped; it fires when the result is WORSE. Directions checked.

| # | Hypothesis (pre-registrable one-liner: exact rule) | Grid (<=6) | Cost view | Kill rule (fires when WORSE) | Support x feas = score | Data (RUN NOW? exact files) |
|---|---|---|---|---|---|---|
| R3-01 | **EQ low-vol/low-beta**: month-end, hold EW the lowest-vol (or lowest 250d-beta vs EW) q of the 38 stocks, fully invested | {vol60,vol120,beta250} x q{20%,33%} | ~12 rebal/yr, 30% turnover = ~2%/yr at 5 bp; survives 2x | OOS net Sharpe minus monthly-rebalanced-EW Sharpe < +0.10, OR maxDD > EW+5pp, OR 2x-cost net return < EW | (3 K + 0.5x3) x 1.0 = 4.5 -> **4.5** | **YES**: `equity_etf/cache/{AAPL,ABT,AMZN,BA,BAC,C,CAT,COP,COST,CSCO,CVX,DIS,GE,GOOGL,GS,HD,HON,INTC,JNJ,JPM,KO,LLY,MCD,MRK,MSFT,NKE,NVDA,ORCL,PEP,PFE,PG,T,UNH,UPS,VZ,WFC,WMT,XOM}.csv` (38) |
| R3-02 | **CR low-vol**: month-start, hold EW the k lowest-W-day-vol of 10 pairs, rest T-bill | k{3,5} x W{30,60,90} | ~12 rebal x k=3-5, 20 bp/side: ~1-2%/yr; 2x ok | net Sharpe minus EW-B&H (20 bp entry) < +0.10, OR maxDD > EW+5pp (EW drawdown is ~75%, so this bar is lenient: also require maxDD < 55%), OR 2x-cost return < EW | (2 K + 0.5x3) x 1.0 = **3.5** | **YES**: `crypto/{BTC,ETH,BNB,XRP,ADA,LTC,LINK,TRX,DOGE,SOL}USDT_1d.csv` + `data_fred/DTB3.csv` |
| R3-03 | **FX compression breakout** (close-only proxy): sign +1 if close > max of prior N closes and 20d std/mean of abs daily return < thr, -1 on mirror, flat otherwise, exit on opposite signal or 10d timeout; 1/10 per pair | thr{0.6,0.7,0.8} x N{10,20} | ~40-80 round trips/yr x 4 bp = 2-3%/yr; survives 2x only if edge >4 bp/trade | net Sharpe minus EW(10 pairs) < +0.10 in pooled OOS, OR positive excess in < 3 of 5 folds, OR 2x-cost Sharpe diff < 0; also report correlation to TSM_21/63 | (3 K + 0.5x1) x 0.8 = **2.8** | **YES** (proxy; stated deviation from the OHLC range): `forex/data/DEX{USEU,USUK,JPUS,USAL,USNZ,CAUS,SZUS}.csv` (crosses synthesised as in `forex/run.py`) |
| R3-04 | **CR low-funding/basis tilt**: weekly (Mon 00:00 UTC), hold EW k pairs with lowest 7d/14d mean 8h funding, or lowest 7d-mean (perp/spot-1); rest T-bill | k{3,5} x {fund7d, fund14d, basis7d} | ~52 rebal x k; ~3-5%/yr at 20 bp; marginal at 2x (state it) | net Sharpe minus EW < +0.10, OR 2x-cost net return < EW; sign sensitivity (opposite sign) reported but not a pass route | (2 K + 0.5x1) x 1.0 = **2.5** -> rank 4 (ties near 2.0 below) | **YES**: `crypto/round2_funding/{BTC,ETH,BNB,XRP,ADA,LTC,LINK,TRX,DOGE,SOL}_{funding,perp_8h,spot_8h}.csv` |
| R3-05 | **CR short-horizon reversal, long-only**: weekly, hold EW bottom-k of 10 by r(L) (L-day return), or buy z<-2 dip vs SMA20 with 5d hold | L{5,7,10} x k{2,3} (6) | ~50 rebal; 20 bp x ~100% two-way = 4-5%/yr drag: likely dies at 2x | net Sharpe minus EW < +0.10, OR net return at 2x < EW | (1 K + 0.5x3) x 1.0 = **2.5** | **YES**: crypto 1d closes as R3-02 |
| R3-06 | **CR funding-crowding gate**: daily, per symbol weight 0.05 instead of 0.10 when its L-day mean funding > own expanding q-quantile (min 180d), else 0.10 | q{70,80,90} x L{3,7} | ~10-15 switches/yr x half book: ~1-2%/yr; 2x ok | net Sharpe minus EW-B&H < +0.10 OR maxDD > EW+5pp (EW DD ~75%, require also strategy maxDD < EW maxDD) | (1 K + 0.5x1) x 1.0 = **1.5** | **YES**: `crypto/round2_funding/*_funding.csv` + `crypto/*USDT_1d.csv` |
| R3-07 | **BD TIP/IEF breakeven RV** sleeve {TIP,IEF,SHY}: z of log(adjTIP/adjIEF) over W; MR: z<-1 TIP 100%, z>+1 IEF 100%, else EW; MOM = signs reversed; cash/empty = T-bill | W{60,126,252} x sign{MR,MOM} | ~4-8 switches/yr x 6 bp = tiny; 2x ok | sleeve net Sharpe minus monthly-rebalanced EW(TIP,IEF,SHY) with 3 bp < +0.10, OR excess return negative in >= 3 of 5 folds | (1 K + 0.5x1) x 1.0 = **1.5** | **YES**: `bond/{TIP,IEF,SHY}.csv`, `bond/round2/DTB3.csv` |
| R3-08 | **EQ PEAD (EDGAR SUE)**: on first trading day after an 8-K Item 2.02 date, SUE=(EPS_q-EPS_q-4)/std(last 8 y/y changes); top quintile long EW for H days | thr{0.75,1,1.5} x H{20,60} | ~150 round trips/yr x 10 bp; survives 2x if drift > 2%/20d | net Sharpe minus monthly-EW < +0.10 OR hit-rate of long leg < 0.50 on >= 100 events | (2 K + 0.5x3) x 0.4 = **1.4** | NO: needs EDGAR companyfacts + submissions for 38 CIKs (`https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, UA header); prior attempt `eq1_pead_backtest` already FAILED externally |
| R3-09 | **FX cross-sectional skewness**: month-end, long the 2 most negative 252d-skew currencies, short the 2 most positive, with rate accrual | lookback{126,252,504} x legs{2,3} | monthly, ~24-48 trades x 4 bp = 1-2%/yr; 2x ok | excess-over-cash Sharpe minus accruing-EW Sharpe < +0.10 (benchmark per `forex/round2/HYPOTHESES.md`) OR CI lower bound <= 0 | (1 K + 0) x 1.0 = **1.0** | **YES**: `forex/data/DEX*.csv`, `forex/round2/data/IR3TIB01{US,EZ,GB,JP,AU,NZ,CA,CH}M156N.csv` |
| R3-10 | **FX cross-sectional 5d reversal**: re-rank every 3 days, long bottom-3 / short top-3 pairs by r5, 1/6 each | L{3,5,7,10} x rerank{1,3}d (6) | ~120+ round trips/yr x 4 bp = 5%+; Kimi expects 2x fail | net Sharpe minus EW < +0.10 OR 2x-cost Sharpe < 0 | (1 K) x 1.0 = **1.0** | **YES**: FX DEX files as R3-03 |
| R3-11 | **CM EIA inventory gate** (long-only): after Wed (crude) / Thu (gas) release, z=(stock-5y same-week median)/MAD; exposure = 1 - clip(max(z,0)/2,0,1) in CL=F/USO (crude), NG=F/UNG (gas) for 5d | lookback{3y,5y} x hold{3,5,10} | ~52 releases; 5 bp x ~50-100 trades = 2-5%/yr; marginal at 2x | sleeve net Sharpe minus EW of the same 4 instruments < +0.10, OR mean next-5d return after z>1 >= mean after z<-1 (sign fails) | (1 K) x 0.6 = **0.6** | NO (light): EIA series WCESTUS1 and NW2_EPG0_SWO_R48_BCF (pages verified 200); prices cached `commodity_futures/cache_{CL_F,NG_F,USO,UNG}.csv` |
| R3-12 | **CM low-vol tilt**: month-end, hold EW bottom-tercile by W-day vol of the 8 ETFs (or 11 futures), rest T-bill | W{10,20,60} x {monthly,quarterly} | ~12 rebal x 3 names = ~1%/yr; 2x ok | net Sharpe minus monthly-rebalanced EW < +0.10 OR maxDD > EW+5pp | (0 K + 0.5x1) x 1.0 = **0.5** | **YES**: `commodity_futures/cache_{GLD,SLV,USO,UNG,DBA,DBB,CPER,PDBC}.csv` (+ 11 `cache_*_F.csv`); `data_fred/DTB3.csv` |

Order shown is by score: 4.5, 3.5, 2.8, 2.5, 2.5, 1.5, 1.5, 1.4, 1.0, 1.0, 0.6, 0.5 (R3-04 and R3-05 tie; R3-04 has two kept voices). **Runnable with data already cached: 10 of 12 (R3-01..07, 09, 10, 12)**; R3-03 needs the stated close-only proxy; R3-08 and R3-11 need new fetches.
Not shortlisted although well supported: CM1 roll-yield carry (9/9 models, no second-contract data), EQ3 reversal and FX1 carry (already done in round 2), BD1 slope (duplicate of round-2 variant 15), CR5/EQ4/CM4 gap ideas (need OHLC; crypto has no session gap).
Cross-class pattern worth a single decision: R3-01, R3-02, R3-12 are the same hypothesis (low-vol selection) in three classes; pre-register them as one family and report the family p once, otherwise N is inflated by repeats of one idea.

### Program-wide multiplicity
Trials so far: 77 (round 1) + 17 + 19 + 10 + 11 + 7 + 8 = **149** (re-added: 77+17=94, +19=113, +10=123, +11=134, +7=141, +8=149). Adding 12 round-3 hypotheses: N = 161. Bonferroni two-sided FWER 0.05: per-trial two-sided p = 0.05/161 = 3.11e-4; z = Phi^-1(1 - 0.05/322) = **3.61** (3.6063; 149 alone gives 3.59, N=77 gives 3.41). If each hypothesis is counted by its grid (up to 6 variants each, 72 max), N = 221 and z = 3.69.
Implication: from the standard errors implied by earlier CIs (ETF [-0.50,-0.10]: SE ~0.10; bond [-0.246,+0.340]: SE ~0.15 Sharpe points) a round-3 result must beat the EW Sharpe by about 3.61 x 0.10-0.15 = **0.36-0.54 Sharpe** to be significant at the program level, versus 0.20-0.29 at the uncorrected 1.96. The ETF "significantly worse" result (z -2.96) already fails 3.41. Consequently a round-3 pass at the protocol's 95% CI is at most a CANDIDATE and must be labelled exploratory; a claim of significance needs |z| >= 3.61 on the OOS Sharpe difference (or a single pre-registered family with its own N). No result below that can change a verdict.

## 5. Unverified / caveats
- Worked-example grading is mine (hand recomputation); the cost-basis rule discards 28 of 43 usable answers, including some with sound strategies (Opus crypto/bond/FX, Gemini bond). Their ideas appear as D leads, weighted 0.5.
- `served` names are what the gateway returned, not independently confirmed backends; "same backend" is inferred from text only (no identical hashes; two high-overlap pairs).
- Kill-rule bars in the shortlist (+0.10 Sharpe, maxDD+5pp) are my pre-registration choices from the panel's most common bars, not measured.
- Unverified named items: BIS REER, FOMC/BLS calendars, ICE OAS licence/history on FRED, FRED OECD long-rate IDs; EIA series IDs are verified only as pages returning 200; the claim that Liu-Tsyvinski reports a low-vol effect.
- Crypto EW drawdown (~75%) cited from memory of crypto history, not recomputed here; recompute before fixing R3-02/R3-06 drawdown bars.
- Late arrivals: any file appearing after the final re-list (55 files) is not read.
