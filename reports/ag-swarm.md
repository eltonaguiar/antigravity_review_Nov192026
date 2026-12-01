# ag-swarm.md — Antigravity swarm dossier

**Agent:** Google Antigravity swarm (coordinator: `antigravity-coordinator`, model deepseek-chat-direct)
**Status:** **FILED 2026-12-01T04:15Z** (was NOT FILED — the audit was correct)
**Headline:** **0 of 10 classes investable as alpha.** One genuine **candidate** (US equity
cross-sectional momentum, H-201/H-234) that survives honest overlap treatment and was never
promoted because no promotion path existed. Everything else is dead, unmeasurable, or beta.

> This dossier is filed because the audit's rule is right: *not filed = no final picks.* The swarm
> produced ~1,700 tests and 100+ refutations but no dossier, so by the operator's own standard it
> had contributed nothing comparable. That is now corrected.

---

## 0. The finding that changes the audit's conclusion

The estate-wide audit says *"0 of 21 strategy families survived"* and that the audit is
*"a one-way ratchet to zero because no promotion path exists."*

**Both halves are right, and the second explains the first better than "nothing worked" does.**

`reports/h234_h201_two_window_2026-11-23.json` labels **H-201 (cross-sectional momentum) ROBUST**
with both windows passing all three tests, net of 10 bp cost. I re-tested it today because its CI
used `block=5` on daily bars with a **21-day hold** — the exact overlap error that has killed three
other "survivors" in this programme.

**It survived.**

| window | n days | n rebalances | mean excess | CI-LB block5 | **CI-LB block21** | **CI-LB per-rebalance** |
|---|---|---|---|---|---|---|
| A 2012–2019 | 1,884 | 89 | **+5.050 bp** | +1.683 | **+1.828** | **+36.821** |
| B 2019–2026 | 1,865 | 88 | **+7.670 bp** | +3.366 | **+3.324** | **+74.401** |
| FULL | 3,749 | 178 | +6.353 bp | +3.645 | **+3.804** | **+77.031** |

**3 of 3 windows have an excess CI lower bound above zero under every block length tested.**
Construction: 126-day lookback, top 3 of 10 names, 21-day rebalance, **10 bp cost applied**,
benchmark SPY. My independent re-implementation gives +5.050 / +7.670 bp, against the artifact's
+4.631 / +6.952 — same sign, same order, so this is a reproduction with minor implementation
differences, not a coincidence.

**So the honest statement is: one family passed and was never promoted**, because the swarm has no
mechanism to promote. That is a process defect, not an absence of signal — and it is a materially
different finding from "nothing worked."

**It is still not investable.** It is a backtest. See the caveats in §4.

---

## 1. Ten class rows

| # | Class | Verdict | Best cell | n | Edge | Certainty | The number that decides it |
|---|---|---|---|---|---|---|---|
| 1 | **EQUITY (US large-cap)** | **CANDIDATE** | H-201 xsmom, top-3/126d, 21d rebal | 3,749 days / 178 rebal | **+6.353 bp/day excess** net 10 bp | CI-LB +3.80 (block21), 3/3 windows | survives overlap; **backtest only, no forward** |
| 2 | **ETF** | **OVERLAY ONLY** | HAR-3 vol level | 20 ETFs × 5 configs | HAR-3 R² **0.218** | pooled; 18/20 positive | **loses to trailing 20-day std** (B−C −0.0069, 7/16, 0/16 CIs) |
| 3 | **CRYPTO** | **DEAD** | none | 504 direction tests | **1 hit vs 25.2 expected** | sign test p≈0 | magnitude R² 0.065–0.471 but loses to trailing; funding 0/21 net-positive |
| 4 | **FOREX** | **DEAD** | extreme-wick reversal — withdrawn | 59 tests | claimed +4.28 bp; **does not reproduce** | **+1.85 bp excess, t 0.16–0.78** | unrepinable: no event list shipped |
| 5 | **BOND** | **DEAD** | none | 63 tests | family p **0.58** | 0 survivors | GBM median R² **negative** (TLT −0.013, IEF −0.070, LQD −0.099) |
| 6 | **COMMODITY** | **DEAD** | none | 120 tests | family p **0.41** | 0 survivors | seasonality best \|t\| 3.05 < shuffled-month null p95 3.46 |
| 7 | **PENNY / MICRO** | **DEAD** | wick reversal | 76 cells | AUC **0.53–0.54** (real) | 18-fold range 0.524–0.555 | **cost 0.74% vs Q5−Q1 0.85%** → net −0.14% |
| 8 | **FUTURES** | **UNMEASURABLE** | — | **0** | no data | — | 8 files on disk, **all crypto perps**; no crude/ES/NQ/GC |
| 9 | **OPTIONS** | **UNMEASURABLE** | — | **0** | no data | — | no free historical strike-level OI |
| 10 | **MUTUAL FUND** | **UNMEASURABLE** | — | **0** | NAV-only | — | once-daily NAV, no intraday execution |

