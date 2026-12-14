# What "promoted" means here — and why the word is currently doing four jobs

Read from the pages and the repo today. Paper only. Not advice.

## 1. The short answer

**In this programme, "promoted" means: a strategy moved from research evidence to a live-capital
claim, and the only path is a pre-registered forward test with closed trades dated after the
registration.** Backtests, however good, cannot promote anything. They can only reject.

That is the doctrine. It is written in three places, and they agree:

| source | what it says |
|---|---|
| `/audit3/` (kill tribunal) | "Forward evidence — the only rows that can promote a pod". "A pod at zero rows cannot promote anything, no matter how good its backtest looks — that is the point of the gate, not a bug in it." |
| `docs/FORWARD_CLAIM_RULES.md` | strongest defensible claim today is "forward monitored" / "paper-tested". "The phrase **forward validated** is not supported: validation needs independent, closed observations that clear a pre-declared sample minimum and performance criterion. An open leg is not an observation; a test with `realized_n = 0` is a clock, not a result." |
| `docs/06_AUDIT2_PAGE/README.md` | the page "stays honest: it shows the static '0 forward rows — nothing can promote' state". |

## 2. The problem: four different meanings on four surfaces

The word is used for four different state changes. That is the source of the confusion.

| # | meaning | where | what changes | threshold |
|---|---|---|---|---|
| 1 | **Ledger status** | strategies hub / `crosscheck/gate_render__hy4.py` | row status becomes `CANDIDATE` or `PROVEN` (`PROMOTED_STATUSES = {"CANDIDATE","PROVEN"}`) | evidence gates, not forward rows |
| 2 | **Cell verdict** | `/audit3` tribunal | cell becomes `PROVEN_T2` or `CANDIDATE` | forward rows only, + 2× cost CI |
| 3 | **Class money-ready** | `/audit` `money_ready_verdict.json` | class enters `money_ready`, which sets `sizing_allowed` | class gate: n, PF, intrabar truth |
| 4 | **Pod forward row** | `/audit2` forward clock | a pod gains closed forward rows | n ≥ pre-declared minimum |

Meanings 1 and 2 use the same two words for different tests. Meaning 3 is the only one that permits
money, and today `money_ready: []`. Meaning 4 is the only one that feeds meaning 2.

**A concrete example of the collision:** the hub has rows at `CANDIDATE` while `PROMOTED_STATUSES`
counts them as promoted (74 promoted rows in one recorded gate run), and the same strategies appear
on `/audit3` as KILL, because `/audit3` scores forward rows and there are none. Both statements are
true, and neither page says which meaning it uses.

## 3. What "promoted" should mean, in one sentence

> **Promoted = a class or cell has closed forward paper rows, dated after its pre-registration, that
> clear the pre-declared sample minimum and the pre-declared performance bar net of 2× cost, and a
> human has then authorised sizing. Nothing else may be called promotion.**

Three consequences:

1. `CANDIDATE` must never be read as promoted. It is "cleared the backtest rejection gates, awaiting
   a forward clock".
2. `WEAK` in our own board (see `docs/PORTFOLIO_ENSEMBLE_2026-12-14.md`) means "beat the window, not
   the gates". It is below `CANDIDATE`.
3. A class at n = 0 (MUTUAL_FUND, PENNY_STOCK, MEME on some surfaces) is `UNMEASURED`. It cannot be
   "not promoted" because it was never tested.

## 4. Where our own work sits under this definition

| our item | hub-style status | why |
|---|---|---|
| equity `ens_trend6` (narrow universe) | withdrawn | wide-universe rerun: +0.222 → +0.002 Sharpe over basket |
| ETF `xs_lowvol` (29 ETFs) | research lead | p 0.086, DSR 0.933: fails both gates |
| commodity `xs_lowvol` (10 futures) | research lead | p 0.0033, DSR 0.877: fails DSR; two peer lanes see the same effect, none clears its bar |
| anything with `realized_n = 0` | **not promoted, not promotable** | no forward row exists |

## 5. The one-line fix for the pages

Every surface should print the meaning it uses next to the word, for example:
`CANDIDATE (hub status, evidence only)` vs `CANDIDATE (forward-gated, n rows)` vs
`MONEY-READY (sizing allowed)`. Until then, quote a status with its surface, as the cross-check
matrix already requires for a profit factor.
