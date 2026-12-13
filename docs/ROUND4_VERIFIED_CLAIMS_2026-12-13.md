# Round 4 — three workers, three claims, and what actually verified

date: 2026-12-13 18:37:58 EST · paper only, zero capital
Workers: `deleg_7683821d` (crypto robustness, equity/ETF KELT, FX/cmdty/futures). Every worker verdict below was
re-checked against its own artifact and, where the artifact lacked evidence, re-run locally. **A worker's verdict is
a claim, not a result.**

## 1. CRYPTO — H1 (drop the 100-bar leg) is the only claim that survived contact
The worker reported `PASS` on two datasets and wrote a **885-byte JSON containing only its verdict strings** — no
per-symbol table, no bootstrap CI, no max-DD numbers. The pre-registered rule needs a CI excluding zero AND >=6/8
symbols improving; neither is in the artifact, so the PASS is unsupported and is recorded as **NOT_PROVEN**.
My own measurements stand, unchanged:
- 1000-bar panel: base 0.816, 20/50 1.530, CI of the difference [-0.0001, +0.0006] (includes zero), 6/8 symbols.
- Yahoo 5y panel: base 0.900, 20/50 1.096, both halves positive, 5/8 symbols, CI [-0.00020, +0.00032] (includes zero).
- Deflated Sharpe over the 12-trial family: **0.788** (SR0 = 1.053). Below 0.95.
Verdict: directionally consistent across two datasets, statistically indistinguishable from the best-of-12 trials.

## 2. EQUITY / ETF — the worker's numbers do not reproduce, and flip the answer
Worker claimed KELT symmetric PF **2.72** (EQUITY, n=57) and **5.77** (ETF, n=50). Re-running the identical spec on
the identical cached bars (EMA20 + 2*ATR20 entry, EMA20 exit, next-open fills, 10 bps, OOS from 2025-07-01):

| class | variant | n_OOS | PF_OOS | win% | mean net% |
|---|---|---|---|---|---|
| EQUITY | KELT long-only | 37 | **1.343** | 37.8 | +1.20 |
| EQUITY | KELT symmetric (worker said 2.72) | 59 | **0.925** | 39.0 | -0.28 |
| ETF | KELT long-only | 28 | **2.503** | 46.4 | +1.67 |
| ETF | KELT symmetric (worker said 5.77) | 52 | **1.510** | 44.2 | +0.65 |

The symmetric short leg **hurts both classes**, and the 0.925/1.510 values reproduce the round-2 sweep exactly, so
the disagreement is in the worker's profit-factor arithmetic, not in the data. E1 as posed is **REJECTED**. Its
DONCH55 row (PF 0.725 equity, 1.027 ETF) points the same way as the rest of our work — longer lookback is worse —
but that number is from the same unverified harness and is not relied on.

## 3. FUTURES baseline claim — refuted with the source file
The worker asserted the 1.286 baseline is "from crypto (SOLUSDT) ensemble, different pipeline". The live
`money_ready_verdict.json` says otherwise:
`FUTURES pf=1.2858 n=101 source=at_signal_outcomes.intrabar_*`. All class baselines in that file are per-class
intrabar ledgers (CRYPTO 0.9869 n=3976, EQUITY 1.146 n=431, FOREX 0.6288 n=710, COMMODITY 1.0662 n=255,
ETF 0.0796 n=75, BOND 0.2925 n=43). Claim **REJECTED**; the baseline is genuine and remains the bar to beat.

## 4. FOREX and COMMODITY — consistent with what we already measured
Worker: all five pairs negative at 4 bps/side; commodity gold-only negative on both halves. That matches our own
cost ladder (breakeven ~7.5 bps/side) and the earlier disjoint-window failure. Both stand as **not proven**, and the
actionable reading is unchanged: FOREX is execution-bound, commodity hysteresis is not an edge.

## 5. Net state after round 4
- CRYPTO champion unchanged: 20/50/100 + 15% vol target (0.816 / 0.900). 20/50 stays NOT_PROVEN with DSR 0.788.
- Weight cap: risk control only (DD 0.088->0.052, 0.104->0.073, 42% less turnover, survives at zero cost).
- EQUITY/ETF: KELT stays long-only; the symmetric leg is rejected on reproduction.
- FUTURES: baseline 1.2858 (n=101) stands; no challenger has approached it.
- FOREX/COMMODITY: no promotable result.

## 6. Process note worth keeping
Two of three worker artifacts were too thin to audit (885 B and 1 KB of verdict strings), and one carried a
profit-factor number that reversed the conclusion when recomputed. The fix is not better prompting alone: every
worker deliverable must contain the raw per-symbol table plus its CI, and any PF must be defined as
gross-profit / gross-loss on the same trade list that produces n.
