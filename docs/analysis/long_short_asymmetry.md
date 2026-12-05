# LONG / SHORT Asymmetry — Per-Class Direction Analysis & Verdict

**Generated:** 2026-12-05
**Sources:** `forward_capital_sim_2026-12-05.json` (repo report copy; scratch copy was pruned), `reports/forward_observations.jsonl` (475 per-trade rows with side & benchmark leg), `docs/strategy_hub/strategies_hub.json` (284 strategies), `backtest_vs_live_reconciliation.md`.

Reconciliation check: per-trade reconstruction from the observations ledger (side-adjusted exit return minus slippage ≈ net_pct) reproduces the report's by_side figures — SHORT n=209, sum ≈ +$1,245✓; LONG within ~$16 of −$786.38 (one IEF pilot row difference + rounding).

---

## 1. Per-Class Direction Table (Forward Book, $1,000 fixed notional)

| Asset Class | Side | n | Win% | Mean % | Sum P&L |
|---|---|---|---|---|---|
| CRYPTO | SHORT | 209 | 52.2% | +0.596% | **+$1,245.08** |
| CRYPTO | LONG | 245 | 33.9% | −0.261% | **−$640.04** |
| ETF | LONG | 18–19 | ~16% | −1.133% | **−$203.95** |
| COMMODITY | LONG | 2 | 100% | +2.880% | +$57.60 |
| ETF | SHORT / COMMODITY SHORT | 0 | — | — | — |

**Q1 answer:** LONG is net-negative in **CRYPTO (−$640)** and **ETF (−$204)**, and also lost on all live commodity positions except NG=F. SHORT is net-positive **only in CRYPTO (+$1,245; 52.2% win)**. There are **zero SHORT trades in ETF, COMMODITY, EQUITY** — short "success" is entirely a crypto phenomenon. Live-position corroboration: SPY LONG −0.50%, VXX SHORT +6.37% (the only profitable live directional trade is also a short).

## 2. Concentration of Short Outperformance — **HIGHLY CONCENTRATED (one hypothesis)**

- **100% of SHORT-side profit comes from a single hypothesis: `H-119`** (family entry: RSI(14, 1h) 50–70 inside the US session — crypto mean-reversion). 209 trades, +$1,245, 52.2% win. `hypothesis_links.json` lists H-119 only as a *candidate* link (`crypto_rsi5070_us`) — it is not even a declared hub strategy.
- **Within H-119, profit is symbol-broad:** 21 symbols traded short; 17 of 21 were net-positive. Top symbols: NEAR +$287 (76.9% win), STX +$174, ARB +$139, WIF +$134; top-3 symbols ≈ 48% of short sum. Losses on BTCUSDT (−$51), SEI, FLOKI, INJ shorts are minor.
- Verdict: **hypothesis-concentrated, symbol-broad.** The asymmetry is one strategy family on one class, not a portfolio-wide short edge. Remove H-119 and the short book is empty — with it, the whole forward book is net-negative if H-119's own LONG leg (227 trades, −$601, 34.4% win) stays.

## 3. Is Short-Beta a Plausible Explanation? — **Largely yes: profits ≈ bear-drift beta, not directional skill**

- `benchmark_leg_ret` (present on ~92% of rows) is a **side-adjusted buy-hold of the same symbol over the same window** — a matched naive benchmark.
- CRYPTO SHORT: mean net ≈ **+0.55%** vs matched short-leg ≈ **+1.46%** → mean excess **−0.91%/trade**; only **~42% (87/205)** of short trades beat the matched leg. The instruments fell ≈ −1.46% on average during short windows (raw move), so a plain short captured ≈ +1.46% — **more** than the strategies did after timing and costs. The short "edge" over zero is essentially the bear-side drift of the window itself.
- The same drift punished the long side: during LONG windows the matched leg fell ≈ −4.29% on average; longs' large positive excess (+4.17%) reflects loss-cutting/early exits, but mean P&L still negative (−0.26%, 33.9% win).
- **No SPY-side short data exists:** SPY appears only as LONG (control sleeve opened 2026-12-03; H-2026-11-19-03 gap-fade trades, mostly losing). The SPY buy-hold benchmark is unresolved — hub audit `BH-SPY` verdict = `INSUFFICIENT_N` (n=12 < 20). So a direct SHORT-vs-SPY test is not possible; the matched-leg evidence above, plus the bear drift evident in the long windows, is the strongest available indication that short outperformance is regime/beta-driven rather than a durable short-side alpha.

## 4. Share of SHORT vs LONG Strategies in the Hub (284 strategies)

| Category | Count | Share |
|---|---|---|
| SHORT-only | 17 | **6.0%** |
| LONG-only | 198 | **69.7%** |
| BOTH / LONG/SHORT | 62 | 21.8% |
| FLAT (no side) | 7 | 2.5% |

Short-only strategies are rare and scattered (CRYPTO 2, OPTIONS 4, EQUITY 4, FOREX 0 short-only...). The long-side dominance of the hub has not been validated by the forward book.

---

## Verdict

**DIRECTIONAL ASYMMETRY CONFIRMED, but read as REGIME EFFECT, not alpha.** LONG loses across CRYPTO (−$640, 33.9% win) and ETF (−$204, ~16% win); SHORT wins only in CRYPTO (+$1,245, 52.2%) and **all short profit is concentrated in a single candidate hypothesis (H-119, crypto RSI(14,1h) session mean-reversion)** — broad across 21 altcoin symbols but no other class or family contributes. Excess-return analysis shows the shorts *underperform a matched same-direction buy-hold* (excess ≈ −0.91%/trade, only ~42% beat the leg): the profit comes from bear-side drift (negative beta capture) during the forward window, not from timing skill. No SPY-short exposure exists to test vs index directly (BH-SPY insufficient n). Hub composition is long-heavy (≈70% LONG-only vs 6% SHORT-only), meaning current forward results depend almost entirely on one unsanctioned short hypothesis surviving a bear regime — fragile, and the long book should be treated as unproven in the current market until classes are re-tested side-separated.

**Recommendations:** report all backtests LONG/SHORT separated (per reconciliation #5); investigate H-119's excess-over-leg under a proper benchmark; do not extrapolate short edge beyond the current bear window.
