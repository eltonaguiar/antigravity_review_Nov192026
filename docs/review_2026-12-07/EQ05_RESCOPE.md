# EQ-05 resolved: the row is withdrawn, not renamed into a survivor

**Task** t_21a02fd1 · **finding** `EQ05_PROXY_INVALIDATES_TRANSFER` (BLOCKER)
**Review** `docs/review_2026-12-07/prereg_review_5survivors.json`
**Artifact** `docs/review_2026-12-07/eq05_sector_restart.json` · **gate** `python tools/eq05_sector_proxy_audit.py --check`

## The finding, restated precisely

`EQ-05` is published as `sector_relative_strength` — SPDR sector rotation — and implemented as
"long QQQ when its 63-day return beats SPY's, else long SPY". That is a **growth-vs-market**
rotation. Evidence for one rule cannot be carried forward as evidence for the other, so the
review was right: the evidence did not transfer to the named strategy.

Two things had to be settled by measurement rather than by relabelling:

1. **Does the named rule have an edge, if implemented for real?** Rank the nine original
   Select Sector SPDRs (`XLB XLE XLF XLI XLK XLP XLU XLV XLY`) by trailing 63-trading-day
   return, hold the top N for 21 trading days equal-weight, decide on bar *i*'s close, enter
   bar *i+1*'s open, 10 bps round trip per leg. XLRE (2015) and XLC (2018) are excluded on
   purpose — their inception dates would shorten the common panel and quietly change the
   universe mid-sample, which is the failure mode this row already suffered from.

   **No.** Every cell of the pre-declared 3×2 grid loses to SPY on the same months, and every
   cell loses to the equal-weight nine-sector basket too (so the ranking adds nothing beyond
   sector beta):

   | cell | rotations | net %/mo | t | excess vs SPY %/mo | t | excess vs EW9 %/mo | t | OOS t (70/30) |
   |---|---|---|---|---|---|---|---|---|
   | top1 | 331 | +0.4442 | 1.36 | −0.1936 | −0.74 | −0.2210 | −0.88 | 0.85 |
   | top1_abs_filter | 331 | +0.3555 | 1.12 | −0.2823 | −1.03 | −0.3098 | −1.16 | 0.79 |
   | **top2** | 331 | **+0.3631** | **1.40** | **−0.2748** | **−1.50** | **−0.3022** | **−1.77** | **0.82** |
   | top2_abs_filter | 331 | +0.3070 | 1.29 | −0.3308 | −1.56 | −0.3583 | −1.78 | 0.54 |
   | top3 | 331 | +0.4949 | 2.14 | −0.1430 | −0.98 | −0.1704 | −1.34 | 1.34 |
   | top3_abs_filter | 331 | +0.3773 | 1.91 | −0.2606 | −1.38 | −0.2880 | −1.63 | 0.89 |

   Window 1999-03-26..2026-11-12 (331 rotations; the panel's common start is 1998-12-22 plus
   63 bars of warm-up). Reporting the whole grid, not the best cell, is the point: the best
   absolute cell (`top3`, t 2.14) still loses to SPY with t −0.98, and the cost sweep for
   `top2` (0/10/20/30 bps → +0.463/+0.363/+0.263/+0.163 %/mo) does not change any conclusion.
   Verdict recorded in the artifact: **`NO-EXCESS-VS-SPY`**. The sector claim cannot be re-filed.

2. **What does the published evidence actually measure, and does it reproduce?** It reproduces
   exactly — which makes the ownership problem sharper, not softer. Rebuilding the rule from the
   panel reproduces **328 of the hub's 405 trades with zero mismatches** (same symbol, same
   `net_pct` to 1e-4). The other **77 (1993-01-29..1999-05-26) are all SPY**: QQQ has no history
   before 1999-03, so the pick fell back to the market. They are SPY buy-and-hold from a strong
   bull stretch (mean **+1.3902 %/mo**, t 3.95) and they are what carried the published headline
   over the line:

   | series | n | mean net %/mo | t | PF | win % |
   |---|---|---|---|---|---|
   | published (hub `evidence`) | 405 | +0.9789 | **3.76** | 1.65 | 63.0 |
   | rule's own trades (≥1999-06-01) | 328 | +0.8823 | **2.84** | 1.52 | 62.2 |
   | SPY buy-and-hold tail | 77 | +1.3902 | 3.95 | 3.16 | 66.2 |

   On its own trades the rule is **t 2.84, below the 3.69 in-sample Bonferroni bar** it was
   credited with, and its excess over SPY is +0.2491 %/mo at **t 1.60** — not significant.
   70/30 OOS: n 99, +1.3075 %, t 2.37. 60/40: n 132, +1.2671 %, t 2.91. Those holdout halves
   are positive, but the holdout is much the smaller half of a series that no longer clears
   its own selection bar.

## Decision

**Withdraw EQ-05 from the forward set (5 → 4) and re-scope the registration entry.** Renaming
alone would have laundered a t 2.84 rule into a survivor slot it no longer earns; keeping the
name alone would have kept publishing a claim the restart falsifies. So both branches of the
task were taken, and the honest answer to each is recorded:

* the registration entry is **renamed** `sector_relative_strength` → `growth_vs_market_rotation`
  and **re-scoped** (universe `["QQQ","SPY"]`, honest rule text, falsifier now requires
  *excess vs SPY > 0*, which is what "relative strength" actually claims), and
