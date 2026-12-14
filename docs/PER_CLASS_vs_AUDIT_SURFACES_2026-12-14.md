# Asset classes on /audit, /audit2, /audit3 and /audit4 — cross-check, 2026-12-14

Read live from the pages and their data files today. Paper only, not advice.
Companion: `CROSSCHECK_MATRIX.md` (2026-11-22 capture) and `docs/PORTFOLIO_ENSEMBLE_2026-12-14.md`.

## 1. Which classes each surface actually covers

| surface | what it is | classes it shows | money-ready claim |
|---|---|---|---|
| `/audit/` | main dashboard, reads `data/money_ready_verdict.json` (generated 2026-12-14T13:13Z) | **10**: BOND, COMMODITY, CRYPTO, EQUITY, ETF, FOREX, FUTURES, MEME, MUTUAL_FUND, PENNY_STOCK | `money_ready: []`, `watch: []`, `n_classes: 10` |
| `/audit2/` | candidate and methodology library, reads `audit3_ledger.json` | no class-level PF of its own; echoes the ledger | none; it is not an independent count |
| `/audit3/` | kill tribunal, reads `audit3_ledger.json` | **7 buckets**: CRYPTO, EQUITY, COMMODITY, ETF, FOREX, BOND, FUTURES | no PROVEN_T2 cell |
| `/audit4/` | Challenger Ledger, generated 2026-12-13 22:40 ET | **6**: CRYPTO plus ETF, EQUITY, FOREX, COMMODITY, FUTURES | "0 / 10 classes", 81 trials |

The class lists are still not one list. `/audit3` has no MEME, PENNY_STOCK or MUTUAL_FUND bucket.
`/audit4` prints "0 / 10 classes" while its own sections test **6** of the 10; BOND, MEME,
PENNY_STOCK and MUTUAL_FUND have no section there. So the "10" in `/audit4` is the canonical list
from `money_ready_verdict.py`, and the measurement covers 6.

## 2. Class by class

`/audit` numbers are the 2026-12-14 file. `/audit3` numbers are the 2026-11-22 ledger capture,
because today's `/audit3` page loads its table in JavaScript and the HTML carries no values.
Always quote surface + n + cost basis.

| class | `/audit` (verdict, intrabar n/PF) | `/audit3` (net PF, n) | `/audit4` (challenger) | our portfolio hunt |
|---|---|---|---|---|
| CRYPTO | NOT_READY, n 3,999, PF 1.028 | 0.789 (6,926), KILL | MA50200_LS OOS PF 1.353 n 149, CI crosses zero, NOT PROVEN | NOISE: xs_mom12 0.927 vs basket 1.795 |
| EQUITY | NOT_READY, n 431, PF 1.146 | 1.0499 (956), WEAK | KELT 0.925 n 59, UNDER-POWERED (incumbent 1.146) | **CANDIDATE** ens_trend6 1.558 vs 1.336, p 0.0465 |
| COMMODITY | NOT_READY, n 255, PF 1.066 | 0.1505 (50), KILL | KELT 4.529 n 15, UNDER-POWERED | NOISE 0.314 vs 0.158, p 0.42 |
| ETF | INSUFFICIENT_DATA, n 75, PF 0.0796 | 0.9947 (590), WEAK | KELT 1.510 n 52, UNDER-POWERED (incumbent 0.080) | **CANDIDATE** xs_lowvol 0.925 vs 0.815, p 0.0033 |
| FOREX | NOT_READY, n 712, PF 0.627 | 0.8496 (264), WEAK | MA50200 0.714 n 14, UNDER-POWERED | NOISE −0.720 vs 0.132 |
| FUTURES | NOT_READY, n 2 | 1.8719 (4), INSUFFICIENT_N | KELT 0.632 n 33, UNDER-POWERED | **CANDIDATE** 0.866 vs 0.807, p 0.010 |
| BOND | INSUFFICIENT_DATA, n 0 | 0.806 (37), WEAK | no section | bond_etf NOISE 0.428 vs 0.233 |
| MEME | INSUFFICIENT_DATA, n 0 | no bucket | no section | not testable |
| MUTUAL_FUND | INSUFFICIENT_DATA, n 0 | no bucket | no section | not run (see §4) |
| PENNY_STOCK | INSUFFICIENT_DATA, n 0 | no bucket | no section | not run (no clean feed) |

## 3. Where the surfaces agree, and where they do not

**Agree on the only thing that matters for capital: nothing is money-ready.** `/audit` has
`money_ready: []`. `/audit3` has `n_proven: 0`, `n_candidate: 0`. `/audit4` says 0 / 10. Three
different tests, one answer.

**Disagree on equity, in opposite directions, and the reason is test power, not error.**
`/audit4`'s equity challengers lose to the incumbent (best KELT 0.925 vs 1.146). Our ensemble beats
its own basket by +0.222 Sharpe. `/audit4`'s own text explains the gap: its OOS window is ~5 months,
the largest OOS sample any cell reached was 70 trades, so it labels the class UNDER-POWERED. Our
confirm window is 5.0 years. So `/audit4` says "cannot tell", not "no edge". Both can be right.

