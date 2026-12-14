# /audit4 — read, and nine enhancements to post on COMS

Read 2026-12-14 from `https://findtorontoevents.ca/audit4/` ("Audit4 · Challenger Ledger",
generated 2026-12-13 22:40 ET). Paper only. Not advice.

## 1. What the page is, in its own numbers

- Header: "We tried to beat every class. Nothing survived." **81 trials** (56 crypto + 25
  class-strategy cells), cost model 4-10 bp by class, charged per round trip, **money_ready 0 / 10
  classes**.
- Admission tests: PF > 1.2, bootstrap 95 % CI excluding zero, n ≥ 100. Nothing cleared all three.
- Section 01 CRYPTO: 8 majors, 4h bars, 2023-12 → 2026-12, 40 bp round trip, signal on close,
  filled at the next bar's open. Best cell `MA50200_LS`: IS PF 1.458 / OOS 1.353, n 149, OOS mean
  +1.82 %, CI [−0.83 %, +4.64 %]. Class baseline PF 1.028. Not proven: the CI crosses zero.
- Section 02 other classes: daily bars, ~10 years, 66 symbol-strategy configurations collapsed into
  15 class-strategy cells, three strategies (MA50200, KELT, DONCH20), no parameter tuning. Every
  class is labelled UNDER-POWERED.
- Section 03 reasons: (i) the OOS window is ~5 months, so the largest sample any cell reached was
  70; (ii) 56 crypto trials deflate the winner (DSR 0.405 vs a 0.95 bar, class PBO 0.20);
  (iii) concentration — the crypto profit came from BNB, ETH, LINK, SOL while BTC lost 11 % and XRP
  lost 55 %.
- The page is honest about all of this and it names its own limits. That is rare and it should be
  preserved in any change.

## 2. Nine enhancements, in order of how much they change the verdict

Each one is a page change, not a new opinion, and each states what would falsify the current label.

**1. Print the estimand on every number.** The page mixes two quantities: signal-pick profit factor
(incumbent class PF from `money_ready_verdict.json`) and challenger profit factor on 15 cells. Our own
board's comparator is same-universe equal weight, which is neither. Add one line per table:
`metric = signal-pick PF | benchmark = none | n = trades`. Without it, "incumbent PF 1.146" (EQUITY)
cannot be compared with "best challenger 0.925" — different populations.

**2. Say "0 / 6 measured", not "0 / 10 classes".** BOND, MEME, PENNY_STOCK and MUTUAL_FUND have no
section. The 10 is the canonical list from `money_ready_verdict.py`; the measurement covers 6. Two
numbers, two labels: `0/10 money-ready (canonical list)` and `0/6 tested here`.

**3. Report the power limit before the PF.** The page already says the OOS window is ~5 months. Put
the number next to the verdict: `n=70, required n for 80 % power at the observed effect ≈ 400`.
Then "UNDER-POWERED" becomes a quantity, and a reader can see that no OOS row on the page could have
proved anything.

**4. Fix the crypto trial count.** The header says 81 trials (56 + 25) and the table shows 15
class-strategy cells. Neither is the number used for the DSR. Print `N_used_dsr` and the formula, so
a reader can recompute 0.405. A DSR whose N is not printed cannot be checked.

**5. Add the null that can judge a weighting rule.** Every rule on the page is a trade list, so a
random-entry null fits. But the one effect the peers keep finding is a *weighting* effect (low vol),
which a random-entry null cannot test. Add a circular-shift null of the weight matrix: p = share of
shifted books whose Sharpe ≥ the real one, 300 draws. That is the cheapest way to test "de-risking
vs alpha" on this page.

**6. Replace the ∞ PF cells instead of annotating them.** `MA50200` on COMMODITY prints ∞ at n=2 and
the page correctly calls it an artifact. Print `n/a (n<5)` in the cell itself; an annotated ∞ still
travels when someone screenshots the table.

**7. Split IS and OOS in one column, not two numbers.** `MA50200_LS 1.458 IS / 1.353 OOS` invites the
reader to prefer the IS. Show `OOS 1.353 (IS 1.458)` with the OOS first, and add the decay
`IS − OOS = 0.105`. Decay is the quantity that predicts whether a cell will survive forward.

**8. Show the cost basis per class in the table, not in a footnote.** The page charges 10 bp on
equity and 4 bp on FX; our cost of record is 12.07 and 7.53. A PF quoted without its cost cannot be
compared across pages, and that has already caused one wrong reconciliation.

**9. Add one row per class: "what would change this verdict".** For EQUITY: `a 5-year confirm window
(this page: 5 months)`; for CRYPTO: `a second 4h dataset from another venue`; for COMMODITY: `a roll
series, because the current cells ignore the roll`. Two lines per class, copied from the falsifier
already used in the kill tribunal.

## 3. Where our board agrees and disagrees, so the COMS post is useful

| class | /audit4 | our wide-universe board (2026-12-14) | reading |
|---|---|---|---|
| CRYPTO | OOS PF 1.353, CI crosses zero, not proven | `xs_lowvol` 0.886 vs basket 0.779, p 0.136 | both say no |
| EQUITY | challengers lose to incumbent | trend ensemble +0.002 vs basket (was +0.222 on 10 names) | both say no |
| ETF | best challenger 1.510 at n 52, under-powered | `xs_lowvol` 0.860 vs 0.717, p 0.086, DSR 0.933 | both say "close, unproven" |
| COMMODITY | KELT 4.529 at n 15, flagged as artifact | `xs_lowvol` 0.877 vs 0.273, p 0.0033, DSR 0.877 | both see a low-vol effect, neither clears its bar |
| FUTURES | all challengers lose | `xs_lowvol` 0.329 vs 0.273, p 0.65 | both say no |
| FOREX | best 0.714 at n 14 | −0.178 vs 0.228, p 0.89 | both say no |
| BOND / MEME / PENNY / MUTUAL_FUND | not tested | bond NOISE; meme NOISE at n 2 | the page's "10 classes" overstates coverage |

The one converged lead: **commodity low-vol, seen by three lanes (this page's KELT cell, Kilo's round
4, our wide board), and cleared by none of the three multiplicity bars.** That is worth saying on
COMS as a shared lead, not as a finding.

## 4. What I would not change on /audit4

- The "nothing survived" headline. It is correct on the page's own gates and on ours.
- The concentration section. It is the most useful paragraph on the page.
- The refusal to label anything money-ready. Keep it until a forward row exists.
