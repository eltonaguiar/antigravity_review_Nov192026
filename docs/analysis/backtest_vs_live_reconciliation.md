# Backtest vs Live Forward Reconciliation

**Generated:** 2026-12-05

**Sources:**
- Backtest: `backtest_by_asset_class.json` (per-class aggregate, strategy-level backtests)
- Forward: `forward_capital_sim_2026-12-05.json` → `forward.by_class` (474 paper-forward trades)
- Live: `forward_capital_sim_2026-12-05.json` → `live.positions` (4 open + 2 closed paper positions)

---

## 1. Per-Asset-Class Comparison Table

| Asset Class | Backtest mean_net_pct | Backtest win_rate | Forward n | Forward mean_pct | Forward win_pct | Live positions | Live avg net_pct |
|---|---|---|---|---|---|---|---|
| **CRYPTO** | +1.753% | 44.57% | 454 | +0.133% | 42.3% | 1 closed¹ | -12.697% |
| **EQUITY** | +1.116% | 55.61% | 0 | — | — | 0 | — |
| **ETF** | +0.799% | 57.52% | 18 | **-1.133%** | **16.7%** | 2² | +2.938% |
| **MEMECOIN** | +2.895% | 52.86% | 0 | — | — | 1 closed¹ | -12.697% |
| **FOREX** | -0.006% | 49.70% | 0 | — | — | 0 | — |
| **PENNY** | -2.753% | 33.81% | 0 | — | — | 0 | — |
| **COMMODITY** | +0.501% | 49.21% | 2 | +2.880% | 100.0% | 3³ | +2.851% |
| **BOND** | +0.025% | 45.71% | 0 | — | — | 0 | — |
| **FUTURES** | +0.067% | 46.82% | 0 | — | — | 0 | — |
| **OPTIONS** | +0.140% | 50.82% | 0 | — | — | 0 | — |

¹ DOGE-USD (meme/crypto) closed LONG -12.697% via STOP  
² VXX SHORT +6.373%, SPY LONG -0.496%  
³ CL=F LONG -6.673%, NG=F LONG +11.412%, NG=F LONG +3.814%

---

## 2. Detailed Class Analysis

### CRYPTO — Backtest: +1.753% mean, 44.57% win rate
**Forward:** 454 trades, +0.133% mean, 42.3% win rate, +$605 sum P&L. **Directionally corroborates** — both positive. However the forward mean (+0.13%) is **13× smaller** than backtest mean (+1.75%). The edge survives in direction but is severely attenuated in magnitude. The live DOGE-USD closed LONG lost -12.7%, but that's a single position in a meme token, not representative of the broader 454-trade forward record.

**Verdict: ⚠️ Partial corroboration — direction matches, magnitude gap is significant.**

### EQUITY — Backtest: +1.116% mean, 55.61% win rate
**Forward:** No trades. **No corroboration available** — the forward book has zero equity positions. This is itself notable: the backtest claimed a strong edge on equities but no equity strategy produced a forward signal.

**Verdict: ⚠️ Cannot corroborate — zero forward exposure despite 45 backtested strategies.**

### ETF — Backtest: +0.799% mean, 57.52% win rate
**Forward:** 18 trades, **-1.133% mean, 16.7% win rate, -$204 sum P&L. DISCREPANCY.** Backtest positive, forward strongly negative. The live positions are mixed: VXX short works (+6.37%) but SPY long doesn't (-0.50%). ETF long strategies specifically appear broken in forward trading — the forward's worst ETF losers (SPY -5.18%, USO -5.08%) confirm this.

**Verdict: ❌ Discrepancy — backtest edge fails to replicate forward. ETF longs are losing.**

### MEMECOIN — Backtest: +2.895% mean, 52.86% win rate
**Forward:** No dedicated by_class entries. The single live DOGE-USD position lost -12.7%. Memecoin backtests showed very high mean returns (+2.9%) but only 454 backtest trades across 1 universe symbol — thin evidence.

