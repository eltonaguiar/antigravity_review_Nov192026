# External Review Synthesis — 2026-12-01

Paper only. Zero capital. No trade recommendation.

## Sources

| Source | Model / channel | What it added |
|---|---|---|
| Agnes-3.0-flash | Sapiens AI, via ask4ais paste | Per-class verdicts; flagged HAR-3 "alpha" as a mislabel; flagged Antigravity's quick ledger as a category error; estimated Kilo SE ~26 bp |
| g4f API | `g4f.space/v1`, auto-routed | HAR-3 as NONE for trading; Diebold-Mariano vs GARCH(1,1) as the missing magnitude test; FX skew critique; feature-timestamp / feed-latency replication gap |
| External model A | g4f chat / provider paste | Magnitude is the closest predictable target; Kilo not promoted; FX sign-learning spec missing |
| External model B | provider paste | Recommends TSMOM + vol targeting; not tested in this estate, so labelled UNTESTED here |
| Mercury 3 | browser, Inception Chat | FX closest to predictable; the confirming test is a fresh OOS replication with realistic fills and net t > 2 |

## Consensus

1. **No asset class has a cost-surviving directional edge.** Every directional family failed after cost and family-wide correction.
2. **Magnitude is the only predictable target, and it is an overlay, not alpha.** HAR-3 R² commodities 0.424, bonds 0.407, FX 0.364, ETF 0.218; trailing 20-bar std beats it after turnover, and 0/16 model-minus-trailing CIs exclude zero.
3. **Kilo's forward ledger is not promoted.** 53/60 resolved, hit 60.38%, mean net +8.34 bp, t 0.32, DSR 0.417 (N=2); implied SE ≈ 26 bp; stock-only 57.1% / +3.7 bp, short beta.
4. **Antigravity's "quick forward" ledger is invalid for volatility claims.** It records `hit_momentum` / `hit_coinflip` over 17 symbols at a 4-minute horizon, not a vol forecast. Flag as plumbing only.
5. **The FX candidate is unreplicable as published.** +0.61 bp/event reimplementation vs 7.533 bp measured cost; missing sign-learning loss, candle thresholds, holding period, and feature timestamp relative to feed latency.
6. **H-272 is below persistence** (R² 0.62–0.87 vs 0.958–0.984) and stays NO_INCREMENTAL_SKILL. H-266 has AUC 0.6155 but no PnL mapping and no forward test.

## Corrections adopted

- **HAR-3 is OVERLAY, not ALPHA.** It forecasts risk; it does not generate directional PnL on its own.
- **Closest to high certainty: volatility magnitude** (commodities/bonds), not direction. The next test is Diebold-Mariano on 1-step forecast errors vs GARCH(1,1), plus Ljung-Box on residuals, plus a turnover-adjusted comparison to trailing 20-bar std.
- **Kilo must publish SE and the short/long composition**, not just hit rate and mean.
- **Antigravity must relabel the 4-minute ledger** as plumbing only and keep the vol test separate.
- **FX replication requires the full spec**: loss function, candle classification thresholds, entry/exit/holding period, and feature timestamp vs exchange feed latency.

## Rejected

- **Absolute promotion gates** (`t ≥ 2.8`, `DSR ≥ 0.95`, `500 samples`) as standalone rules. They are useful heuristics, but M-108 gates stay conjunctive and baseline-relative: incremental skill vs a naive baseline, net of measured cost, surviving block permutation and BH/Bonferroni.
- **TSMOM + vol targeting as a "proven" answer.** It is a reasonable prior from the literature, but this estate has not tested it; label UNTESTED, not validated.

## What would change the verdict

A forward, pre-registered test with a paired baseline leg, measured fills, and enough independent observations to clear a conjunctive gate. Nothing in the current pack meets that bar.

## Weak-source audit — AskAnyModel / Llama 3.3 70B (rejected)

Kept for the record, not used for any finding.

- **Mislabels the commodity number as stocks.** It assigns HAR-3 R² 0.424 to stocks; 0.424 is commodities. Stocks: HGB best cluster R² 0.286, ETF HAR-3 0.218, penny direction AUC 0.53–0.54.
- **Calls trailing 20-bar the crypto pick.** Trailing is the baseline, not the best model; HAR-3 best crypto cluster is R² 0.471, and trailing still wins after turnover.
- **Kilo audit omits the standard error.** +8.34 bp at t 0.32 implies SE ≈ 26 bp and a CI that includes large negatives; saying "not significant" without that number is incomplete. It also gives generic gates instead of a paired baseline, measured fills, and N ≥ 500.
- **Its forward-test design is incoherent.** "Long/short based on HAR-3 volatility forecast" has no direction; a volatility forecast cannot choose long or short. A buy-and-hold baseline is not matched for horizon or risk, costs are absent, and "outperforms" has no threshold.
- **It claims no arithmetic error.** The FX median excess is +1.85 bp against a 7.533 bp round trip; the Kilo CI contains zero and large negatives. Both contradict that claim.

Verdict: echo/weak model; its per-class table is not reproducible from the brief.

