# Round 5 — cross-check vs koda, cost survival on the live ledger, and the neo research panel

date: 2026-12-14 08:42:33 EST · paper only, zero capital

## 1. Cross-check against koda (`notes/2026-12-13/koda-baseline-per-class-challengers-2330z`)
Koda's provenance work is **CONFIRMED** by independent recomputation, and it changes the standing table: the class
baselines in `intrabar_truth_by_class.json` carry **no costs inside** (`intrabar_pnl_pct` is (exit-entry)/entry,
taken at face value) and only TP/SL-resolved rows are in the population (TIME_EXIT excluded), covering ~51.5% of the
resolved rows. Koda's 12 pre-registered challengers: 0 pass — same shape as our 0/15.

Koda's cost arithmetic reproduces on the **live** file (fetched 2026-12-14 13:12:03Z, n grew since the 20:59Z
snapshot: FUTURES 101 -> 103, pf 1.286 -> 1.333). Converting gross PF to net PF (cost charged on winners and
losers alike, per-class round-trip: CRYPTO 20 bps, EQUITY 10, ETF 10, FOREX 4, COMMODITY 8, FUTURES 6):

| class | n | PF gross | PF net | avg gross % | avg net % | verdict |
|---|---|---|---|---|---|---|
| CRYPTO | 3999 | 1.028 | **0.883** | +0.036 | -0.164 | fails |
| EQUITY | 431 | 1.146 | **1.052** | +0.158 | +0.058 | survives (thin) |
| FUTURES | 103 | 1.333 | **1.250** | +0.274 | +0.214 | survives |
| COMMODITY | 255 | 1.066 | 0.988 | +0.067 | -0.013 | fails |
| FOREX | 712 | 0.627 | 0.538 | -0.114 | -0.154 | fails |
| ETF | 75 | 0.080 | 0.073 | -1.862 | -1.962 | fails |
| MEMECOIN | 104 | 0.622 | 0.500 | -0.399 | -0.599 | fails |
| BOND | 43 | 0.293 | 0.256 | -0.351 | -0.411 | fails |

**Only EQUITY and FUTURES survive transaction costs on the live ledger**, and both are thin: n=431 and n=103
(FUTURES is below the n>=150 bar). This is the same conclusion koda reached ("flips three classes negative") with a
heavier crypto cost; my cheaper 20 bps RT still flips CRYPTO and COMMODITY.

## 2. Neo (BrowserOS neo, :9010) — working panel, 1 model answered
Neo was usable again from a fresh ChatPlayground tab: prompt sent, `tabs` + `snapshot` + `evaluate_in_page` worked,
the page hit Stop -> 0 stops in ~24 s and returned a 5-item ranked list from **ChatGPT-6 Luna** (only 1 of the
panel answered; `group/panel` roots were 0 so the harvest came from `document.body.innerText`). Answer saved at
`C:\Users\zerou\diag\neo_research\panel_2026-12-14.json`; the prompt is the verified round-4 state (champion
Sharpe, failed DSR, cap, symmetric-leg rejection, FOREX negatives, futures baseline gross of cost).
It ranked: (1) make the futures baseline cost-aware, (2) no-trade band on the crypto champion, (3) weight cap on
long-only KELT, (4) fixed equal-risk crypto/equity blend, (5) no-leverage vol target on KELT.

## 3. Two of those five tested immediately
- **(1) futures cost-aware — SURVIVES.** Net PF **1.250** at 6 bps RT (kill rule was net OOS PF <= 1.00). The
  baseline is not a cost phantom; it is however only n=103.
- **(2) no-trade band — NULL.** Band at 10%/20%/40% of one equal-weight slot: OOS Sharpe 0.816 -> 0.816 / 0.812 /
  0.798 (ds1) and 0.900 -> 0.902 / 0.899 / 0.918 (ds2); every mean-difference bootstrap CI includes zero. The signal
  does not change often enough for a band to matter, and the band cannot manufacture alpha — recorded as no effect.

Queued for the next pass: (3) cap on long-only KELT, (4) equal-risk crypto/equity blend, (5) no-leverage vol target
on KELT. Artifact: `C:\Users\zerou\diag\strategy_lane\round5_net_pf_by_class.json`.
