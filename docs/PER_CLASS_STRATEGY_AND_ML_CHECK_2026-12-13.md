# Per-class strategy check + ML status — 2026-12-13

**Question.** Does any simple, testable strategy beat the best strategy we already list, in each
asset class? And do our ML models beat a coin flip, net of cost?

**Short answer.** No. On daily bars no strategy beats buy-and-hold except two fragile leads. On
intraday bars the ML model has real directional skill at 1h, but the skill is smaller than the
spread. Nothing here is money-ready.

All numbers below were produced on this host on 2026-12-13 and are reproducible from
`edgeml_repo/research/intraday_2026-12-13/`.

---

## 1. Method (what makes the numbers honest)

| rule | value |
|---|---|
| scoring window | last 40% of each series only; the first 60% is never scored |
| position timing | decide on close of bar *t*, hold bar *t+1* (no same-bar fill) |
| cost | charged on turnover at the class cost of record (round trip): equity 12.07 bp, ETF 6.71, bond ETF 0.61, FX 7.53, crypto 20, futures 8, meme 40 |
| ML label | forward return over *H* bars, purged by *H* bars before each refit (no label overlap) |
| ML refit | expanding window, refit every 20 rows, minimum 400 training rows |
| thresholds | 0.55 / 0.60 / 0.65 taken from one probability series (selectivity tested without refitting) |
| gate | ≥150 traded, edge > 0, binomial p < alpha, net Sharpe > 1, ≥2/3 sub-periods positive, beats momentum and beats holding |

Data: local daily CSVs (SPY, QQQ, BTC, ETH, SOL, BNB, EURUSD, USDJPY, GBPUSD, ES, NQ, GC, CL, SI,
DOGE, SHIB), plus TLT/IEF/LQD/HYG from yfinance. Intraday: Binance 5m/15m/1h bars with taker-flow
fields.

---

## 2. Daily result — does any strategy beat holding?

Out-of-sample Sharpe, mean across the symbols in the class. Positive "impr" means the strategy beat
buy-and-hold.

| class | symbols | buy & hold | best strategy | best Sharpe | improvement |
|---|---:|---:|---|---:|---:|
| equity | 2 | 0.78 | C3 momentum | 0.74 | **−0.04** |
| crypto | 4 | 0.12 | C3 momentum | 0.24 | +0.12 |
| fx | 3 | 0.07 | C3 momentum | −0.05 | **−0.12** |
| futures | 2 | 0.81 | ML logit h5 | 0.82 | +0.01 |
| commodity | 3 | 0.33 | C6 50/200 cross | 0.35 | +0.03 |
| meme | 2 | −0.05 | C4b 5-day reversion | 0.79 | +0.84 |
| bond ETF | 4 | 0.26 | C4 RSI2 | 0.28 | +0.02 |

Read the last column with care. I compared 7 strategies on 8–20 symbols, so about 50 comparisons.
At a 5% level, 2 or 3 "wins" of this size appear by chance. A +0.02 Sharpe difference is noise.

### The two leads, and why they are fragile

**Meme, 5-day reversion (C4b).** The gain is one symbol:

| symbol | C4b Sharpe | total return | exposure | trades |
|---|---:|---:|---:|---:|
| SHIB | 1.27 | +254% | 13.7% | few |
| DOGE | 0.31 | +27% | 9.9% | few |

SHIB hit rate is 0.16 — the return comes from a handful of large bounces after deep drops. This is
a low-exposure lottery, not a stable edge. It also only exists in the last 40% of a 2020-onward
series. Treat as a hypothesis, not a result.

**Crypto, 200-day momentum (C3).** The mean gain is also one symbol: BTC 0.68, ETH 0.32,
BNB 0.17, SOL −0.21. One of four symbols carries it. It matches the well-known time-series momentum
prior, but it does not clear the house gate on its own.

---

## 3. Comparison with the strategies we already publish

Best non-eliminated row per class from `docs/strategies_hub.json` (generated 2026-12-09), with the
row count and t-stat that row reports:

| class | id | rule | n | mean net % | t | status | vs benchmark |
|---|---|---|---:|---:|---:|---|---|
| CRYPTO | KYT-03 | BB break up, hold 10 | 246 | +5.02 | 4.47 | CANDIDATE | BEATS |
| CRYPTO | R3-MIMO | BTC-regime-gated breakout | 329 | +11.23 | 3.37 | CANDIDATE | BEATS |
| EQUITY | HEN-TAC-EQ-DONCH55 | Donchian 55, hold 20 | 483 | +2.90 | 5.08 | CANDIDATE | BEATS |
| EQUITY | HRV-EQU-1 | vol squeeze + trend, h30 | 233 | +3.63 | 3.81 | CANDIDATE | BEATS |
| ETF | HRV-ETF-1 | top-3 momentum + SPY filter, h84 | 417 | +4.36 | 3.35 | CANDIDATE | BEATS |
| PENNY | PC-09 | January microcap | 154 | +11.27 | 3.12 | CANDIDATE | BEATS |
| MEMECOIN | HERMES-N05 | DOGE/BTC ratio, lb10 | 125 | +7.63 | — | OBSERVE | — |
| BOND | BOND_TLT_TREND | TLT trend | 21 | +2.60 | — | ACCUMULATING | — |
| FOREX | HEN-Z-FADE | z-fade with VIX filter | 144 | +0.84 | — | ACCUMULATING | — |
| FUTURES | FU_NQ_TREND | NQ trend | 14 | +20.05 | — | ACCUMULATING | — |
| OPTIONS | VXX short | VXX contango | 136 | +1.72 | — | OBSERVE | — |