* it is **`WITHDRAWN_FROM_SURVIVOR_SET`**, with the restart grid published as the reason the
  sector name cannot be re-filed.

`gate_state` stays **BLOCKED** on the three remaining blockers. No forward clock starts here.

## What changed

| file | change |
|---|---|
| `tools/eq05_sector_proxy_audit.py` | new: restart measurement (9 SPDRs), exact proxy reproduction, `--check` drift gate, `--self-test` |
| `tests/test_eq05_sector_proxy_audit.py` | new: 8 cases — grid supports its verdict, claims consistent, gate catches 5 doctored regressions, restatement bound, cost scaling, hindsight negative control |
| `docs/review_2026-12-07/eq05_sector_restart.json` | new artifact: panel hashes + row counts, 6-cell grid, reproduction, restated evidence, decision |
| `docs/review_2026-12-07/eq05_spdr_monthly.csv` | new: all 331 rotations of the headline cell (picks, gross, cost, net, SPY and EW9 same-window returns) |
| `docs/strategy_hub/prereg_forward_5survivors.json` | EQ-05 renamed, re-scoped, withdrawn; `restated_evidence`, `sector_restart`, `amendment` (sha256_before kept), blocker `EQ05_PROXY_INVALIDATES_TRANSFER` → `RESOLVED`, `survivors.after_withdrawal` = 4 |
| `docs/strategies_hub.json` | EQ-05 `rule` states what it measures; `name_alias`, `re_scope` (former name/rule quoted verbatim), `restated_evidence`, `survivor_eligible: false`. **Evidence of record untouched** (n=405, mean 0.9789) |
| `docs/strategies.json` | EQ-05 row carries the same `re_scope` annotation and `name_alias` |
| `docs/strategies.html`, `docs/drilldown_v4.html`, `docs/audit.html` | the withdrawn rule text replaced with the re-scoped rule (3 + 1 + 1 occurrences) |
| `docs/code/tools/registry_measure.py` | `r_eq05` docstring + RULES label state growth-vs-market and the withdrawal; behaviour unchanged so the 405-trade ledger stays reproducible |

## What was deliberately **not** changed

* **The hub row's `name` column.** It is the join key for ~15 published artifacts
  (`trade_log*.csv` rows, `dsr_cluster_neff.json`, `dsr_pbo_gate_report.json`,
  `audit_summary.json`, `reports/hub_ledger_reconcile`, crosscheck stamps). A full rename means
  re-deriving all of them — and `docs/preregistry.json` pins a hash chain over `name` and `rule`,
  so it would also mean re-pinning 177 specs and blessing every unrelated mutation landed since
  the 2026-12-06 pin. That is a multi-artifact regeneration project, not this card. The row now
  publishes an explicit `name_alias` and a `re_scope` block instead, and the registration — the
  artifact the review actually required be renamed — is renamed.
* **`evidence.trades` (n=405).** It is evidence of record. The corrected series sits beside it in
  `restated_evidence`, exactly so the site cannot show one number and the ledger another.
* **`docs/preregistry.json` / `preregistry_pins.json`.** Regenerating them today would flip many
  rows to MUTATED for changes other cards are still landing, and `publish_gate` would then need a
  blanket re-pin. The registry was already stale against the hub before this change (it pins
  EQ-05 at `CANDIDATE` while the hub has said `OBSERVE`), so nothing here made it worse. Re-pin
  belongs to the re-filing when a forward clock actually starts.
* **`docs/archive/*`.** Archive pages are history and are supposed to look historical.

## Verification

```
python tools/eq05_sector_proxy_audit.py --measure   # re-derives every number from the panel
python tools/eq05_sector_proxy_audit.py --check     # committed-claim gate (CI-safe without bars)
python tools/eq05_sector_proxy_audit.py --self-test # 5 doctored regressions, all caught
python tests/test_eq05_sector_proxy_audit.py        # 8/8 cases
```

`--self-test` doctors copies of the published files and requires the gate to fail on: the hub
rule reverted to the proxy text, a variant's excess flipped positive, the blocker re-opened,
EQ-05 restated at the old t 3.76, and the withdrawn rule republished on a live page.

## Open

* The three other blockers in the registration are untouched by this card (EQ-09 `required_n`,
  E1-MIMO cost basis, the MOM12/DONCH55 hindsight universe).
* If the owner wants `growth_vs_market_rotation` as a live candidate rather than a withdrawn
  row, that is a **new** registration at n≥100 forward trades with an excess-vs-SPY falsifier —
  its backtest t (2.84) does not meet the 3.69 selection bar, so it has to earn the slot forward.

## Landing note (2026-12-07)

The merge `135b5e7` ("seats: review fixes, cost-basis work, prereg drafts, page artifacts")
resolved `docs/strategy_hub/prereg_forward_5survivors.json` to a **pre-fix draft**, which
reverted both this re-scope and the Bonferroni correction landed minutes earlier in `117cb0d`.
The registered file was restored from `88ea80c` and re-verified; nothing else from this change
was affected (the gate at `tools/eq05_sector_proxy_audit.py --check` named all seven lost
fields, which is how it was caught).

Reproducibility changed with the same merge: `data/cache/hub_scan/` is now tracked, so the
nine sector CSVs used here are committed beside the existing index/ETF panel, and the artifact
pins a **content** hash of each series (`date,open,close` rows) rather than a file hash — the
raw hash moves with `core.autocrlf` and would make a correct result look unreproducible.
