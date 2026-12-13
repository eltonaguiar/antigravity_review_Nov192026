# Round 2 — per-asset-class challengers: what survived, what died (paper only)

date: 2026-12-13 17:26:24 EST
scope: PAPER ONLY, zero capital, no trade recommendations.
base commit before this doc: 9b02505

Every test below was pre-registered with its pass rule written down BEFORE the OOS number was computed.
Results are reported in that order: rule, then outcome. Raw files live under
`C:\Users\zerou\diag\strategy_lane\round2_*.json` and `scratch\round2_multiclass_*`.

## 1. CRYPTO — HAR forecast sizing with an IS-only selection gate: REJECT
- Rule: selected sizing must beat all-trailing OOS **and** win on >= 6 of 8 symbols.
- Outcome: portfolio Sharpe 0.404 (all-trailing) vs 0.570 (IS-selected) — rule (i) passed.
  Rule (ii) **failed**: only **2 of 8** symbols improved. Verdict: **REJECT**.
- Why the portfolio number is not rescued: the gain is carried by a minority of symbols, which is exactly
  what a per-symbol gate is supposed to prevent. A mean plus a 2/8 hit rate is a selection illusion.

## 2. FOREX — the +0.12 replicated on a disjoint window: NOT_REPLICATED (twice)
First pass used fixed ±1 sizing by mistake, so it was re-run with the published spec
`position = clip(0.15/(sigma*sqrt(252)),0,3) * state`.

| sizing | window A | window B | verdict |
|---|---|---|---|
| fixed ±1 (wrong, kept for the record) | +0.03 | -0.04 | NOT_REPLICATED |
| **vol-target (correct spec)** | **-0.41** | **+0.64** | **NOT_REPLICATED** |

HOLD ladder under the correct spec: HOLD=5 A -0.33 / B +0.53; HOLD=10 A -0.41 / B +0.64;
HOLD=20 A -0.49 / B +0.49; HOLD=30 A -0.61 / B +0.43. Window A is negative at EVERY hold length,
so the "+0.12" was a full-sample average of two opposite regimes, not an edge. Per-symbol OOS trade counts
were 2-6, i.e. the test is also underpowered.

## 3. FOREX — cost sensitivity: the edge dies at ~7.5 bps/side
| bps/side | Sharpe | return | max DD | turnover/yr |
|---|---|---|---|---|
| 1 | 0.31 | 5.2% | -12.5% | 60.0 |
| 2 | 0.26 | 4.5% | -12.9% | 60.0 |
| 3 | 0.21 | 3.8% | -13.3% | 60.0 |
| 5 | 0.12 | 2.4% | -14.2% | 60.0 |
| 8 | -0.03 | 0.2% | -15.7% | 60.0 |
| 10 | -0.12 | -1.2% | -16.7% | 60.0 |
Cost share is ~100% of |gross|. This is the honest reading of any FX result in this lane: it is a bet on
execution quality, not on a signal. At the 4 bps round-trip the challenger sweep charges, it cannot work.

## 4. COMMODITIES — the best-looking full-sample result FAILED replication
Full sample: hysteresis HOLD=10 with vol-target sizing gave SR 0.30 at 5 bps and still 0.26 at 10 bps with
only 12 trades/yr — the most cost-insensitive positive result produced in this lane. On two disjoint
500-bar windows:

| symbol | window A SR | window B SR |
|---|---|---|
| GC=F | 0.24 | 0.87 |
| CL=F | -1.01 | -0.12 |
| NG=F | -0.16 | -0.96 |
| HG=F | -2.11 | 0.21 |
| SI=F | -0.5 | 0.94 |
| ZC=F | -2.49 | 0.34 |

Mean A = -1.01, mean B = +0.21; only 1 of 6 symbols positive in both. Verdict: **NOT_REPLICATED**.
One regime, not an edge.