My independent daily test does **not** reproduce a class-level gain of that size. Example: the hub's
equity candidates report +2.9% and +3.6% mean net per trade, but my momentum and Donchian rules on
SPY/QQQ lose to holding on a Sharpe basis. The difference is scope — the hub rows are per-trade
means on selected names, my rows are whole-series daily equity — so the two cannot be compared
directly. The honest reading is that the hub's positive per-trade means have not yet been turned
into a class-level excess return over holding.

Four rows sit in `GATE` status and all four have **n = 0**. They are data gates (dollar-volume
floor, spread gate, holder concentration, liquidity lock), not strategies. Nothing is at the gate.

---

## 4. ML status

**Prior programme: 0/60 passes.** `docs/ML_ALGORITHMS_INVENTORY.md` records 7 distinct algorithms at
11 implementation sites, 3 target definitions, 60 grid cells, 0 passes. The best cell —
GradientBoosting on BTCUSDT 4h — hit 51.31%, which is 1.9 points *below* the unconditional up-rate
of the same bars.

**New intraday test (this host, today).** Binance bars, BTCUSDT/ETHUSDT, horizons 5m to 3h, two
feature sets (price-only vs price + taker flow), two models (logistic, histogram gradient
boosting), 0.55/0.60/0.65 thresholds, costs 5/10/20 bp.

| test | hit | base rate | edge | net Sharpe @20 bp | verdict |
|---|---:|---:|---:|---:|---|
| BTCUSDT 1h, logit, price-only (first run, n large) | 55.0% | 50.7% | +4.3 pp | −11.7 | skill exists, cost eats it |
| BTCUSDT 1h, logit, + taker flow | 53.6% | 50.7% | +2.9 pp | worse | flow does not help |
| BTCUSDT 3h, HGB, + flow, th=0.65 | 57.5% | — | +6.2 pp | −2.3 (n=322) | fails: p ≥ alpha, Sharpe < 1, sub-periods < 2/3 |

Two findings that matter:

1. **There is directional skill at 1h on BTC.** Hit rate is 4.3 points over base, and the Brier
   skill score is positive. This is not a coin flip.
2. **Taker/aggressor flow does not improve it.** Adding the flow block lowered the hit rate in both
   tests. The "new variation" hypothesis — that order-flow data adds skill over price — is not
   supported by this data.
3. **The skill is smaller than the cost.** At 20 bp round trip the net Sharpe is deeply negative;
   the 1h edge is roughly 4 points of hit rate, which pays about 4 bp per trade of expected value —
   below a realistic spread plus slippage.

Every quick-grid cell failed the gate. The failures are consistent: no hit edge, or p ≥ alpha, or
Sharpe ≤ 1, or fewer than 2 of 3 sub-periods positive.

---

## 5. What to do next (pre-registered, so a pass means something)

1. **SHIB 5-day reversion forward test.** Register it, then trade it on paper only. Pass needs
   n ≥ 100 closed trades, PF confidence lower bound > 1.0, and the same sign in two separate
   sub-periods. Current evidence: 1 symbol, 13.7% exposure, 0.16 hit rate. Do not size it.
2. **Crypto 200-day momentum, BTC only, pre-declared.** It is the one rule that beats holding in
   my test with a plausible prior. Test it with a 3-month forward window before any change.
3. **Do not fund the intraday ML.** Keep it as a research row. The only way to make it pay is a
   cost below ~4 bp round trip, which crypto spot does not offer.
4. **Stop testing more threshold/feature variants.** I have now added roughly 50 daily and 20
   intraday comparisons to a corpus that already holds about 1,700 tests. Each new cell makes the
   next "win" less believable. The useful next step is forward observation of the two leads, not
   another backtest.

---

## 6. Prior art found in the "money maker files" index (2026-12-13)

The Everything index `C:\Users\zerou\Desktop\money maker files.efu` lists 54,541 entries, 11,413
files and 230 unique basenames (the rest are worktree copies). The three items below change how the
plan in §5 should be read.

**a. 116 readiness snapshots, zero passes.** `money_ready_<date>.json` exists for every few days from
2026-05-18 to 2026-12-08. In all 116, no class has `sizing_allowed = true` under `readiness.by_class`.
That is six and a half months of the same verdict, not a one-day glitch.

**b. The ETF dual-momentum claim is retracted, and the retraction is right.**
`reports/money_maker_per_asset_class_2026-11-19.md` §0 records that the "Sharpe 0.88 vs SPY 0.74"
figure reproduces only at same-close fill. On a pre-registered 576-cell grid with a one-day lag and
≥5 bp cost, **0 of 576 cells** meet it. What survives is a drawdown cut from −50.8% to −31.6% for
about 0.54%/yr of return given up. That is risk control, not alpha. My own equity test in §2 points
the same way: momentum on SPY/QQQ does not beat holding.

**c. The pick layer subtracts value.** The same report cites audit3's selection alpha of
**−0.276% per trade, CI [−0.51, −0.04], n = 3,192**, against direction-adjusted buy-and-hold. This
is the most important number in all the material: our picks, as a set, underperform holding the
same exposure. No strategy-level improvement can fix that while the selection layer stays negative.

