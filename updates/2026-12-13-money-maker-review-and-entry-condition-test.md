# Reviewing the money-maker estate, and testing its own entry conditions

**2026-12-13** · paper-only. Nothing promoted, no gate weakened.

Requested: review `E:\findtorontoevents_antigravity.ca` plus every folder with "kimi" in the name,
find strategies, and see practically what can be achieved.

## What was actually in there

- The `money-maker-ready` skill (E: repo, 21 KB) is the substantive document. It carries the
  estate's honest state and its own refutation list.
- ~350 identical copies of `money-maker-ready*` exist across worktrees (`C:\Users\zerou\fte_*`,
  `hermes_wt\*`, `kanban\workspaces\*`, `E:\*`). They are the same five-file skill checked out
  many times; there is no additional strategy content in the duplicates.
- The Kimi artifact (`Downloads\Kimi_Agent_June 2026 Money Loop\`) is a **process** skill —
  a weekly loop executor that inherits rules from `/money-maker-ready`. It contains no strategy
  of its own, and the estate's own skill explicitly lists `kimi_ultimate_proven_edge` under
  DO-NOT-RELITIGATE as "self-admitted SYNTHETIC". So Kimi is a governance artifact, not a source
  of edge. Reading it did produce one useful thing: the pre-registration discipline (a batch is
  ONE FDR family, closes after its registered comparisons), which is the same rule this lab uses.
- Per-class phase-10b reports (CRYPTO, COMMODITY, EQUITY, ETF, FOREX, futures, penny, bond):
  CRYPTO n=892 PF 0.18 with four 0%-WR emitters; COMMODITY n=839 PF 0.36 whose only "edge"
  (`cta_golden_cross_200`, 76.9% WR) was already retired as a resolver artifact.

**The estate's own verdict, 2026-06-11: 0/9 classes money-ready, PBO 0.822, and the diagnosed
deficit is ENTRY SELECTION, not exit geometry.**

## What was testable

`audit_dashboard/data/entry_conditions_forward.json` holds live pre-registered entry conditions
with honest counts. Two were faithful enough to test on daily bars:

| condition | estate's forward ledger | faithful? |
|---|---|---|
| `crypto_rsi5070_us` — RSI(14) 50-70 AND US session | n=436, WR 43.1%, net PF 1.139 | RSI band yes; no US session on daily bars |
| `crypto_short_volhigh` — vol regime HIGH AND SHORT | n=412, WR 44.7%, net PF 1.099 | vol regime yes; short yes |

Both were implemented as new families in `tools/class_strategy_lab.py` and run through the same
four gates as everything else: class costs, 2x-cost stress, buy-and-hold comparison on the same
universe, and Bonferroni over a trials ledger that now counts 140 variants.

## Result

| class | hold Sharpe | RSI-band OOS Sharpe | CAGR | DD | t | n | verdict |
|---|---|---|---|---|---|---|---|
| FUTURES | 1.001 | **1.140** | 20.31% | -27.0% | **3.00** | 923 | best candidate; bar is 3.02 |
| ETF | 0.749 | 0.738 | 14.84% | -39.1% | 1.94 | 805 | tie |
| EQUITY | 0.951 | 0.919 | 19.65% | -38.0% | 2.42 | 14,531 | tie / slight loss |
| COMMODITY | 0.648 | 0.428 | 7.75% | -45.3% | 1.12 | 214 | loses |
| FOREX | 0.130 | 0.206 | 0.58% | -6.3% | 0.55 | 620 | noise |
| BOND | 0.038 | 0.006 | -0.34% | -24.9% | 0.02 | 406 | dead |
| CRYPTO | 1.009 | 0.757 | 31.75% | -78.0% | 2.40 | 643 | loses |

**Short-in-high-vol is refuted outright**: Sharpe -0.05 to -1.03 in every class, -43% to -100%
CAGR, and essentially no trades survived the high-vol gate as a standalone strategy. That
corroborates the estate's own handoff backtest (`crypto_eu_us_handoff_continuation`: LONG net PF
1.3797, SHORT net PF 0.8706, r1_pass false) — the long side carries whatever edge exists, and
shorting it destroys the result.

## What this establishes

1. **Two independent measurements now agree on the same condition.** The estate's live forward
   ledger puts crypto RSI50-70 at net PF 1.139 over n=436. On a different dataset (seven futures
   contracts, daily bars, 2020-2026) the daily analogue delivers Sharpe 1.140 against holding's
   1.001 with t=3.00. Same direction, similar magnitude, different data — that is the strongest
   signal found in this entire engagement.
2. **It still does not clear the bar.** t=3.00 against a 3.02 bar for 21 variants in the class,
   and 3.57 globally for 140 trials. It misses by 0.02. It is a candidate with a date attached,
   not a result. Saying otherwise because the two lines of evidence agree would be exactly the
   reasoning this lab exists to prevent.
3. **The estate's diagnosis is right.** Entry selection is where the deficit lives: the same
   exits that produce PF 0.18 in production produce PF ~1.9-3.1 in this lab when entry is
   conditioned on RSI band and cost is charged honestly.
4. **Duplication is a real risk, not a style issue.** ~350 copies of the same skill means any
   audit conclusion can silently disagree with itself depending on which checkout is read. The
   per-class phase-10b numbers differ from the June skill's numbers for the same classes and
   period, which is how "n drift" complaints start.

## Next step that would convert it

Register FUTURES RSI-band (14) as a forward paper slot under the repo's existing
`verified_strategies/paper_pilot/` pattern: mark it daily on real bars, pre-register the
comparison count (2 variants, so the bar is ~2.5 not 3.0), and promote only if the forward
95% CI lower bound on net PF exceeds 1.15 at n>=80. That is the same promotion rule the estate
already uses; it just needs a slot that measures this condition specifically instead of the
production emitter mix.

## Limits

- Daily bars cannot reproduce the US-session filter, so this is a RSI-band-only analogue, not a
  replication of `crypto_rsi5070_us`.
- Futures panels carry roll gaps; the 20.3% CAGR is flattered by construction relative to a real
  rolled contract.
- The RSI family was added *after* reading the estate's conditions, so it is not a
  pre-registered family for the 2004-2019 selection window. Treat its t as an upper bound.
