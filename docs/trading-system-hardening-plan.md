# Trading System Hardening Plan — To Pass The Next Review

**Date:** 2026-12-06  
**Source pages audited (all fetched 2026-12-06):**
- Strategy Hub merged: https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html
- r9 gates / DSR: https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html
- Pick audit (re-computation): https://eltonaguiar.github.io/antigravity_review_Nov192026/audit.html
- Forward progress: https://eltonaguiar.github.io/antigravity_review_Nov192026/forward_progress.html
- Pick tracker (non-cheating forward): https://eltonaguiar.github.io/antigravity_review_Nov192026/tracker.html
- Best picks / endorsements: https://eltonaguiar.github.io/antigravity_review_Nov192026/best-picks.html
- Asset-class ranking: https://eltonaguiar.github.io/antigravity_review_Nov192026/asset-class-ranking.html
- Budget plan: https://eltonaguiar.github.io/antigravity_review_Nov192026/budget-plan.html
- Main picks & accountability (live picks): https://eltonaguiar.github.io/antigravity_review_Nov192026/

**Paper only — no orders, no capital, not investment advice.** This is a research hardening plan, not a recommendation to trade.

---

## 1. Verdict in one page

| Question | Answer with evidence |
|---|---|
| Any PROVEN / FORWARD strategy? | **0 PROVEN, 0 FORWARD** out of 296 tracked, 79,440 closed trades. 74-79 CANDIDATE, 84 ELIMINATED, 34 BLOCKED_ON_DATA, 65-70 ACCUMULATING, 22 OBSERVE. Authorised capital: $0. [strategies_merged.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html) |
| Any pass DSR / multiple-testing? | **8/164 pass DSR ≥0.95 at class-N, 1 at N=46, 0 at N=100.** 0 deployable. [strategies_audit.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html) |
| Any pass Top-10 / baseline audit? | **0 of 10 promotable, 0 of 4 baseline-beating candidates pass.** 1 HOLD: RSI-PM14-25. 9 DO NOT PROMOTE. [strategies_merged.html — Financial Audit tracks 3 & 6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html) |
| Beat buy-and-hold? | **27 of 105 long-only rows.** Class baseline wins: Futures 43.8%, Bonds 42.3%, Crypto 32.3%, Commodity 31.2%, Equity 24.2%, ETF 15.0%. [strategies_merged.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html) |
| Forward / paper validated? | **7 pre-registered tests, 0 closed forward trades, all INSUFFICIENT_N.** Gates: n≥100, t≥2.39-3.02, PF≥1.2, net>0. [forward_progress.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/forward_progress.html) |
| Live picks (non-cheating)? | **90,929 resolved of 3,432,459 picks, 41.5% win, z=-51.** alpha_engine 22.7% / -1.015%/pick, crypto_signal 13.6% / -0.617%, consensus tracker $10,000 → $3,929.65 (-60.7%). Budget: -1.67%/pick net, 25 trades = -10% of account. [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/) + [budget-plan.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/budget-plan.html) + [strategies_audit.html §4](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html) |
| Most promising class? | None proven. Backtest mean highest in Crypto (+3.65%, t=20.85) and Equity (+1.29%, t=12.82) but both verdict **NO EDGE**. Only **ETF = VEHICLE ONLY** (broad index buy-and-hold) and **Mutual funds = BENCHMARK (index variant only)** survive. [strategies_merged.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html) + [best-picks.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/best-picks.html) |

**Grok was not guessing on the headline — the pages say the same thing, in harsher numbers.** Where Grok understated it: the live-pick stream is *worse* than the backtest hub, and two code bugs make the forward pipeline literally incapable of producing a validated strategy today.

---

## 2. Solid backtests? Monte Carlo / Out-of-Sample — proof

### 2.1 What the hub claims vs what re-computation finds

