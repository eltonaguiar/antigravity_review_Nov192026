# E1-MIMO: one cost basis, and what the re-measured OOS actually says

**Task** t_ef91fc71. **Finding resolved** `E1_MIMO_COST_INCONSISTENCY` in
`docs/review_2026-12-07/prereg_review_5survivors.json`. **Artifact**
`docs/review_2026-12-07/e1mimo_cost_basis_remeasure.json` (+ per-trade CSV).

## The defect: three bases for one strategy

| surface | figure |
|---|---|
| hub row / forward-registration field `cost_bps_rt` | **30 bps** |
| forward-registration note | "10bps" |
| the trade ledger actually emitted | **0 bps on 124 of 169 trades, 10 bps on 45** (mean 2.66 bps) |

So every published statistic (mean net 1.0078%, t 3.80, winrate 71.6%) was measured at
**2.66 bps** — not at 10 and not at 30. A cost basis that is not the basis applied to the
evidence is a claim with nothing under it, which is what the review flagged.

## The single figure: 30 bps

Kept, not lowered. Three reasons, in order of weight:

1. **It was already the declaration.** 30 bps is the value in the field and in the hub row;
   10 bps existed only in prose and was applied to a quarter of the trades.
2. **The row's own submission was already re-computed at it.** `evidence.headline_submitted.mean_net_pct`
   is `0.7344`, and this tool reproduces that number exactly from `gross_pct` at 30 bps. Two
   independent paths landing on 0.7344 is the strongest available evidence that 30 was the intent.
3. **Lowering a cost after seeing the result is the failure mode this registration exists to stop.**
   30 is the conservative end of the plausible 10–30 bps band the reviewer named.

The honest caveat is recorded inline rather than buried: **the cost is not measured.** The ETF
spread sampler is live with zero samples and three estimators were refuted
(`30_ETF_COST_AND_MEGA_MUTATION_KILL_2026-11-22/...-etf-spread-sampler-three-estimators-failed.md`).
30 bps is an assumption, so the break-even is published next to it.

## Re-measured: net = gross − 30 bps, on every trade

169 non-overlapping trades, 2012-10-05 → 2026-11-17. No bar re-priced; gross is the ledger's own.

| split | as emitted (2.66 bps) | at the declared 30 bps |
|---|---|---|
| full sample n=169 | +1.0078%, t 3.80, win 71.6%, PF 2.175 | **+0.7344%, t 2.77, win 64.5%, PF 1.778** |
| 70/30 in n=118 | +0.9494%, t 3.02 | +0.6732%, t 2.14 |
| 70/30 OOS n=51 | +1.1427%, t 2.30 | **+0.8761%, t 1.76** |
| 60/40 gated in n=101 (cutoff 2021-03-15) | +1.1274%, t 3.61 | +0.8512%, t 2.72 |
| 60/40 gated OOS n=68 | +0.8300%, t 1.77 | **+0.5609%, t 1.19** |

The 60/40 row is the hub's own gated split, re-derived here so the row and the registration
cannot disagree about what "OOS" means.

### The fork is real, so it is stated rather than argued

Three figures circulate for this ETF set. All three are measured here; the registration uses the first.

| convention | source | 70/30 OOS t | 60/40 OOS t |
|---|---|---|---|
| **30 bps (declared, used)** | hub row + registration field | 1.76 | 1.19 |
| 10 bps (ETF class convention) | `docs/review_2026-12-07/normalized_cost_ranking.json` | 2.17 | 1.62 |
| 8 bps (faber row / observed fills) | `docs/analysis/etf_reversal_analysis.md` | 2.21 | 1.66 |

The t ≥ 2 boundary is **18.2 bps**, i.e. above both cheaper conventions and below the declared one. So the
verdict turns on a number nobody has measured — which is the whole reason the basis has to be declared
instead of inferred. Adopting 10 bps is not an edit to this row; it is a different registration at a
different cost, and filing it as one is the only way it is worth anything.

## Does the edge survive slippage? Mean yes, significance no

- The OOS mean does not reach zero until **117.6 bps** of round-trip cost (70/30) / **86.1 bps**
  (60/40). Slippage on five liquid ETFs is not what threatens the edge.
- The **t ≥ 2 bar** is what the cost erodes: at 30 bps the 70/30 OOS t is **1.76** and the 60/40
  OOS t is **1.19**. The 70/30 half clears t ≥ 2 only at or below **18.2 bps**; the 60/40 half
  never clears it at any cost — it reads t 1.83 even at zero cost.

So the previous `OOS-OK` label (OOS t 2.30) was an artefact of measuring at 2.66 bps. At the
declared basis the candidate is **OOS-COST-SENSITIVE**: positive, but not significant
out-of-sample in either split. It is thin against noise, not against spread — which is a
different objection and needs a different answer (more forward data), not a cheaper cost.

## Reproduce

```bash
python tools/e1mimo_cost_basis.py            # measure, rewrite the JSON + per-trade CSV
python tools/e1mimo_cost_basis.py --check    # exit 1 if any published figure is on another basis
python tests/test_e1mimo_cost_basis.py       # 5 acceptance cases, incl. two negative controls
```

`--check` fails loud on the three relapses it exists to catch: a reintroduced mixed-cost OOS t,
`cost_bps_rt` lowered to 10, and a registration note citing 10 bps again. All three were exercised.

## What this does **not** fix

- The engine still emits `cost_bps_rt` per trade on only part of a ledger. The hub row now carries
  a `cost_basis` block stating what its `evidence.net_pct` values are actually measured at, but the
  emitted numbers themselves are unchanged — rewriting evidence of record by hand would diverge
  from `docs/all_trades_canonical.json`, and the generator is upstream of this repo.
- **20 other rows** declare a cost that was never applied to their published statistics
  (worst offenders: `KYT-01..04` declare 20 bps with 0 applied, `OP-10` 25/0, `CM-02` 12/0,
  `FU_MULTI_TREND` 8/0). E1-MIMO is no longer one of them; the rest need the same treatment at
  the generator, not row by row.
- The cost itself is still unmeasured. `18.2 bps` is the number to beat with a real spread sample.

*Paper only. Zero capital. Not investment advice.*