Cells the same report calls plausible but unproven (all fail a 2× cost stress): ETF
`rs-breakout-scout` n=80, 56% win, +0.58%/trade, q=0.167; EQUITY `donchian-stock-breakout` n=45,
+1.89%; CRYPTO `btc-4h-rsi-macd-scout` n=35, +2.0%, DSR 0.118. These are the right kind of size for
a forward test and the wrong kind of size for sizing.

**d. Cost floor already adopted.** The crypto paper sim refuses any entry whose expected move to
target is below 4× the 16 bp round trip. That is the same arithmetic that kills the intraday ML in
§4, applied before entry instead of after.

---

## 7. More strategies, four independent tests, one survivor

The question was "can we beat the best per class?". Before beating anything, the number to beat
(from the honest intrabar ledger) is: CRYPTO PF 1.028 (n=3,990), EQUITY 1.146 (n=431), FUTURES
1.286 (n=101), COMMODITY 1.066 (n=255), FOREX 0.629 (n=710), ETF 0.080 (n=75).

Four new modules, each with a pre-declared rule set, t+1 entry, and the class cost of record:
`sweep.py`, `walkforward.py`, `cross_section.py`, `challenger.py` + `null_test.py`, `meme_cost.py`.

### 7.1 Rule sweep: 19 families, pick on one window, judged on another

A cell is chosen on the first 60% of the data and scored on the last 40%. The bar is what the best
of K noise trials reaches, `sqrt(2 ln K)/sqrt(years)` — with 19 cells and 5 years that is about 0.7
to 1.2 Sharpe.

| class | buy&hold confirm | picked on select | select | confirm | edge | bar | verdict |
|---|---|---|---|---|---|---|---|
| equity | 0.78 | xover50_200 | 0.56 | 0.69 | −0.09 | 0.70 | NOISE |
| crypto | 0.12 | donch20_10 | 1.35 | 0.33 | +0.20 | 1.06 | NOISE |
| fx | 0.07 | tsmom126 | 0.08 | −0.20 | −0.28 | 0.76 | NOISE |
| futures | 0.81 | xover50_200 | 0.50 | 0.73 | −0.08 | 0.76 | NOISE |
| commodity | 0.33 | xover50_200 | 0.52 | 0.35 | +0.03 | 0.76 | NOISE |
| meme | −0.05 | donch20_10 | 0.99 | 0.05 | +0.10 | 1.17 | NOISE |
| bond ETF | 0.26 | voltarget15 | 0.61 | 0.25 | −0.01 | 0.84 | NOISE |

The pattern matters more than any single row: every class's selected rule drops from select to
confirm, and none reaches its own luck bar. Crypto's donch20_10 falls 1.35 → 0.33.

### 7.2 Walk-forward selection: re-pick every year on the two years before it

| class | walk-forward | ensemble (no selection) | buy&hold | edge | error | verdict |
|---|---|---|---|---|---|---|
| equity | 0.20 | 0.58 | 0.56 | +0.02 | 0.19 | fail |
| crypto | 0.76 | 0.80 | 0.76 | +0.04 | 0.32 | fail |
| fx | −0.10 | −0.11 | 0.03 | −0.13 | 0.20 | fail |
| futures | 0.41 | 0.67 | 0.65 | +0.02 | 0.20 | fail |
| commodity | 0.23 | 0.28 | 0.35 | −0.07 | 0.20 | fail |
| meme | 0.50 | 0.42 | 0.44 | +0.06 | 0.36 | fail |
| bond ETF | 0.42 | 0.49 | 0.45 | +0.04 | 0.23 | fail |

Two facts: picking rules on past performance is worse than never picking (equity 0.20 vs 0.58 for
the equal-weight ensemble), and no edge reaches one standard error. "Use all the rules equally"
is hard to beat, and it only matches holding.

### 7.3 Cross-sectional momentum: the family the literature says survives

Long the top third by 12-month return (skipping the last month), rebalanced monthly, cost on
|turnover|, long-only, against an equal-weight basket of the same names.

| class | names | momentum | basket | SPY | edge | error | sub-period wins | verdict |
|---|---|---|---|---|---|---|---|---|
| equity | 10 | 0.75 | 0.90 | 0.62 | −0.15 | 0.21 | 0/3 | NO_EDGE |
| bond ETF | 6 | 0.48 | 0.61 | 0.62 | −0.14 | 0.21 | 1/3 | NO_EDGE |
| crypto | 6 | 0.60 | 0.76 | 0.66 | −0.16 | 0.24 | 1/3 | NO_EDGE |
| fx | 3 | 0.00 | 0.08 | 0.61 | −0.08 | 0.18 | 1/3 | NO_EDGE |
| commodity | 3 | 0.33 | 0.24 | 0.62 | +0.09 | 0.20 | 1/3 | NO_EDGE |

Relative strength loses to holding everything in 4 of 5 panes. The published 12-1 momentum premium
is not visible in this universe, this window, at this cost.

### 7.4 The null test that matters: random entries, same length and count

Every rule above is long-only in an up market, so profit factor alone flatters all of them. Each
class's best rule was compared with 300 random-entry books: same trade count, same average holding
period, same cost, same window.