## 5. Multiclass challenger sweep (non-crypto) — 0 of 15 cells qualify
3 strategies (DONCH20, MA50200, KELT) x 22 symbols = 66 configs, no tuning, 3,108 trades, next-open fills.
Candidacy required PF_OOS > 1.2 AND bootstrap CI excluding zero AND n_OOS >= 100.

| class | strategy | n_OOS | PF_OOS | win% | mean net% | 95% CI | candidate |
|---|---|---|---|---|---|---|---|
| ETF | DONCH20 | 54 | 0.795 | 29.6% | -0.437% | [-1.709,0.975] | not proven |
| ETF | MA50200 | 8 | 3.515 | 37.5% | 11.02% | [-6.766,38.463] | not proven |
| ETF | KELT | 52 | 1.51 | 44.2% | 0.652% | [-0.462,1.907] | not proven |
| EQUITY | DONCH20 | 70 | 0.566 | 25.7% | -2.341% | [-4.661,0.140] | not proven |
| EQUITY | MA50200 | 11 | 0.284 | 9.1% | -10.612% | [-21.007,2.827] | not proven |
| EQUITY | KELT | 59 | 0.925 | 39.0% | -0.275% | [-2.649,2.323] | not proven |
| FOREX | DONCH20 | 35 | 0.459 | 40.0% | -0.573% | [-1.189,0.067] | not proven |
| FOREX | MA50200 | 14 | 0.714 | 21.4% | -0.367% | [-1.744,1.202] | not proven |
| FOREX | KELT | 35 | 0.352 | 17.1% | -0.508% | [-0.925,0.019] | not proven |
| COMMODITY | DONCH20 | 16 | 1.322 | 37.5% | 1.673% | [-5.341,9.816] | not proven |
| COMMODITY | MA50200 | 2 | inf | 100.0% | 109.105% | [93.255,124.955] | not proven |
| COMMODITY | KELT | 15 | 4.529 | 46.7% | 6.183% | [-0.318,14.788] | not proven |
| FUTURES | DONCH20 | 42 | 0.471 | 33.3% | -3.116% | [-7.414,1.024] | not proven |
| FUTURES | MA50200 | 6 | 0.061 | 16.7% | -21.168% | [-34.609,-6.435] | not proven |
| FUTURES | KELT | 33 | 0.632 | 30.3% | -1.581% | [-4.764,1.950] | not proven |

**Zero candidates.** The binding constraint is sample size: the OOS window is ~5 months, so no cell reached
n=100. "Not proven" here means underpowered, not disproven. Only ETF (KELT 1.510 vs baseline 0.080) and
COMMODITY (KELT 4.529 vs 1.066) beat their class baselines, both on noise-sized samples.
EQUITY (0.925 vs 1.146) and FUTURES (0.632 vs 1.286) lose to their baselines outright.
Flagged anomaly: COMMODITY MA50200 shows PF=inf on **2 trades** — an artifact, reported and excluded.

Data note: Stooq's CSV endpoint returned an anti-bot JavaScript challenge for every symbol, so the sweep uses
the keyless Yahoo chart API (cached). Adjusted-close and futures-roll conventions differ between the two;
these numbers are not interchangeable with a Stooq run.

## 6. External theory check — what the models said, and what we still owe
Three models per question on HAR sizing, min-hold filters and hysteresis information content. The consensus
on Q1 was that HAR sizing mostly re-times leverage and that the risk-adjusted gain is regime-dependent and
often eaten by turnover — consistent with our measured 5/8-symbol result and our 2/8 gate rejection.
The extraction produced 25 traps, 10 proposed tests (with a cost ranking) and 20+ citations; the top
unrun items are: (a) regress hysteresis excess return on base return + turnover delta, (b) TAIR comparison,
(c) DSR (Bailey & Lopez de Prado 2014) before any adoption, (d) 2x2 hysteresis x min-hold design.