- Hub: 296 strategies, 79,440 closed trades, 0 forward-validated, $0 capital. [strategies_merged.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- Re-computation audit: 286 rows, 79,365 records, only **194 rows have any trades**, 92 carry a rule and no evidence. **4,532 exact duplicates** (12 rows affected: FU-01 26.8%, PC-01 93%, HNB4-PENNY 34%, ET-06/09 28.1%). **5,961 of 68,944 prices cannot reproduce their own return** (median gap 3.21pp, worst 242.6pp). **57 rows have no code file.** Only 2,567 of 79,365 records have a real clock time; 71,901 are date-only bars. [audit.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/audit.html)

Duplicates matter because they shrink standard error by √2 and inflate t. Price mismatch matters because a "trade" that cannot be re-derived from its own entry/exit prices is not evidence.

### 2.2 Multiple-testing (DSR / PBO) — the killer

r9 gate (Bailey & López de Prado DSR):

- 8/164 rows reach DSR ≥0.95 at *class* trial count
- **1 at N=46, 0 at N=100, 0 at N=1000**
- 18/296 pass full realism (cost floor + edge floor + code_path + ≤30d stale + perp source for crypto)
- Realism by class: Crypto 0/50, Bonds 0/36, Forex 0/31, Commodity 0/24, Futures 0/22, Equity 3/49, ETF 2/37, Penny 5/16, Options 6/16, Memecoin 2/15
- 164 rows state cost *below* class floor, 71 state no cost at all, 181 have mean net below edge floor, 39 have no resolvable code_path [strategies_audit.html §§1-2](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)

Cost floors used: Crypto/Memecoin 40bp RT, Equity/ETF/Commodity/Bond/Futures 30bp, Forex 25bp. Edge floors: 0.60% crypto, 0.45% equity etc. If you cannot clear the floor *before* multiple-testing, you fail realism regardless of Sharpe.

**Overlooked / misapplied:** A parallel analysis reported "12 survivors, deployable YES" — that was **PSR, not DSR** (SR₀=0, larger N *raises* score). True DSR collapses to 0 at honest N. That claim was withdrawn on the page. [strategies_audit.html §6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)

### 2.3 Out-of-sample collapse — concrete examples

- **MTF20-50:** clustered t 14.49 in-sample → **5.39 OOS (-72.4%)**. Stored annualised 205,978%/yr → capital-scaled **34.6%** (5,953× overstatement, avg 12.5 concurrent legs, max 21). Engine `crypto/mtf_20_50.py` **does not exist** — code URL 404, `code_path_exists:true` is false. [strategies_merged.html track 1 & 3](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html) + [strategies_audit.html §§3,6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- **MTF20-100:** 190,023%/yr stored → **45.3%** capital-scaled (4,195×). **VOLTREND20:** 9,247%/yr → **75.7%** (122×, 21 concurrent legs).
- **ET-06 (best DSR survivor):** DSR 1.000 at class-N, 0.979 at N=46 — but **ELIMINATED**: +1.83%/trade IS → **-0.25% after 2013-05-06 split**. DSR on blended list cannot see regime break. [budget-plan.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/budget-plan.html)
- **Half the winners flip sign:** 32 of 143 measurable rows have opposite mean in second half vs first. [audit.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/audit.html)
- **IS/OOS partition failure:** 68 of 138 rows fail `oos.is_n + oos.n == evidence.n` (gaps up to 21 trades). 12 rows carry two partitions with different cutoffs. [strategies_audit.html §6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- **Top-10 audit:** 8 of 10 flagged — 3 IMPLAUSIBLE crypto compounding artifacts, 3 SHORT_WINDOW single-name equities (RSI-LLY t7.66, BRKOUT-TSLA20 t7.04, BRKOUT-NVDA10 t6.59), 2 with no per-trade ledger (HRV-ETF-1 PF3.58 but maxDD -88.15%), 1 already ELIMINATED (R13_meme_rev: sub-tick prices, 55-77% duplicates, survivor universe), 1 clean HOLD (RSI-PM14-25 t6.31, +10.2% excess). [strategies_merged.html track 3](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- **Candidate re-run (capital-constrained):** BRKOUT-TSLA20 claimed +166.8%/yr → realistic 14-77%/yr vs B&H TSLA 41.8%, top 5% of trades = 109% of P&L. BRKOUT-NVDA10 +103.4% → 10-68% vs B&H NVDA 47.8%, top 5% = 63% of P&L. KYT-02 +59.9% vs BTC → 53.6% CAGR vs B&H 70.9%, trivial SMA200 filter earns 67.9%, fails Bonferroni (4 tests), holdout t1.81 OOS_WEAK, SOL = 39% of P&L. EQ-03 post-earnings drift **REJECT**: non-overlap t0.57, ledger-replay stub (no engine), earnings not point-in-time, 47-symbol survivor universe. [strategies_merged.html track 6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

### 2.4 Monte Carlo — what is missing

The pages show **no** Monte Carlo / bootstrap evidence that survives review:
- No block-bootstrap / stationary-bootstrap CIs for mean, PF, Sharpe
- No trade-shuffle / random-entry null
- No parameter-perturbation (e.g. ±20% on lookbacks, thresholds) — 11 row names advertise a parameter sweep, meaning parameters were chosen on the same data that scores them [audit.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/audit.html)
- No slippage/latency Monte Carlo, no intrabar TP/SL ambiguity test (which hits first on same bar?)
- No capacity / market-impact Monte Carlo

**Hardening:** Add these as gates (see §6). A strategy that only works at the exact swept parameter, with no bootstrap CI excluding zero, is not solid.

---

## 3. Non-cheating paper trading (buy now, sell on TP/SL, no look-ahead) — proof

### 3.1 The forward tests that *are* properly pre-registered

7 tests, registered 2026-12-03/04, rules locked before first bar:

- PR-2026-12-03-01/02: z_fade Forex, z=(close-SMA200)/std200, long z≤-1.0/-0.75, short ≥+1.0/+0.75, exit z crosses 0. Expected backtest: n145-178, mean +0.64-0.80%, t2.58-2.66, PF1.80-1.91, win ~80%, maxDD -26.5%. **Realized: 0 closed, 6-7 open, 3 days open.**
- KYT-01 to 04: crypto breakout (Keltner / Donchian20 / Bollinger / vol) on BTC/ETH/SOL, signal on close, enter next open, hold 10 bars, stop 2.5×ATR14. Expected: n246-289, mean +4.83-5.02%, t4.66-4.84, PF2.31-2.48. **Realized: 0 closed, 0 open.**
- Gates: n≥100, t≥2.39 (Bonferroni 2 tests) or t≥3.02 (Bonferroni 146 trials), PF≥1.2, net>0. **All verdicts: INSUFFICIENT_N.** [forward_progress.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/forward_progress.html)

This *is* the right design (next-open entry, locked rule, cost per row, benchmark same window). It has simply produced **zero evidence yet**.

### 3.2 Why forward can never validate today — deadlock bug

> "Both trackers apply the regression gate (`len(trades)==hub_n`) *before* filtering on `forward_start`, so the first forward trade trips the gate and is refused (`etf_forward_tracker.py` L422-440; `eq_forward_tracker.py` L398-416). 0 forward trades can ever be recorded until the gate is applied to the backtest slice only." [strategies_audit.html §6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html) + [strategies_merged.html header](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

**This is P0.** Reviewers will check: can a forward trade be recorded at all? Today, no.

### 3.3 The live-pick stream (the real non-cheating test) — negative

Main accountability page, last 24h / full window:

- **3,432,459 picks emitted, 90,929 resolved (41.5% win, 37,761W/53,168L), 3,341,530 still open.** coinglass alone: 3,341,142 ACTIVE, 0 resolved — counted separately, kept out of win rates by design. [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
- By source: **alpha_engine 36,940 picks, 36,725 resolved, 22.7% win, -1.015%/pick, z=-104.5**; crypto_signal_engine 13.6% / -0.617% z=-33.4; ml_battleground 40.0% win but **all 16,396 have no PnL** (label only); battleground 63.2% / +2.407% z=+50 — outlier, needs independent fill/MTM audit before use. [strategies_audit.html §4](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- De-duplicated: 67,022 resolved rows are only **2,864 unique picks — 95.7% are the same pick re-emitted by its scanner.** Win rates on row counts overstate scheduled strategies. Crypto unique: 2,692 picks, 39.6% win, mean -0.055%, **median -2.0%**. Forex 17.1% win, ETF 14.3%. [main page — de-duplicated table](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
- Integrity: **39,508 resolved rows have no entry/TP/SL** (cannot be re-derived), 2,441 LONG rows have stop at/above entry, 644 SHORT rows stop at/below it. [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
- Cleaned PnL: 105,416 rows carry PnL, **23,052 (21.9%) are exactly 0.00%** because `final_return_pct` is `NOT NULL DEFAULT 0` — unresolved stored as flat. 827 rows outside ±50% carry raw mean to +19.00%. Cleaned (zeros dropped, |PnL|≤50%): 56,148 trades, +0.506% mean, 48.83% win, **median -0.193%**, 10th pct -11.31%, 90th +15.36%. At 26bp round-turn, **median pick costs more than it earns.** [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/) + [strategies_audit.html §4](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- Cost gate on 33,092 resolved trades: **mean +6.34bp, median -38.99bp vs 26bp cost. 0 of 10 classes clear.** [main page — Key benefits](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
- Consensus tracker (cleanest closed set): 316 closed, -0.080%/trade, sum -25.38pp, $10,000 → $3,929.65, marked STOPPED. [main page §3](https://eltonaguiar.github.io/antigravity_review_Nov192026/) + [strategies_audit.html §4](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- Budget plan: picks-now 629 resolved, 28.1% win, -1.25%/pick, cumulative -784%, net **-1.67%/pick** after 26bp. At 4.13% avg stop, 24.2% position to risk 1%, portfolio impact -0.40%/pick. **25 trades = -10% of account at any budget $100-$30,000.** Defensible allocation: 0% to picks, 100% cash/money-market. [budget-plan.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/budget-plan.html) + [strategies_merged.html — Budget verdict](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- Pick tracker (forward, next-open, cost, SPY benchmark): 21 of 31 scorable, 8 sessions only, **all n<30 — no verdict available.** Top: AMD +1,757bp, AMC +1,398bp, SOXX +1,326bp (8-session variance, not edge). Harvest consensus mean +195bp net but **-133bp excess vs SPY, 2/5 beat**. Kilo mean +308bp / +651 excess but n=5. Buffy mean -136bp / -464 excess. NVDA pick -467bp, TSLA -632bp, VTI -1,405bp over same 8 sessions. [tracker.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/tracker.html)

**Conclusion on non-cheating:** Infrastructure for honest forward testing exists and is well-designed on paper. It has produced 0 closed trades. The *actual* live-pick stream that has run for 0.74 years (2026-03-09 to 2026-12-06, below 5-year minimum) is negative on median, negative on cost gate, and significantly below coin-flip on direction (41.5%, z=-51).

### 3.4 TP/SL realism gaps reviewers will flag

- 83% of trades have **no UTC timestamp** — 179 rows, 66,001 trades, local-only. No `stamp_kind` field exists anywhere. Cannot prove entry was after signal, or TP/SL order intrabar. [strategies_audit.html §5](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- Daily bars stamped at session open, no fills, no slippage beyond flat bps, no quote at decision moment. [audit.html — How to read a row](https://eltonaguiar.github.io/antigravity_review_Nov192026/audit.html)
- Exit reasons in live picks: SL_HIT 29,928, TP_HIT 27,945, SL 2,465, TIME 2,386, TP 2,015 — but 39,508 rows cannot be re-derived at all.
- No stop-gap, borrow, funding, roll, or liquidation modelling shown for shorts/perps. Crypto SHORT leg: **0 strategies with t≥2** (LONG mean t3.88, SHORT mean t-1.15, BOTH mean t-1.39). Do not size a crypto short book. [strategies_merged.html track 7](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

---

## 4. Which asset class? Groundbreaking? vs NVDA / MCD / mutual fund / index?

### 4.1 Class performance (backtest, net of cost) — misleading without verdicts

| Class | Strat | Closed n | Mean net/trade | Pooled t | Independent verdict |
|---|---|---|---|---|---|
| Crypto | 50 | 15,959 | +3.65% | 20.85 | NO EDGE |
| Equity | 49 | 7,830 | +1.29% | 12.82 | NO EDGE (Stocks) |
| ETF | 37 | 7,800 | +0.76% | 9.35 | VEHICLE ONLY |
| Memecoin | 15 | 454 | +2.89% | 2.57 | NO EDGE (inferred) |
| Penny | 16 | 693 | +2.56% | 2.09 | — |
| Commodity | 24 | 3,934 | +0.50% | 2.84 | NO EDGE |
| Futures | 22 | 26,021 | +0.07% | 2.62 | NO EDGE |
| Options | 16 | 1,098 | +0.14% | 0.48 | UNKNOWN (no data layer) |
| Bond | 36 | 3,603 | +0.02% | 0.49 | NO EDGE |
| Forex | 31 | 11,901 | -0.01% | -0.22 | NO EDGE |

Source: [strategies_merged.html — Class performance + Independent verdicts](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

Crypto/Equity pooled t looks huge, but:
- Crypto mean is skewed by 6 IMPLAUSIBLE compounding artifacts (avg excess +13,062%*). [strategies_merged.html track 2](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- Pooled t ignores clustering by entry date, duplicates, and multiple-testing. Clustered t after dedup is the honest number — and even the best (MTF20-50 t14.49) collapses OOS and has no code.
- Asset-class ranking page contradicts itself due to label hygiene: `equity` (lowercase) score 90.05 LEADING (n145, 57.2% win, Sharpe 3.28) vs `EQUITY` (uppercase) score -32.52 NEGATIVE (n151, 20.5% win, Sharpe -5.30); `CRYPTO` 46.49 vs `crypto` 36.39; `FUTURES` 28.27 vs `futures` -71.91. Page itself notes: "CRYPTO/crypto split reflects case variants — generator does not normalize labels." [asset-class-ranking.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/asset-class-ranking.html) **Fix label normalization before next review — reviewers will flag this as data hygiene failure.**

### 4.2 Best-picks endorsements (19 agents, consensus ≠ evidence)

| Class | Best attempted | Endorsement | Verdict | Best measured attempt |
|---|---|---|---|---|
| ETF | SPY (11 agents) | ENDORSE (vehicle) | Vehicle only — broad index beta, not alpha | SOXX long DSR 0.004 |
| Crypto | BTCUSD (8) | NOT ENDORSED | KILL — intrabar WR35.8% PF0.917 n3,726 cost20-52bp | ENJ long DSR0.004 |
| Forex | EURUSD (7) | NOT ENDORSED | UNMEASURABLE — feed dead 2026-02-09, 0/35 pass CI+permutation at 5bp | AUDJPY DSR0.815 feed dead |
| Mutual fund | VTSAX (4) | ENDORSE (vehicle) | Vehicle only — total-market index; active funds cost 17.6× ETF | index variant only |
| Stocks | AAPL (3) | NOT ENDORSED | WEAK — DSR0.318 vs 0.95 gate, survivor universe | CVX long DSR0.318 |
| Commodities | XAUUSD (3) | NOT ENDORSED | KILL — -2.96 net bp/trade n50 CI[-5.00,-1.34] excludes zero wrong side | fails at zero cost |
| Bond | SGOV (1) | ENDORSE (cash sleeve) | Cash vehicle only — T-bill carry, not bond alpha | TLT net negative with any cost |
| Options / Futures | — (0) | NOT ENDORSED | UNKNOWN — no options data / no roll-adjusted series | — |

Source: [best-picks.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/best-picks.html)

### 4.3 vs NVDA / MCD / random stocks / mutual funds

- **Index ETF (SPY/VTI/VOO, CAD VFV/XEQT):** Endorsed as *vehicle*, not alpha. That is the honest recommendation on the page: buy cheap broad index, hold, rebalance. It will very likely outperform the active strategies shown because measured edges are small, do not survive costs, and vanish OOS, while index is pure beta with tiny drag.
- **Mutual funds:** Only index variant endorsed. Active funds fail on fees (17.6× ETF cost). [best-picks.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/best-picks.html)
- **NVDA / TSLA single-name breakouts:** Backtest t6.59-7.04 looks strong, but capital-realistic returns overlap buy-and-hold, top 5% of trades drive 63-109% of P&L (concentration, not repeatable edge), and forward tracker picks lost -467bp (NVDA) and -632bp (TSLA) in 8 sessions while AMD gained +1,757bp. That variance is idiosyncratic risk, not a strategy edge. [strategies_merged.html track 6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html) + [tracker.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/tracker.html)
- **MCD / random quality names held long-term:** Not tested as a strategy on the hub, but the page's logic applies — concentrated single-stock bets can outperform or underperform by large amounts by period; that is not edge. The hub's own equity baseline win rate is only 24.2% vs buy-and-hold. [strategies_merged.html track 2](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

**Nothing here is groundbreaking.** The strongest positive signal is transparency: every correction published as prominently as the result it replaced, no gate lowered to pass a candidate, capital $0. [main page — Key benefits](https://eltonaguiar.github.io/antigravity_review_Nov192026/)

---

## 5. How close to viable? How do contest winners do it?

**Not close for capital deployment.** Close on *research infrastructure* (purged CV code in places, DSR/PBO code, walk-forward attempts, cost modelling, multi-agent auditing, pre-registration design). Not close on *validation wiring* (gates not hard, forward deadlock, data integrity, trial registry).

Contest winners / durable traders typically (industry standard, consistent with your audits):

1. **Small, pre-registered search space** — 1-5 economically motivated hypotheses, not 296 strategies × 16 agents × parameter sweeps. Every extra trial raises the bar (DSR SR₀*).
2. **Hard OOS / walk-forward / paper gates before capital** — 6+ months clean paper, n≥100, PF≥1.2, t≥2.39-3.02 after Bonferroni, median > cost, excess vs benchmark with CI excluding zero.
3. **Multiple-testing correction as a hard gate** — DSR≥0.95 at *honest* N (including discarded variants, sweeps, agents), PBO<0.05, White Reality Check / SPA.
4. **Risk-first sizing** — volatility targeting, fractional Kelly, max DD / Calmar / time-underwater limits, correlation caps, kill switches. Your budget page already does 1%-risk sizing (24% position at 4.13% stop) — extend to portfolio level.
5. **Execution realism** — next-open, bid-ask, slippage per class, funding/borrow/roll, intrabar TP/SL, latency, capacity. Flat bps is not enough for crypto/forex.
6. **Simple robust rules + regime filter** over fragile ML ensembles. Your sim picks: ta_trend_follow +0.37%/pick 43% win best of 7, ta_momentum -1.35% 18% worst — simple trend beats momentum ML on verified N. [strategies_merged.html — Sim picks](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
7. **Fast retirement** — most ideas fail; kill quickly, archive, do not keep 84 ELIMINATED + 60 structural BLOCKED rows in the active hub.

---

## 6. Hardening plan — prioritized checklist for next review

### P0 — Fix bugs that auto-fail review (do these first, 1-2 weeks)

- [ ] **Fix forward deadlock:** Apply regression gate to backtest slice only, *after* `forward_start` filter. Test: a synthetic forward trade records successfully. Files: `etf_forward_tracker.py` L422-440, `eq_forward_tracker.py` L398-416. [strategies_audit.html §6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- [ ] **Fix portfolio annualization:** Replace trade-level compounding in `benchmark_vs_spy()` with daily NAV (equal-weight active legs, accrued over hold). Suppress `row_ann_pct>200` until fixed. Re-publish MTF20-50/100, VOLTREND20 at capital-scaled 34.6%/45.3%/75.7%. [strategies_merged.html track 1](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- [ ] **Fix falsifier parser:** Rewrite CH-* falsifiers to machine-parseable `mean net <=0 at n>=100, or t<2 at n>=100, or pf<1.0 at n>=100` OR fix parser to accept "with n>=N", add FOREX/BOND baselines, parse `beats_class_baseline`. Re-run falsifier-apply on 4 blocked targets + CH-B1/B3. Currently 52 unparsed, 23 no baseline, 62 TRIGGERED. [strategies_merged.html tracks 4-5](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- [ ] **Restore or retire MTF20-50 engine:** `crypto/mtf_20_50.py` missing, URL 404. Either commit engine + reproduce n=1,859 IS663/OOS1,196 partition, or demote to ELIMINATED / BLOCKED_ON_DATA. Do not leave `code_path_exists:true` false. [strategies_audit.html §6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- [ ] **Fix zero-PnL default:** `final_return_pct NOT NULL DEFAULT 0` → NULL for unresolved. Backfill 23,052 zero rows, 16,396 ml_battleground rows. Recompute cleaned median. [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
- [ ] **Normalize asset-class labels:** Uppercase canonical (CRYPTO, EQUITY, FUTURES). Re-run asset-class ranking. Remove duplicate classes. [asset-class-ranking.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/asset-class-ranking.html)
- [ ] **Dedup + price reproduction gate:** Remove 4,532 duplicates, quarantine 5,961 price-mismatch trades (median gap 3.21pp). Publish mismatch rate <1% as pass criterion. [audit.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/audit.html)

### P1 — Validation gates as hard code, not prose (2-4 weeks)

- [ ] **Trial registry:** Log *every* trial (including discarded, sweeps, agent variants, failed falsifiers) in one append-only file. DSR N = total trials, not class rows. Publish N alongside every DSR. Target: DSR≥0.95 at N=total, PBO<0.05.
- [ ] **Purged CPCV + embargo:** Replace simple IS/OOS split with purged combinatorial CV (embargo ≥ max hold, e.g. 21d for MTF). Report OOS t clustered, not IID t. Fix 68/138 partition failures — add CI check `is_n+oos_n==evidence_n` in CI.
- [ ] **Walk-forward anchored:** e.g. 3y train / 6m test rolling, report test-period excess vs SPY/BTC with Newey-West / clustered SE. Require sign stability: 32/143 flip rate → target <10%.
- [ ] **Monte Carlo suite (new):** Block bootstrap (block = 21d) for mean/PF/Sharpe CI; trade-shuffle null; parameter perturbation ±20%; slippage ×2 stress; latency +1 bar stress. Require bootstrap 95% CI for excess >0 and PF>1.2.
- [ ] **Benchmark excess with CI:** Every CANDIDATE must show excess vs class baseline (SPY for equity/ETF, BTC for crypto, etc.) with clustered CI excluding zero. Currently only 27/105 beat B&H — publish per-row excess CI, not just mean.
- [ ] **Median > cost gate:** Require median net > round-turn cost (26bp house, 40bp crypto floor). Currently median -38.99bp vs 26bp, 0/10 classes clear. Mean alone is insufficient (right-tail driven). [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/)
- [ ] **Concentration gate:** Top 5% of trades <50% of P&L, top 1 cohort <30% of P&L. TSLA20 fails (109%), R18_crypto_monthly fails (56% = one Feb-2021 BNB cohort, ex-2021 t1.08). [strategies_merged.html tracks 4,6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- [ ] **Prune hub:** Archive 84 ELIMINATED + 60 structural BLOCKED (OBSERVE/GATE/ELIMINATED sunset candidates) to a separate archive page. Active hub target: ≤20 pre-registered strategies. Keep RSI-PM14-25 as sole HOLD, file its forward test next. [strategies_merged.html track 8](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

### P2 — Data integrity & non-cheating execution (parallel)

- [ ] **UTC timestamps + stamp_kind:** Add `stamp_kind` (UTC / local / date-only) to every trade, require UTC for forward/paper. Backfill or flag 66,001 local-only trades (83%). [strategies_audit.html §5](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- [ ] **Point-in-time data:** Earnings, analyst revisions, fundamentals must be PIT (no future revisions). EQ-03 REJECT reason — fix or retire. Survivor universe: include delisted, corporate actions. [strategies_merged.html track 6](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- [ ] **Next-open execution + intrabar TP/SL:** Signal on close → enter next open (already in KYT/z_fade design — keep). For TP/SL, model intrabar high/low order, gap-through-stop, partial fills. Publish TP/SL hit logic per row.
- [ ] **Realistic costs per class:** Taker+maker, spread, slippage (volume-scaled), funding (perps), borrow (shorts), roll (futures), FX swap. Stress at 2× cost — require PF>1.2 still.
- [ ] **Freshness gate:** ≤30 days stale, feed-dead check (Forex feed dead since 2026-02-09, R2_best_six_months 216 days stale). Auto-demote to BLOCKED_ON_DATA if stale. [best-picks.html](https://eltonaguiar.github.io/antigravity_review_Nov192026/best-picks.html) + [strategies_merged.html track 4](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)
- [ ] **Code_path gate:** Every CANDIDATE must resolve to a runnable file in repo + git history. 39 missing today. CI check: `code_path_exists` must be true *and* file opens. [strategies_audit.html §2](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_audit.html)
- [ ] **Unblock cheapest data gaps:** Options vendor (ThetaData $40/mo or ORATS $199/mo) opens 8 OP-* rows. Intraday bars, on-chain, event calendars for other BLOCKED_ON_DATA. [strategies_merged.html track 8](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

### P3 — Risk management (overlooked today)

- [ ] **Position sizing:** Volatility targeting per strategy, fractional Kelly (¼-Kelly max), 1% risk per trade already in budget page — extend to portfolio: max 6% risk per cluster (same entry date = one bet), max 25% per asset class.
- [ ] **Drawdown / Calmar / time-underwater:** Report maxDD, Calmar, Sortino, Ulcer, time underwater per strategy. HRV-ETF-1 PF3.58 but maxDD -88.15% must fail. Require maxDD <25% for CANDIDATE, <15% for FORWARD.
- [ ] **Exposure & correlation:** Report avg concurrent legs, max concurrent, beta to SPY/BTC, factor loadings (momentum, vol, size). MTF strategies with 12-21 concurrent legs must be capital-scaled, not trade-compounded.
- [ ] **Kill switches:** Pre-registered falsifier per strategy (machine-parseable), auto-retire if forward t<2 at n≥100, PF<1.0, or median<cost. Currently falsifier parser broken — fix in P0, then enforce.
- [ ] **Regime filter:** Report performance by regime (trend/range, vol quintile, bull/bear). Require edge in ≥2 regimes or explicit regime gate. 32/143 sign flips = regime, not edge.
- [ ] **Capacity:** Estimate AUM capacity at 10bp impact. Penny/memecoin strategies with n<200 and high kurtosis (PC-11 kurt57, HERMES-N05 kurt32) likely untradable at size.
- [ ] **Short / leverage risk:** No crypto short book until short t≥2 with borrow/funding modelled. Futures roll gaps unmodelled — model or exclude. [strategies_merged.html track 7](https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html)

### P4 — Process & review readiness (ongoing)

- [ ] **Pre-registration:** File rule, cost, benchmark, gates, falsifier *before* first forward bar (already done for 7 tests — keep). Hash + timestamp, append-only ledger (`pick_ledger.jsonl` design in tracker — keep).
- [ ] **Independent re-derivation:** Every hub number recomputed from raw ledger by a second script/agent (already done in 8-track audit — keep, publish both numbers side-by-side as in audit.html).
- [ ] **No gate lowering:** Publish gate changes with reason, never to pass a candidate. Pre-publication guard already classified 17 claims (8 unsupported, 7 overstated, 2 manufactured) — keep.
- [ ] **Forward pace:** At current pace (0 closed in 3 days for z_fade, 0 open for KYT), n=100 will take months. Publish pace estimate and expected date to verdict. If pace <10 trades/month, strategy is not viable for review cycle — retire or increase universe.
- [ ] **Live-pick hygiene:** Stop re-emitting same pick 95.7% duplicates. One pick = one row, with entry/TP/SL mandatory. Resolve or expire ACTIVE rows (3.34M coinglass ACTIVE). [main page](https://eltonaguiar.github.io/antigravity_review_Nov192026/)

---

## 7. Overlooked methodology & risk metrics — complete list

| Category | Overlooked / under-used | Where it bites you today |
|---|---|---|
| Multiple-testing | DSR (hard gate), PBO, White Reality Check, SPA, Holm/Bonferroni, trial registry incl. sweeps/agents | 0/164 pass at N=100; PSR mistaken for DSR; 11 swept rows |
| Validation | Purged CPCV + embargo, walk-forward anchored, IS/OOS partition CI, regime split stability | 68/138 partition fail; 32/143 sign flip; ET-06 IS→OOS collapse |
| Monte Carlo | Block/stationary bootstrap, trade shuffle, parameter perturbation, slippage/latency MC | No MC evidence on page; swept params untested |
| Costs | Spread, taker/maker, funding, borrow, roll, market impact, capacity, latency, partial fills | 164 below floor, 71 no cost; flat bps only |
| Execution | Next-open, intrabar TP/SL order, gap-through-stop, quote at decision | 83% no UTC; daily bars only; 39,508 rows no TP/SL |
| Data | PIT fundamentals/earnings, survivorship, delisted, corporate actions, stamp_kind, freshness, code_path | EQ-03 REJECT; Forex feed dead; 39 no code; MTF engine 404 |
| Statistics | Clustered t (by date), Newey-West, effective N / design effect, bootstrap CI for PF/expectancy, Bayesian shrinkage | Pooled t20.85 misleading; duplicates inflate t |
| Benchmark | Excess vs SPY/BTC with CI, alpha/beta, information ratio, tracking error, factor exposure | Only 27/105 beat B&H; excess clause unparsed for 23 rows |
| Risk | Vol targeting, fractional Kelly, maxDD/Calmar/Sortino/Ulcer/time-underwater, correlation/cluster caps, kill switches, regime filter, capacity | HRV maxDD -88%; TSLA top5%=109% P&L; 12-21 concurrent legs |
| Portfolio | Daily NAV annualization, concurrent-leg capital scaling, exposure limits | 205,978% → 34.6% artifact; 5,953× overstatement |
| Short/leverage | Borrow/funding/liquidation modelling, short t gate | 0 crypto shorts t≥2; futures roll unmodelled |
| Process | Pre-registration hash, append-only ledger, independent re-derivation, no gate lowering | Forward deadlock; falsifier parser broken; 52 unparsed |

---

## 8. Pass criteria for next review (what reviewers will re-check)

Reviewers will likely re-run these exact checks. Publish a one-page scorecard with pass/fail:

1. **Forward ledger can record trades** — synthetic test passes, ≥1 real forward cohort with n>0, pace published.
2. **Capital-scaled annualization** — no row >200%/yr stored without capital-scaled counterpart; MTF rows republished.
3. **DSR at honest N** — DSR≥0.95 at N=total trials (not class N), PBO<0.05, or candidate demoted.
4. **Dedup + price reproduction** — duplicates <1%, price mismatch <1%, median gap <0.05pp.
5. **UTC + stamp_kind** — 100% of forward/paper trades have UTC, 0% local-only in forward cohort.
6. **Median > cost** — median net >26bp (40bp crypto) on forward cohort, 0/10 classes → ≥1 class clears.
7. **Excess vs benchmark CI** — clustered CI for excess excludes zero, sign stable across halves.
8. **Falsifier parser** — 0 unparsed falsifiers in active hub, 0 missing baselines.
9. **Code_path** — 100% of CANDIDATE+ resolve and run in CI.
10. **Label hygiene** — single canonical asset-class label per row, ranking reproducible.
11. **Concentration** — top 5% trades <50% P&L for every CANDIDATE.
12. **Hub size** — active hub ≤20 strategies, archive separate, trial registry published.

If a strategy fails any of 1-12, it stays CANDIDATE/ACCUMULATING with $0 capital — which is the honest, review-passing position today.

---

## 9. Recommended next 90 days

**Weeks 1-2 (P0):** Fix deadlock, annualization, falsifier parser, zero-PnL, labels, dedup. Republish hub with corrected numbers. File forward test for RSI-PM14-25 (sole HOLD).

**Weeks 3-6 (P1+P2):** Trial registry, purged CPCV, Monte Carlo suite, median>cost gate, UTC/stamp_kind, PIT data, realistic costs. Prune hub to ≤20.

**Weeks 7-12 (P3+P4):** Risk sizing, drawdown gates, regime analysis, capacity, kill switches. Run forward cohorts to n≥30 interim (n≥100 for verdict). Publish scorecard §8.

**At 90 days:** Either 1-2 strategies clear forward n≥100 with DSR≥0.95 at honest N, median>cost, excess CI>0 — or you publish "still 0 PROVEN, capital $0, index vehicle remains recommendation" with clean data. Both pass review if the wiring is honest. What fails review is inflated annualization, unparsed falsifiers, and a forward ledger that cannot record trades.

---

*Evidence base: all numbers above trace to the 9 pages listed at top, fetched 2026-12-06. No strategy is endorsed for capital. Index ETF / T-bill vehicle remains the only endorsed position on the pages themselves.*