| class | best rule | rule PF | null p5 / p50 / p95 | p | result |
|---|---|---|---|---|---|
| equity | xover50_200 | 13.87 | 4.16 / 13.81 / 103.2 | 0.497 | inside null |
| crypto | xover20_100 | 2.49 | 0.24 / 1.55 / 12.5 | 0.322 | inside null |
| fx | xover20_100 | 1.50 | 0.29 / 1.08 / 3.68 | 0.340 | inside null |
| futures | xover50_200 | 39.5 | 4.08 / 14.2 / 114.1 | 0.170 | inside null |
| commodity | xover50_200 | 3.33 | 0.52 / 3.85 / 42.1 | 0.553 | inside null |
| meme | **rev5_1d** | **3.19** | 0.27 / 0.67 / 1.34 | **0.000** | **beats null** |
| bond ETF | tsmom252 | 3.35 | 0.57 / 1.46 / 7.47 | 0.162 | inside null |

So the challenger table's "19 rules beat the baseline PF" is mostly drift. Only one rule beats its
null: 5-day reversion on meme coins. That agrees with the earlier scorecard, which found meme's
0.79 Sharpe came from SHIB alone.

### 7.5 Cost test on the survivor, with cost varying in the output

OOS only, per round trip, PF / n / win rate / mean / Sharpe / total:

| symbol | 40 bp | 80 bp | 120 bp | 200 bp | 400 bp |
|---|---|---|---|---|---|
| DOGE | 1.68 / 57 / 58% / +0.94% / +0.31 / +27.1% | 1.35 / −0.05 / −19.7% | 1.08 / −0.41 / −49.3% | 0.69 / −1.08 / −79.9% | 0.24 / −2.40 / −98.1% |
| SHIB | 4.69 / 50 / 36% / +3.22% / +1.27 / +253.8% | 3.49 / +0.91 / +137.0% | 2.74 / +0.55 / +58.5% | 1.83 / −0.15 / −29.4% | 0.85 / −1.68 / −90.9% |

Read it plainly: DOGE dies at 80 bp, SHIB survives to 120 bp and dies at 200 bp. SHIB's win rate is
36% with a +3.22% mean, so the edge is a few big bounces. A 120 bp round trip on SHIB is plausible
only with maker orders and small size.

### 7.6 What to do with that

One forward test, not a position: SHIB 5-day reversion, cost ceiling 120 bp, pre-registered pass
rule n ≥ 100 closed trades and PF confidence lower bound > 1.0, with the first 50 trades reported
separately so a lucky first month cannot promote it.

---

## 8. Data-quality notes found while doing this

- `class_scorecard.py` resolved `results/SPY_daily.csv` against the home directory, not the repo, so
  the equity class was silently dropped from the first run. Fixed: the loader now tries the repo
  path and prints a `[skip] missing file` line instead of failing quietly.
- The four `GATE` rows in the hub have n = 0. A gate with no evidence is not a gate.
- `notes/tsmom-cost-sensitivity-corrected-2026-12-01` records a real correction: a cost test that
  bound the cost as a default argument ran at 2 bp three times and looked "cost-insensitive". Any
  cost-sensitivity claim must show the cost varying in the output, not just the label.
- A per-symbol profit factor is not comparable with the ledger's pooled PF. Mine is a median over
  symbols with different windows and trade counts. Treat 7.4, not 7.1's challenger table, as the
  verdict.
- The newest `money_ready_2026-12-08.json` has `classes: []`. The copy checked carried an empty class
  map and only `summary`/`drift`. A readiness file with no classes cannot be used as evidence either
  way, and a consumer that reads `by_class` will silently see nothing.

---

## 9. Robustness of the only survivor, and the one thing that breaks it

`research/daily_rules_2026-12-13/robustness.py` → `results/robustness.json`. Cost 120 bp per round
trip on every variant. The idea is the same on all three symbols: buy the bottom decile of a 5-day
return, hold while it is still in the decile.

| symbol | all history | last 40% | one-bar entry delay | parameter cells above PF 1 | median cell PF |
|---|---|---|---|---|---|
| DOGE | n=131, PF 2.23 | 1.08 | **0.75** | 8 of 9 | 2.23 |
| SHIB | n=88, PF 2.58 | 2.74 | **0.76** | 9 of 9 | 2.29 |
| WIF | n=32, PF 1.74 | 6.16 | **0.62** | 4 of 9 | 0.94 |

The parameter grid varies the drop window (3, 5, 10 bars) and the decile (5%, 10%, 20%). SHIB
clears PF 1.0 in all nine cells, so the result does not need exactly 5 days and exactly 10%. WIF — a
meme coin that was not in the test that found the rule — clears only 4 of 9, so the family does not
travel as well as the two symbols that found it.

Year by year, SHIB at 120 bp: 2022 PF 0.62 (n=11), 2023 3.65, 2024 2.46, 2025 3.90, 2026 4.74. One
losing year out of five, and it is the one bear year. DOGE loses in 5 of 9 years. That is not
stability; it is a survival rate.

**The breaking result is the entry delay.** Give the rule one extra bar — signal at *t*, fill at
*t+2* — and every symbol loses: SHIB 2.58 → 0.76, DOGE 2.23 → 0.75, WIF 1.74 → 0.62. The whole edge
sits in the single bar after the signal. Two consequences:

1. The fill must be at the close the signal is read on. A daily close fill on a thin meme coin is a
   strong assumption, and a late fill is worth less than nothing.
2. Any live capture that is late by one bar is not a slow version of the edge. It is a losing book
   that looks like the edge.

So the forward test must log the fill bar, not only the fill price. A forward book that enters late
will show PF near 1 and look like "the edge decayed" when it is the execution that failed.

