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

## 7. Data-quality notes found while doing this

- `class_scorecard.py` resolved `results/SPY_daily.csv` against the home directory, not the repo, so
  the equity class was silently dropped from the first run. Fixed: the loader now tries the repo
  path and prints a `[skip] missing file` line instead of failing quietly.
- The four `GATE` rows in the hub have n = 0. A gate with no evidence is not a gate.
- `notes/tsmom-cost-sensitivity-corrected-2026-12-01` records a real correction: a cost test that
  bound the cost as a default argument ran at 2 bp three times and looked "cost-insensitive". Any
  cost-sensitivity claim must show the cost varying in the output, not just the label.
- The newest `money_ready_2026-12-08.json` has `classes: []`. The copy checked carried an empty class
  map and only `summary`/`drift`. A readiness file with no classes cannot be used as evidence either
  way, and a consumer that reads `by_class` will silently see nothing.