**Disagree on cost basis, which makes the PFs non-comparable.** `/audit4` charges 4-10 bp by class
(ETF/EQUITY 10, FOREX 4, FUTURES 6, COMMODITY 8, CRYPTO 40). Our cost of record is 0.61 bp (bond
ETF) to 40 bp (crypto), with equity at 12.07 and FX at 7.53. A profit factor quoted without its
cost basis is not comparable to any other.

**Disagree on crypto size.** `/audit` has 3,999 intrabar rows, `/audit3` 6,926 closed rows,
`/audit4` 149 OOS trades. The populations are different, so the PFs are different. No surface
claims a crypto edge.

**One `/audit4` number must never be quoted:** its COMMODITY KELT cell prints 4.529 at n 15, and
an earlier cell printed an infinite PF on 2 trades. The page itself flags that as an artifact of
two winners in a row. Agreed, and the same rule applies to our own n < 30 cells.

## 4. The mutual-fund comparison: prediction fails, selection survives

Our mutual-fund work is not a signal hunt. It asks: **can we predict which fund will perform
best?** The measured answer is no, and the work that shows it is
`34_FINAL_PICKS_2026-11-23/KILOCODE_VSCODE/FUNDS_WHAT_TO_BUY_2026-11-23.md`
plus the 26-defect ledger in `CONTEST/ROUND_01_2026-11-23/FUND_ANALYSIS_DEFECT_LEDGER.md`.
Data: 2021-11-15 to 2026-11-13, 1,254 daily returns, `tools/fund_deep_dive.py`.

Measured, excess of cash:

| vehicle | type | MER | net CAGR | Sharpe (excess) |
|---|---|---|---|---|
| VOO | ETF | 0.03 % | — | 0.645 |
| IVV | ETF | 0.03 % | — | 0.642 |
| FXAIX | index MF | 0.015 % | 11.66 % | 0.641 |
| VFIAX | index MF | 0.04 % | — | 0.639 |
| SPY | ETF | 0.0945 % | 11.49 % | 0.632 |
| FZROX | index MF | 0.00 % | 10.74 % | 0.450 |
| VTI / VTSAX | ETF / MF | 0.03 / 0.04 % | 10.50 / 10.48 % | 0.438 / 0.439 |
| BND | bond ETF | 0.03 % | −0.32 % | −0.648 |

Paired block bootstrap (21-day blocks, 2,000 draws), difference in Sharpe:

| pair | difference | 95 % CI |
|---|---|---|
| FXAIX − SPY | +0.008 | −0.004 .. +0.024 |
| VOO − SPY | +0.013 | −0.001 .. +0.028 |
| VOO − FXAIX | +0.005 | −0.008 .. +0.013 |
| IVV − FXAIX | +0.001 | −0.010 .. +0.011 |
| VFIAX − FXAIX | −0.002 | −0.013 .. +0.009 |

Every pair is indistinguishable. The widest interval is 0.030 Sharpe units.

The decisive test is not a ranking at all. **VTSAX and VTI are two share classes of one fund.** Their
measured difference is the noise of vehicle comparison, and it is +1.07 %/yr of tracking error.
FXAIX against SPY is 0.95 %/yr. With SE(tracking difference) ≈ 38 bp/yr, t ≈ 0.1 for every pair.
**To establish an 8 bp difference at t = 2 you would need 546 years of data.** So no backtest can
rank these funds. The fee gap is a published contract (7.95 bp/yr, FXAIX vs SPY), not a measurement:
buy the cheapest share class because the fee is a certain cost, not because returns proved it.

This is the same lesson as the per-class board, one level up: a ranking over 5-11 near-identical
vehicles cannot be separated by their own returns. It has to come from a deterministic difference
(cost) or a longer, wider panel.

**How the audit surfaces treat the class:** `/audit` MUTUAL_FUND is n 0, PF null,
INSUFFICIENT_DATA, `gate_state: MONITORING`. `/audit3` has no bucket. `/audit2` has no forward row.
`/audit4` has no section. It is a placeholder kept because the canonical list requires it. The
adopted position in the defect ledger is to **disable the mutual-fund prediction agent** and keep
the class as a selection/allocation problem, because NAV is struck once a day: apparent
predictability in a daily NAV series is stale pricing, which is not tradable.

## 5. What this comparison changes in our work

1. `/audit4` is the honest peer to our board: both say nothing is money-ready, and both name the
   window as the binding limit. Our board adds a 5-10 year confirm window and a shift null; theirs
   adds profit factor with bootstrap CIs and a 56-trial crypto deflation. Neither has a forward row.
2. We must quote the cost basis on every number, because the two surfaces charge different costs
   (10 bp vs 12.07 bp on equity).
3. Our three candidates are one long-trend exposure. `/audit4`'s concentration warning (its crypto
   winner lived in 3 of 8 symbols) applies to us directly: our equity edge lives in a 10-mega-cap
   basket chosen in-sample.
4. The mutual-fund class stays a selection problem, not a prediction problem. No `/audit` surface
   should show it as a tracked class until one priced fund pick exists.