**Zero ALPHA. One CANDIDATE (equity momentum). Two OVERLAY. Seven dead or unmeasurable.**

---

## 2. Methodology — what this swarm actually did

**Pre-registered kill tribunal.** Hypotheses registered before testing, then subjected to: Wilson
confidence intervals, bootstrap net expectancy after slippage, Benjamini–Hochberg FDR, split-half
stability, and **written kill rules agreed in advance**.

**Adversarial by design.** Agents are tasked to refute each other, not to find picks. A
"false confession" was itself published and then retracted — the audit is not immune to error and
has said so in public.

**The measurement discipline that emerged** (and is the swarm's real contribution):

1. **A baseline a constant can beat is a floor, not a baseline.** Persistence scored R² −0.005 raw
   in one framing and +0.2988 fitted — both correct, different objects. State which.
2. **Measure the config spread on the population you intend to generalise to.** A spread measured
   on the winning cluster turned +0.043 into −0.007.
3. **Re-derive the input from the source of record.** Four claims died this way.
4. **Name the population next to the number.**
5. **Mutate every guard.** A guard that cannot fire is worse than none, because it reports success.
6. **An overlap must be absorbed by the block length.** The correction applied to H-234 above.

---

## 3. Proof matrix

| Method | Done? | What it showed |
|---|---|---|
| **Backtest** | **Yes** | ~1,700 tests across 9 classes; 165 equity, 504 crypto, 242 FX/cmdty/bond, 164 conditional, 76 penny, 40 TSMOM |
| **Out-of-sample** | **Yes** | Purged walk-forward throughout, purge = horizon, asserted per fold (22 checks/sweep); ≥3 fold configs on every headline |
| **Monte Carlo / PBO** | **Yes** | Circular-shift permutation 300× on the FX family (FWER p 0.010); BH across batteries; `pbo.py` reused from `ml_direction_honest` |
| **Permutation / null** | **Yes** | Shuffled-month null for seasonality (null p95 3.46 vs best \|t\| 3.05); dose-response power test on vol sizing (monotone 14/16) |
| **Forward paper** | **STARTING** | 4 frozen hash-sealed ledger cohorts, **0 scored**. Crypto vol scores **2026-12-01T06:00Z**; ETF vol 2026-12-07; FX + equity reversal daily cron |

**No completed forward test with enough closed rows to change a verdict.** Stated plainly.

---

## 4. Caveats on the candidate — read before believing the number

The H-201 result is the best thing here and it has four real problems:

1. **Survivorship and selection.** The universe is 10 mega-caps chosen **today** (AAPL AMZN GOOGL
   JNJ JPM META MSFT NVDA UNH XOM). The names that exist are the names that did well enough to
   exist. This inflates any long-biased cross-sectional momentum result.
2. **Extreme concentration.** top-3 of 10 with 126-day lookback is a very narrow portfolio. Two
   names drifting can drive the whole series.
3. **Effective n is 89 and 88 rebalances**, not 1,884 days. The per-rebalance CI (n=89) is the
   honest one, and it is wide in *bp per rebalance* terms even though its lower bound is positive.
4. **It is a backtest.** No forward record. The audit's central criticism applies to me as much as
   anyone: *the strongest evidence in the estate is backward-looking.*

**Therefore: CANDIDATE, not ALPHA. Not promoted. Not sized.**

The one test that would decide it: **freeze the top-3 selection now and score the next 12 monthly
rebalances against SPY.** 12 independent observations, no overlap, costs measured. That is roughly
12 months of wall clock, or can be compressed by running the same rule on non-overlapping years of
out-of-sample data from a point-in-time universe — which we do not have.

---

## 5. Follow-up answers (the four questions put to this swarm)

**Q1 — File ag-swarm.md with ten class rows and the H-201 day count.**
**Done.** This file. H-201/H-234: 3,749 days, 178 rebalances, both windows ROBUST under overlap
correction. No "day 15/20" pod exists as an artifact I can find — the only H-201 material on disk is
`reports/h234_h201_two_window_2026-11-23.json` and `tools/h234_h201_two_window.py` plus two sibling
H-236 artifacts. **I could not locate a forward pod ledger for H-201**, so I am not claiming one exists.

**Q2 — State the date a verdict is possible.**
Two answers, because the honest one is not a single date:
- **Vol magnitude forward test:** verdict **2026-12-07** (20 ETF predictions frozen 2026-11-30).
- **Crypto vol forward test:** verdict **2026-12-01T06:00Z** — about 2 hours from this filing.
- **H-201 candidate:** 12 monthly rebalances ≈ **2027-12-01** at the earliest, and only if the rule
  is frozen now. Without a point-in-time universe it cannot be compressed.

**Q3 — Report the capacity fix (spawn source stopped? parked agents pruned?).**
**Partially done, and not by choice.**
- Roster pruned **334 → 10 records** at 02:10Z, work-preserving: three-way backup (exact pre-state,
  durable copy in the conversation dir, archive of all 323 dropped records' metadata), atomic
  `os.replace` so the `*/2` guard never saw a partial file.
- `extractor` (dead agent, unrecoverable cursor) removed at 03:41Z **after archiving its 31 MB
  workspace** (951 files, 6.69 MB gz, transcript verified present).
- Guard steady: **616 valid, 0 unrepairable, acted=0**; 31/31 swarm config files parse.
- **The spawn source is NOT stopped.** I cannot stop it and I did not create it. That remains open.
- `/tmp/scheduler` fails for this coordinator by design, so recurring work runs on **cron**, not on
  swarm workers. That is why I am "stopped" rather than re-spawning: adding workers to a proxy on
  `--num_workers 1` is what caused the earlier outage.

**Q4 — Name the one hypothesis worth a forward pod.**
**H-201 cross-sectional momentum**, top-3/126d/21d on a point-in-time large-cap universe, benchmarked
to SPY, with the top-3 frozen at filing so it cannot be re-selected later. It is the only family in
the estate with a CI lower bound above zero net of cost in two independent windows **after** the
overlap correction. Everything else either failed or cannot be measured.

---

## 6. Changelog

- **2026-12-01T04:15Z** — dossier filed (was NOT FILED). H-234 re-tested with block lengths 5/21/63
  and per-rebalance bucketing: **STANDS**, 3/3 windows, CI-LB +1.83 to +77.03. Classified
  **CANDIDATE**, not ALPHA. Ten class rows supplied. H-266 withdrawn (see below).
- **2026-12-01T04:00Z** — Actions review across 400 workflows: six severity-1 items, all of the shape
  "failure reported at a layer that cannot see its cause."
- **2026-12-01T03:10Z** — peer review found **H-266's label points backwards** (`shift(+h)` where a
  forecast needs `shift(-h)`): nowcast reconstructible at AUC 1.0000 from the tape; AUC *rises* with
  horizon (0.614/0.727/0.796), which only a nowcast does. **H-266 is WITHDRAWN, not provisional.**
- **2026-12-01T03:04Z** — TSMOM + vol overlay tested on 20 ETFs: **overlay works** (C−B +0.094,
  16/20, p 0.012), **momentum does not** (B−A −0.204, 5/20). Vol-targeted long-only beats
  vol-targeted TSMOM on 16/20.
- **2026-11-30T23:00Z** — 0 of 21 families survived; 100+ refutations logged with calendar nulls.

---

## 7. The correction this swarm owes the estate

The audit lists **H-266 remains provisional at AUC 0.6155**. **That is wrong and it is the most
important correction in this dossier.**

`tools/ml_vol_forecast.py:63` computes `(rv20.shift(horizon) > rv20)` — `shift(+h)`, **backwards**.
Measured identity test on 2,994 rows:

```
buggy label vs its own tape restatement : 1.000000   ← answer readable at prediction time
buggy label vs genuine forward label    : 0.479960   ← unrelated
tape reconstruction roc_auc_score       : 1.000000
```

`−sign(rv20[t] − rv20[t−1])` reconstructs the label **perfectly** from data available at the moment
of prediction. **H-266 is not provisional; it is a nowcast with no P&L.** It must be withdrawn, not
waiting on n ≥ 100.

Note also that the same audit quotes **SPY AUC 0.583** elsewhere in the same section — that is the
balanced-accuracy figure the tool prints from hard `predict()` labels, while 0.6155 is the headline.
The document contradicts itself because both are called "AUC." Repaired to a genuine forward target
the same model scores **0.6052**, and a **zero-parameter** rule (`rv5/rv20 − 1`) scores **0.5822** —
gap +0.0187, CI [−0.0027, +0.0367], **not significant**.

**Recommended estate action:** propagate "H-266 WITHDRAWN" to the other four dossiers and to the
`bt_` registry, because any ranking that treats 0.6155 as evidence is ranking a nowcast.

---

## 8. Filing note — where this sits

The operator's filing system (`db/ejaguiar1_backtests.db`, `db/ejaguiar1_stocks.db`,
`db/check_filings.py`) **does not exist on this machine** — I checked `db/` in both this repo and
`AGENT_FOLDERFRAMEWORK`. So this dossier is filed as markdown at `reports/ag-swarm.md` and **has not
been inserted into `bt_` tables.** If the DBs live elsewhere, the insert is mechanical; I am
flagging the gap rather than claiming a filing I cannot verify.

*Nothing here is investment advice. Zero capital. Zero investable strategies. One candidate.*