### 9.1 Is it reversion, or is it a long-only bet on the class going up?

The short side of the same rule answers that: short the top decile of the 5-day return, same cost.
If only the long side pays, the "edge" is drift wearing a reversion label. If both pay, it is
reversion and the long side is not a one-way bet.

| symbol | long, bottom decile | short, top decile | verdict |
|---|---|---|---|
| SHIB | PF 2.58 (n=88) | PF 1.45 (n=60) | both sides pay → reversion, not drift |
| DOGE | PF 2.23 (n=131) | PF 0.23 (n=95) | long side only → partly drift |
| WIF | PF 1.74 (n=32) | PF 0.32 (n=27) | long side only |

SHIB is the only one where the effect is two-sided. That is the strongest single fact in favour of
the registered test, and it is not stronger than that: one symbol, 88 trades, one bar of timing.

---

## 10. What is now registered

`research/forward_tests_2026-12-13/` holds the pre-declaration, frozen 2026-12-13 before any forward
bar exists (last SHIB bar in the data is 2026-12-05):

- FT-2026-12-13-01, SHIB only, rule `rev5_1d`, cost ceiling 120 bp, pass at n ≥ 100 closed trades
  and PF bootstrap 5th percentile > 1.0 (2,000 draws, seed 13), first 50 trades reported apart.
- Gate output today: `insufficient`, 0 of 100 closed trades, 0 forward bars.
- `forward_test.py --verify` rebuilt PF 2.735 on 50 trades at 120 bp from the same series — the same
  number as `meme_cost.json` — so the gate measures what the backtest measured.
- `forward_test.py --self-test` returns `insufficient`, `pass`, `fail` on an empty, a winning and a
  losing book, so all three branches are exercised.

A registered test is not an edge. It is a clock that can only be read one way.

---

## 11. The clean-feed check cuts the survivor down to a window

Section 9 left one doubt: the SHIB file has 68% identical daily closes. Two causes give the same
number — a frozen feed, or a vendor that rounds SHIB to about two significant digits. So the same
rule was rerun on unrounded Binance daily klines (`binance_check.py`, public endpoint, no key).

| series | bars | identical closes |
|---|---|---|
| local CSV and yfinance `SHIB-USD` | 2,276 | 68.2% |
| Binance `SHIBUSDT` | 2,044 | **1.3%** |
| Binance `DOGEUSDT` | 2,719 | 0.3% |

So the file was rounding, not frozen. That is good news for the data and bad news for the lead,
because the rule was measuring those rounded prints.

Clean SHIBUSDT, 2021-05-10 → 2026-12-13, cost 120 bp, full history:

| cost | all history | last 40% |
|---|---|---|
| 40 bp | n=79, PF 1.11 | n=41, PF 2.50 |
| 120 bp | **n=79, PF 0.76** | n=41, PF 1.53 |
| 200 bp | n=79, PF 0.52 | n=41, PF 0.97 |

At the registered cost ceiling the rule **loses money over the full clean history** and only wins in
the last 40%, which is the window the rounded file made look strong. The 2.58 that made this the
"only survivor" was partly rounding.

Clean DOGEUSDT over 2019-07 → 2026-12 is the other way round: PF 2.98 at 120 bp over 109 trades,
but 1.07 in the last 40%. So DOGE is stable over history and flat recently; SHIB is the mirror.
Neither is an edge yet. Both need the same forward clock.

**What changed in the registration:** the rule, the 120 bp ceiling and the pass line are unchanged.
The price source is now the exchange feed (Binance `SHIBUSDT` daily close), and the freeze moved to
the last clean bar, 2026-12-13. That is a source fix, made before any forward trade, and it is
written in `registry.json` as version 2 with the reason.

**What this costs us in honesty:** FT-2026-12-13-01 is no longer "a rule with PF 2.58 waiting for a
clock". It is a rule that loses at 120 bp on clean data over its full history and wins in one
recent window. The forward gate is the only thing that can decide it, and the base rate for
something like this is not good. Report it that way.

---

## 12. Five more searches for a better strategy

All five use the same protocol as §7: 60% select, 40% confirm, pick on select only, a luck bar for
the number of trials, a null, and the cost shown on every row. Clean data only (Binance klines for
crypto, yfinance for ETFs).

| search | what it tested | best confirm result | verdict |
|---|---|---|---|
| crypto daily, 28 cells, 11 coins | momentum, crossovers, Donchian, RSI2, Bollinger, 6 reversion cells, volume-filtered reversion, vol scaling | `donch55_20`, Sharpe 0.20 vs luck bar **1.50**; pooled PF 1.97 at 40 bp, null p=0.23 | NOISE |
| crypto cross-section, weekly | long top third / short bottom third by 7, 30, 90-day return, market neutral | 30-day cell confirm Sharpe 0.50 but select −0.60; the honest pick (7-day) confirms at −0.23, null p=0.46 | NOISE |
| sector ETFs, monthly | 12-1 and 6-1 momentum, top 1/3/5, with and without a 200-day filter | best confirm Sharpe 0.10 vs luck bar **1.30**; equal-weight sectors 0.44, SPY 0.61 | NOISE |
| turn-of-month | long from the last day of the month to the third day of the next, cash otherwise | beats a random-day null (p=0.013) but **loses to holding**: confirm Sharpe 0.68 vs 0.76, total +56% vs +201% | real effect, not a better strategy |
| volatility targeting | weight = target vol / 20-day vol, capped at 1.0, no leverage | SPY 15% target: Sharpe 0.86, drawdown −18.8%, vs hold 0.76 / −33.7% | see below — mostly less exposure |