## Bottom line
Nothing in round 2 is promotable. Four independent attempts (crypto HAR gate, FX min-hold x2, commodity
hysteresis, multiclass sweep) all fail a pre-registered rule, and the failures are informative: the FX and
commodity results were regime artifacts, the crypto gain was symbol-concentrated, and the multiclass sweep is
underpowered by construction. The next run must either lengthen the OOS window or raise bar frequency so the
n >= 100 gate can be met honestly, and must include DSR to price the number of trials already spent.
---

# Addendum — the turnover-matched control, done correctly

The first worker to run this admitted its control "registered as 0.0 due to a computational bug in the
dir-change reconstruction". A control that does not trade cannot be turnover-matched, so its Sharpe
comparison was void. Re-ran it here: the base rule's position changes are executed with probability q,
q bisected per symbol until realised turnover matches the hysteresis variant, 200 seeds, 5 bps/side.
Turnover match is achieved (equities 75.9 vs 70.9; commodities 57.6 vs 57.9).

## EQUITIES
| symbol | base SR | hysteresis SR | turnover-matched control SR (mean±sd) | turnover base/hyst/ctrl |
|---|---|---|---|---|
| AAPL | 0.47 | 0.22 | 0.169±0.333 | 131.0/65.8/66.4 |
| MSFT | -0.43 | 0.11 | -0.461±0.496 | 101.0/63.1/63.0 |
| NVDA | -0.29 | -0.45 | 0.034±0.602 | 147.0/37.0/36.4 |
| JPM | -0.91 | -0.34 | -0.676±0.356 | 123.0/69.6/69.2 |
| XOM | -0.3 | 0.18 | -0.02±0.376 | 189.0/74.7/74.7 |
| KO | -0.04 | -0.15 | 0.112±0.273 | 145.0/101.9/101.2 |
| SPY | 0.39 | -0.06 | 0.412±0.1 | 77.0/116.5/77.0 |
| QQQ | 0.09 | 0.23 | 0.053±0.206 | 87.0/78.3/79.0 |


mean base **-0.128**, hysteresis **-0.033**, matched control **-0.047 ± 0.343**.
Hysteresis gains +0.095 over base; the matched control already captures +0.081 of it (~85%).
The residual +0.014 is an order of magnitude below the seed-to-seed sd. **Verdict: turnover effect.**

## COMMODITIES
| symbol | base SR | hysteresis SR | turnover-matched control SR (mean±sd) | turnover base/hyst/ctrl |
|---|---|---|---|---|
| GC=F | 0.18 | 0.94 | 0.334±0.251 | 137.0/87.1/87.1 |
| CL=F | 0.11 | 0.62 | -0.144±0.562 | 167.0/50.9/50.9 |
| NG=F | -1.33 | -0.84 | -0.358±0.491 | 217.0/26.1/26.9 |
| HG=F | 0.57 | 0.12 | 0.429±0.286 | 147.0/74.2/74.8 |
| SI=F | 0.76 | 1.13 | 0.763±0.321 | 189.0/49.1/49.0 |
| ZC=F | -0.77 | -0.16 | -0.849±0.629 | 157.0/58.3/58.8 |


mean base **-0.080**, hysteresis **+0.302**, matched control **+0.029 ± 0.423**.
Hysteresis gains +0.382; the control captures +0.109 (~28%), leaving +0.273 — but that residual sits
inside one sd of the control distribution. **Verdict: not a turnover effect, and still not proven.**

## Reconciling this with the window-split failure above
Commodities hysteresis is positive on the full sample and positive here, yet negative in disjoint window A
(-1.01) and positive only in window B. Those are not contradictory: the effect is real in some regimes and
reverses in others, and a what-if control run over one long sample cannot detect that. Time-splitting
outranks turnover-matching as a falsification test, and it already failed.

## Corrected bottom line
Round 2 now has a fifth rejection and one clarification: the equity hysteresis gain is **turnover, not
information**; the commodity hysteresis gain is **not** turnover but is **regime-dependent** and failed
replication. No challenger from round 2 is promotable, and no class baseline is dethroned.
