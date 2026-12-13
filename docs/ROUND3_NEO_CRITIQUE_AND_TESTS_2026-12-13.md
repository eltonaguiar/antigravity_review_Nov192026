# Round 3 — external critique of best/worst strategies per class, then tested

date: 2026-12-13 18:13:19 EST · paper only, zero capital, no trade recommendations
input sent: measured per-class results, costs, and the promotion gates (PF_OOS>1.2, bootstrap CI excluding zero,
n_OOS>=100, DSR, PBO<0.5). Prompts saved verbatim in `C:\Users\zerou\diag\neo_critique\prompts.json`.

## 1. What the browser panel actually produced: nothing
Attempted through BrowserOS neo (:9010), both documented paths:
- **Google AI Mode** (`google.com/search?udm=50&q=<prompt>`): page reached "AI Mode response is ready", but
  `main.innerText` returned 6,078 chars of the echoed prompt plus a web-results block and **zero answer text**.
  Re-read twice, 15 s apart, identical length -> not a streaming lag.
- **Gemini** (`gemini.google.com/app`, new tab): `act kind=fill` returned `ok`, composer then read EMPTY, and
  `document.querySelectorAll('model-response').length === 0` afterwards. This is the known "act reports ok,
  page never received it" trap.
Conclusion recorded rather than worked around: neo is not currently serving these two web UIs from this box.
The critique was therefore obtained through the provider API instead (3 models x 3 class briefs = 9/9 answers,
25 s): `free/claude-opus-4.6`, `free/deepseek-v4.1-flash`, `free/glm-5.3`. Saved in `neo_critique/critiques.json`.

## 2. What the models agreed on (consensus items only)
- CRYPTO, 2 of 3: **drop the 100-bar leg**, test 20/50 only.
- CRYPTO, 2 of 3: **cap per-symbol weight** (2x equal weight) so vol-scaling cannot concentrate the book.
- CRYPTO, 1 of 3 each: lag the vol estimate one bar (already true in our code), crisis veto on portfolio vol,
  fill at T+2, per-symbol cost instead of a flat 10 bps.
- EQUITY/ETF: fix the n=8 MA50/200 cell before interpreting it; invert the KELT short leg; DONCH55 with matched
  holding period; volatility-scaled sizing on KELT.
- FX/COMMODITY/FUTURES, unanimous: **stop adding challengers to FUTURES** (baseline 1.286 wins), and treat the
  commodity hysteresis result as a gold-only artifact or kill it.

## 3. Tested now (pre-registered before running: 6 variants, 1 dataset)
Crypto, 8 USDT pairs, 1,000 daily bars, next-open fills, 10 bps/side, 70/30 walk-forward.

| variant | OOS Sharpe | OOS max DD | symbols better than base |
|---|---|---|---|
| base 20/50/100 (current) | 0.816 | 0.088 | — |
| **no-100 (20/50)** | **1.530** | 0.077 | **6/8** |
| single 120-bar | -0.484 | 0.228 | 1/8 |
| cap 2x equal-weight | 1.027 | **0.052** | 6/8 |
| fill at T+2 | 0.816 | 0.088 | 2/8 |
| crisis veto (top-decile vol) | 0.858 | 0.086 | 4/8 |

## 4. Validation of the two that moved
| test | no-100 (20/50) | cap 2x equal-weight |
|---|---|---|
| OOS Sharpe vs base | +0.71 (1.530 vs 0.816) | +0.21 (1.027 vs 0.816) |
| bootstrap 95% CI of OOS mean | [-0.0001, 0.0015] — **includes zero** | diff CI [-0.0003, 0.0002] — **includes zero** |
| first half of sample | **-0.265 vs base -0.194 (worse)** | -0.253 vs -0.194 (worse) |
| second half | 1.114 vs 0.767 | 0.951 vs 0.767 |
| in-sample Sharpe | **0.024 vs base 0.112 (worse)** | — |

**Verdict: neither is promotable.** The no-100 variant reproduces exactly the failure mode we already caught in
commodities: it looks strong on the full sample, is *worse* in the first half, and its whole advantage sits in the
second half of the data. An improvement that appears only out-of-sample while being worse in-sample is a regime
artifact, not an edge. The cap variant is a genuine **risk control** (max DD 0.088 -> 0.052) with an unproven
alpha component, and is the only item from this round worth carrying forward as a risk setting rather than a
signal.