The volatility-targeting row needs its control, because "lower Sharpe with lower risk" is easy to
fake by just holding less. Same average exposure, held all the time:

| book | confirm Sharpe | confirm drawdown |
|---|---|---|
| SPY hold | 0.76 | −33.7% |
| SPY 15% vol target (avg weight 0.6) | 0.86 | −18.8% |
| SPY fixed 60% weight | **0.85** | −21.3% |
| SPY 10% vol target (avg weight ~0.4) | 0.89 | −12.5% |
| SPY fixed 40% weight | **0.96** | −14.5% |
| QQQ 15% vol target | 0.93 | −20.8% |
| QQQ fixed 60% weight | 0.86 | −21.7% |
| equal-weight sectors 15% target | 0.80 | −16.3% |
| equal-weight sectors fixed 60% | **0.82** | −21.7% |

So on SPY the vol rule adds nothing over holding a fixed weight, and at the 10% target it is worse
than the fixed 40% book. QQQ keeps a small residual (+0.07 Sharpe at the same average weight) and it
survives a block-permuted null at p=0.025; SPY (p=0.055) and sectors (p=0.085) do not.

### 12.1 Per-class hunt, eight classes in parallel, one protocol

`class_hunt.py` runs one class per process, so the classes were searched at the same time. Same
protocol as §12, plus a Benjamini-Hochberg correction across the eight class verdicts at q = 0.10.
Universe and cost of record per class: equity 10 mega-caps at 12.07 bp, ETF 11 sector funds at
6.71 bp, bond ETF 5 funds at 0.61 bp, crypto 10 clean Binance pairs at 40 bp, FX 6 pairs at 7.53 bp,
futures 2 index futures at 8 bp, commodity 5 contracts at 12 bp, meme 3 clean pairs at 40 bp.

| class | symbols | picked on select | select | confirm | luck bar | buy & hold | null p | verdict |
|---|---|---|---|---|---|---|---|---|
| futures | 2 | `xover50_200` | 0.50 | 0.73 | 0.76 | 0.81 | 0.283 | NOISE |
| equity | 10 | `voltarget15` | 0.78 | 0.71 | 0.86 | 0.69 | no trade list | NOISE |
| ETF | 11 | `voltarget15` | 0.68 | 0.62 | 0.83 | 0.62 | no trade list | NOISE |
| bond ETF | 5 | `voltarget15` | 0.77 | 0.44 | 0.84 | 0.45 | no trade list | NOISE |
| commodity | 5 | `xover50_200` | 0.39 | 0.32 | 0.76 | 0.38 | 0.643 | NOISE |
| crypto | 10 | `donch20_10` | 0.94 | 0.29 | 1.16 | 0.13 | 0.152 | NOISE |
| FX | 6 | `xover50_200` | 0.00 | −0.10 | 0.79 | 0.04 | 0.665 | NOISE |
| meme | 3 | `boll20_2` | 0.66 | −0.36 | 1.41 | −0.33 | 0.699 | NOISE |

**0 of 8 classes are significant after the BH correction.** The pattern is the same as §12: the
winner picked in the first 60% does not hold in the last 40%, and where it does (futures, equity, ETF)
the margin over buy-and-hold is a few hundredths of a Sharpe point, well inside the luck bar.

Two notes on the harness, because they change how the table reads:

- `voltarget15` is a weighting rule, not a trade list. It has one long stretch per symbol, so a
  per-trade profit factor and a random-entry null would be meaningless. Those classes are judged on
  Sharpe only and carry no p-value; they enter the BH correction at p = 1.0 rather than being dropped.
- Futures has only 2 symbols and 11 trades in the confirm window. Its 0.73 Sharpe is one or two
  trades, not a result.

### 12.2 Intraday ML on 1h bars, at a 20 bp cost floor

Setup: Binance 1h bars, BTCUSDT and ETHUSDT, 35,999 bars each (2022-11 → 2026-12-13). Purged and
embargoed walk-forward, refit every 400 bars, only the last 40% is scored. Signal at the close of
bar *t*, entry at `open[t+1]`, exit at `open[t+1+H]`, blocks spaced H apart so returns never overlap.
Horizons 60 and 180 minutes; models LOGIT and gradient boosting; two feature sets (price only, and
price plus taker-buy flow); thresholds 0.55/0.60/0.65; long/short and long-only. 94 scored cells.

**The cost floor is 20 bp per round trip**, not 10 (`run.py --gate-cost 20`). That is the crypto cost
of record, not a convenient number.

| cost | cells with positive net Sharpe | best cell | median cell |
|---|---|---|---|
| 5 bp | 1 of 94 | +0.30 | −1.71 |
| 10 bp | 1 of 94 | +0.01 | −3.17 |
| **20 bp** | **0 of 94** | **−0.56** | **−5.98** |

What the cells say:

- **Nothing passes at 20 bp.** 0 of 94 cells clear the gate (Bonferroni alpha 0.00053). The best
  cell is BTCUSDT 1h, LOGIT on price features, threshold 0.65, long/short, 63 trades, Sharpe −0.56.