**Verdict: ⚠️ Cannot corroborate — no forward data. Limited backtest sample size (454 trades, 1 universe).**

### FOREX — Backtest: -0.006% mean, 49.70% win rate
**Forward:** No trades. **Absence corroborates** — the system avoided the slightly-negative-class, consistent with backtest suggesting no edge.

**Verdict: ✅ Absence consistent with backtest (no edge to exploit).**

### PENNY — Backtest: -2.753% mean, 33.81% win rate
**Forward:** No trades. **Absence corroborates** — the system correctly avoided the clearly negative class.

**Verdict: ✅ Absence consistent with backtest (strongly negative edge).**

---

## 3. By-Side Analysis (Forward Only)

| Side | n | Win% | Mean pct | Sum P&L |
|---|---|---|---|---|
| **LONG** | 265 | **33.2%** | **-0.297%** | **-$786** |
| **SHORT** | 209 | **52.2%** | **+0.596%** | **+$1,245** |

**SHORT drives all forward profitability.** The +$1,245 from SHORT more than compensates the -$786 from LONG, yielding net +$459 overall.

**What drives SHORT profits:**
- **Crypto altcoin shorts** are the primary engine. Symbols with high forward win rates (NEARUSDT 61.1%, WIFUSDT 62.5%, STXUSDT 58.8%, ENAUSDT 57.1%) are disproportionately SHORT winners, contributing +$690+ in aggregate.
- The `H-119` group (436 trades, +$644, 42.9% win) — primarily crypto mean-reversion/shorting strategies — accounts for the bulk.
- SHORT win rate (52.2%) exceeds backtest crypto win rate (44.6%), suggesting short-side crypto edge may be more robust than backtest implied.

**What drives LONG losses:**
- **Crypto longs underperform broadly:** ETHUSDT (39.3% win, -$29), ADAUSDT (35%, -$36), BTCUSDT (40.9%, -$7), JUPUSDT (40.9%, -$5) all negative on LONG side.
- **ETF longs are even worse:** only 16.7% win rate, -$204 sum.
- The 5 worst forward trades are ALL crypto LONGs (PUMPUSDT -10.2%, STRKUSDT -9.3%, NOTUSDT -6.2%, CHZUSDT -5.9%, OPUSDT -5.2%) from group H-119.
- ETF worst losers (SPY -5.2%, USO -5.1%) are also LONG.

---

## 4. Summary: Discrepancies

| # | Description | Severity |
|---|---|---|
| 1 | **ETF backtest positive (+0.80%), forward negative (-1.13%)** — largest outright reversal. ETF long strategies don't work in forward. | **High** |
| 2 | **Crypto forward mean (+0.13%) is 13× smaller than backtest (+1.75%)** — edge exists but severely attenuated. Possible overfitting or regime change. | **Medium** |
| 3 | **EQUITY (45 strategies) produced zero forward trades** — strong backtest edge never materialized. May indicate backtest survivorship bias or strategy universe disconnect. | **Medium** |
| 4 | **MEMECOIN too thin to verify** — 1 universe symbol, 454 backtest trades is a fragile data foundation. | **Low** |
| 5 | **LONG side (all classes) consistently loses (-0.30% mean) while SHORT wins (+0.60%)** — the directional split was not modeled in the per-class backtest aggregates. Backtest reported class-level blends that masked this asymmetry. | **Medium** |
| 6 | **FOREX/PENNY absence is consistent** — no discrepancy. | None |

---

## 5. Overall Verdict

**The live forward book partially corroborates backtest edges for CRYPTO (directionally) and correctly avoids FOREX and PENNY. However, the ETF edge failed to replicate (reversed sign), EQUITY produced zero forward exposure despite strong backtest signals, and the MEMECOIN evidence base is too thin to judge. The most actionable finding: the backtest's blended class-level aggregates concealed a stark LONG-vs-SHORT asymmetry — SHORT trades (52.2% win, +$1,245) drive all profit while LONG trades (33.2% win, -$786) lose across classes. Future backtest analysis should report LONG and SHORT separately.**