## 5. Standing conclusions updated
- FUTURES: no new challengers. Baseline 1.286 stands. All three models said the same thing independently.
- COMMODITY: hysteresis is gold-only at best; disjoint windows already failed it.
- FOREX: cost-bound; nothing survives above ~7.5 bps/side.
- CRYPTO: current 20/50/100 + vol target remains the champion at 0.816 on this dataset; the trimmed-lookback
  claim needs a second, independent dataset before it can even be re-tested properly.

## 6. What would change the verdict
A second crypto dataset (different venue or period) where no-100 beats base in BOTH halves. Until then this is
`NOT_PROVEN` and stays out of the live lane. Trial count this round: 6 variants + 2 validation runs; DSR should
be applied before any of them is revisited.

---

# Addendum — second dataset, DSR, and what the weight cap actually is

date: 2026-12-13 18:28:22 EST

## 1. Re-test of the 20/50 claim on an independent dataset
Pre-registered rule: replicate iff no-100 beats base on OOS Sharpe AND in BOTH halves AND the bootstrap CI of the
difference excludes zero. Data: **Yahoo daily, 5y, 8 majors, 1,826 bars, OOS from 2025-06-12** — different source,
different length, different period from the 1,000-bar panel used in round 3.

| measure | base 20/50/100 | no-100 20/50 |
|---|---|---|
| OOS Sharpe | 0.900 | **1.096** |
| full-sample Sharpe | 0.545 | 0.615 |
| first half | 0.621 | **0.636** |
| second half | 0.477 | **0.598** |
| symbols better | — | 5 of 8 |
| bootstrap CI of the OOS difference | — | **[-0.00020, +0.00032] — includes zero** |

**Verdict: NOT_REPLICATED.** The direction survives on the independent data (both halves positive, unlike dataset 1
where the first half was worse), but the effect is statistically indistinguishable from zero and only 5/8 symbols
improve. Honest classification: *directionally consistent, not significant.*

## 2. Deflated Sharpe over the trial family (12 trials)
Trials: 6 variants x 2 datasets. Expected max Sharpe under the null from that family: **SR0 = 1.053**.
- no-100 on the independent dataset: SR 1.096 -> **DSR 0.788** (below the 0.95 bar).
- no-100 on the original dataset: SR 1.530 -> DSR ~1.0 by the formula, but that dataset already failed the
  half-split test, so the high DSR is not a rescue; it shows how much T and family variance drive the statistic.
Also note `(30,60,120)` scored 1.684 and 1.046 — a *different* lookback set performs like the 20/50 one. When several
neighbouring parameter sets land within noise of each other, that is the signature of selection noise, not of a
special lookback pair.

## 3. The weight cap: what it actually is
| dataset | cost assumption | base SR | cap 2x-equal SR | max DD base -> cap | turnover |
|---|---|---|---|---|---|
| ds1 (1000 bars) | 10 bps | 0.816 | 1.027 | 0.088 -> 0.052 | -41.5% |
| ds1 | **0 bps** | 0.958 | 1.117 | — | — |
| ds2 (1826 bars) | 10 bps | 0.900 | 1.007 | 0.104 -> 0.073 | -41.8% |
| ds2 | **0 bps** | 1.021 | 1.085 | — | — |

It survives at zero cost on both datasets (+0.158 / +0.064 Sharpe), so it is not purely a cost artefact — but the
bootstrap of the *mean* difference includes zero on both ([-0.0315%, +0.0244%] and [-0.0263%, +0.0127%]).
**Interpretation: the cap raises Sharpe by cutting volatility, not by adding return.** That is a legitimate risk
setting (drawdown 0.088 -> 0.052, 0.104 -> 0.073, on 40% less turnover) and an illegitimate "edge". Adopt as a
sizing rule, never as a signal, and never quote it as alpha.

## 4. Net position after round 3 + addendum
- CRYPTO champion unchanged: 20/50/100 + 15% vol target, OOS 0.816 (ds1) / 0.900 (ds2).
- no-100: NOT_PROVEN (directionally consistent, DSR 0.788, 5/8 symbols).
- cap 2x-equal: **carry forward as risk control only**, 40% less turnover and ~40% lower max DD on both datasets.
- Nothing promoted. No class baseline dethroned. Paper only.