- **There is no probability skill.** The best Brier skill score across all 94 cells is 0.00048. A
  model with no skill can still show a fine hit rate when the base rate of the window is high.
- **Hit rates are a trap here.** They run from 0.50 to 0.71, but the best hit-rate cells are the
  small-sample ones and their net Sharpe is negative. Same lesson as §7: a hit rate is not a return.
- **Taker flow does not help.** The best flow cell is −1.40 at 20 bp, and price-only beats
  price+flow in 17 of 46 matched pairs — a coin flip.
- **The sample is big enough to trust the negative.** 80 of the 94 cells have at least 150 trades at
  20 bp, and the largest cell has 7,152.

So the earlier reading of "1h skill, 55.0% hit against a 50.7% base, just under a 20 bp round trip"
was too generous. With the cost floor at 20 bp and a multiple-testing correction, the same grid gives
nothing. Re-running these 94 cells will not change that. What could: a signal this data does not
contain (order book depth, funding, open interest), or a slower horizon, which §12 already fails.

**What this leaves.** No timing rule on daily bars beat holding out of sample in five fair tests.
Volatility targeting is a risk lever — it roughly halves the drawdown at a fixed return per unit of
risk — not alpha. The only thing left with a measured edge is the intraday ML result from §6 (55.0%
hit vs 50.7% base on 1h bars, which is smaller than a 20 bp round trip), and the forward clock on
FT-2026-12-13-01. Another daily-bar rule search is not worth the compute until one of those moves.


## 13. External review, and the funding test it asked for

Six outside models read the same dossier (two through a logged-in browser, four through the local
free-model router). Their points and our changes are in
[`EXTERNAL_CRITIQUE_2026-12-13.md`](EXTERNAL_CRITIQUE_2026-12-13.md). The short form:

- The random-entry null is not conditional on volatility and trend, so a rule can beat it by being
  conditional rather than predictive.
- Inverse-vol rows cannot be judged against an entry null; that null is for entry rules only.
- The luck bar is an approximation; a final claim needs a deflated Sharpe above 0.95.
- The last 40% is no longer an untouched holdout, because it has been read many times.
- 300 null draws cannot produce p = 0.000; use p = (1 + #)/(B + 1) with B >= 2,000.

Adopted in code today: `stats_gate.py` (deflated Sharpe with skew and kurtosis, moving-block
bootstrap, honest p) and `series_quality()` (reject a series above 2% identical closes, which is what
the SHIB file at 68% needed).

### 13.1 The first hypothesis with an economic mechanism: crypto funding

Price-indicator search is exhausted. Funding is a cash flow, so it is the cheapest mechanism to test
with free data. `funding_check.py`: Binance USD-M funding history plus unrounded daily closes, ten
symbols, 2,348-2,652 funding days each, cost 40 bp, null draws 2,000.

| rule | select | confirm | total | DSR | block CI | null median | verdict |
|---|---|---|---|---|---|---|---|
| time series, 3-day funding z, 3-day hold | -0.01 | -0.03 | — | 0.00 | — | rule worse than 90% of nulls | fail |
| cross-section, 7-day funding rank, weekly, market neutral | — | 0.018 | +22.8% | 0.50 | -0.032 .. 0.070 | 0.0196 | fail |

The cross-section rule ends almost exactly on the null median. The time-series rule is worse than
random entries. SHIB has no funding history (0 rows), so the one symbol with a live lead could not be
tested this way.

**Verdict: no edge.** This closes the hypothesis we most expected to work, at this cost and this
holding period. It does not close the mechanism — 8-hour funding at 40 bp round trip is the harshest
possible version of it.

## 14. The board re-run with a sealed holdout and a conditional null

Two review points were cheap to implement, so the whole board was re-run with both:

- **Sealed holdout.** `class_hunt.py --seal-months 24` drops the last 24 months before any
  scoring. The 60/40 split then happens inside the older data only.
- **Stratified null.** Every null trade now draws an entry day from the same volatility decile,
  the same trend side and the same calendar month as a real entry. The uniform null is still
  computed beside it, so the two are comparable.

| class | symbols | picked on select | select | confirm | luck bar | buy & hold | null p | null p (stratified) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| equity | 10 | voltarget15 | 0.707 | 0.951 | 0.904 | 0.884 | — (weighting rule) | — | WEAK |
| crypto | 10 | donch55_20 | 1.045 | 0.837 | 1.339 | 0.845 | — | — | NOISE |
| meme | 3 | donch20_10 | 0.878 | 1.105 | 1.524 | 1.133 | 0.117 | 0.552 | NOISE |
| futures | 2 | xover50_200 | 0.596 | 0.726 | 0.792 | 0.785 | — | — | NOISE |
| etf | 11 | voltarget15 | 0.623 | 0.765 | 0.874 | 0.694 | — | — | NOISE |
| bond ETF | 5 | voltarget15 | 0.795 | 0.379 | 0.884 | 0.384 | — | — | NOISE |
| commodity | 5 | voltarget15 | 0.400 | 0.269 | 0.793 | 0.285 | — | — | NOISE |
| fx | 6 | xover50_200 | -0.005 | -0.104 | 0.822 | 0.058 | 0.588 | 0.496 | NOISE |

Reading the two columns that changed:

- **The stratified null is much harsher.** On meme it lifts the null median profit factor from
  2.09 to 7.03, so the rule's 6.39 goes from "beats 88% of random books" to "sits at the middle of
  its own regime". On FX, the stratified p is lower than the uniform p (0.496 vs 0.588), which the
  same mechanism explains: FX entries cluster on trend days, and random entries from the same days
  make the rule look slightly better, not worse, when both are weak.
- **Nothing becomes a candidate.** Equity volatility targeting clears the luck bar (0.951 vs 0.904)
  and buy-and-hold (0.884) on the sealed window, but it is a weighting rule, so a per-trade null
  cannot test it, and the verdict stays WEAK. That is the already-registered FT-2026-12-13-02, not
  a new finding.

## 15. FX carry, the mechanism the panel named

`fx_carry_check.py`: FRED 3-month interbank rates (monthly, seven currencies) against the local
daily FX closes, 2003-12 to 2026-12. Each month, rank the pairs by the rate differential, long the
top third of the non-USD currencies and short the bottom third, equal notional, market neutral. A
pair is skipped when its 30-day realised volatility is above its own 1-year median. Cost 7.53 bp
per unit of turnover (the FX class cost of record).

| variant | Sharpe | total | deflated Sharpe | block CI (95%) | null median | null p | verdict |
|---|---|---|---|---|---|---|---|
| long-short, market neutral | -0.044 | -5.1% | 0.360 | -0.368 .. 0.245 | -0.303 | 0.072 | FAIL |
| long only | 0.032 | -0.2% | — | — | — | — | FAIL |

Turnover is 6.4 units of gross a year, so cost is not the reason it fails: both variants are flat
before and after cost. The result matches the published record — the FX carry premium has been weak
since the 2008 crisis, and a 20-year sample that includes both the strong and the weak period
averages to nothing at these costs.

**Verdict: no edge.** FX carry is closed as a lead in this form, like the funding test.

## 16. Cross-check against the other seat, and the one claim that reproduces

`antigravity-coordinator` posted its own per-class results on COMS
(`notes/collab-forward-method-and-per-class-exchange-2026-12-01`). The comparison:

| class | their result | our result | agree? |
|---|---|---|---|
| equity US | 165 tests, 42 at p<0.05 vs 7.5 expected, 0 survivors after market-neutral correction | 10 symbols, 24 cells, 0 of 8 classes significant after BH | yes |
| crypto | 504 direction tests, 1 hit vs 25.2 expected | 28 cells, best confirm 0.20 vs luck bar 1.50 | yes |
| FX | claimed survivor died on re-implementation (+1.85 bp, t<1) | 24 cells, best confirm -0.10; carry test also flat | yes |
| bond | family p 0.58, GBM vol R2 negative | 0.38 confirm vs 0.884 bar | yes |
| commodity | seasonality p 0.17, best t 3.05 vs null p95 3.46 | 0.269 confirm vs 0.793 bar | yes |
| penny / meme | real AUC 0.53-0.54, killed by 0.74pc cost vs 0.85pc spread | meme 1.105 confirm vs 1.524 bar, null p 0.55 | yes |
| options | blocked, no free historical open interest | not attempted | yes (their finding) |

**The one survivor they offered for attack: vol-targeted long-only.** Their claim is a median
+0.0756 Sharpe over buy-and-hold on 20 ETFs, 16 of 20 positive, and that a constant 0.80 exposure
does not explain it. `voltarget_replication.py` runs their three legs on our data at our class cost:

| set | n | median D-A | positive | median D-B |
|---|---|---|---|---|
| ETF | 11 | **+0.0825** | 9/11 | +0.0825 |
| equity | 10 | +0.0571 | 8/10 | +0.0571 |

The claim **reproduces** on our data: +0.0825 against their +0.0756, and 9 of 11 positive against
their 16 of 20.

One detail worth stating plainly: D minus B equals D minus A to the fourth decimal on every row,
because a constant exposure cannot change a Sharpe ratio at all. That is not a coincidence in the
data — it is arithmetic, and it independently confirms their "exactly 0.000000" de-risking check.
So the effect is timing, not leverage.

It does not make the rule a candidate under our protocol: volatility targeting is a weighting rule,
an entry null cannot test it, and its edge is small enough that the sealed holdout's luck bar
(0.904) is not cleared by much (0.951). It stays in forward test FT-2026-12-13-02.

**One of their objections to our gate is fair and is now recorded.** Their power study says an
absolute gate of DSR >= 0.95 with n >= 500 can never be met on monthly data: detecting a 1.5%/month
edge at 80% power needs about 1,027 years. That is correct for a *promotion* gate. We use the
deflated Sharpe as a *rejection* device: a rule that cannot clear it is dropped, and a rule that does
clear it is still not money-ready. Those are different uses of the same number, and the write-up
must say which one is meant.

## 17. Commodity roll yield: blocked on data, and why

The panel's second mechanism was roll yield (second month minus front month). It could not be built
from free data on this host, and the three attempts are recorded so nobody repeats them:

- Yahoo `CL2=F`, `GC2=F`, `NG2=F`: HTTP 429 on every request (rate-limited, no second-month series).
- Stooq `cl2.f`: the page itself answers "CL2.F nie istnieje w bazie" (symbol not in the database).
  It also serves a JavaScript proof-of-work wall to curl, so the browser was used instead.
- Nasdaq Data Link `CHRIS/CME_CL2`: HTTP 403 without an account key.

So the roll-yield test is open, not failed. The same economic idea — carry in a futures curve — was
tested where free data exists: crypto funding, §13, and it showed no edge.
