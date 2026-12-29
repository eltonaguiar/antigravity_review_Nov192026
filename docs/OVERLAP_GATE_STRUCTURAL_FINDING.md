# Overlap gate: structural finding (not a retirement task)

Status: the `top-5 overlap below 50%` gate stays RED and WATCHED. Nothing about
the gate or its threshold was changed.

## What we measured

The gate flags the five most-overlapping strategies in the book. In the current
ledger all five sit far above 50%:

| Strategy | Overlap vs the rest of the book |
|---|---|
| R3-MIMO | 98.2% |
| CRYPTO_BB_BREAKOUT | 93.9% |
| HEN-TAC-CRY-MOM12 | 81.2% |
| HERMES-N02 | 80.1% |
| HEN-TAC-CRY-DONCH20 | 73.3% |

Share-of-smaller on calendar position-days: every one of the ten pairs among
these five exceeds 50% (min 75.4%, max 95.6%).

## Why retiring them does not fix it

We simulated retiring four of the five (keeping R3-MIMO) on copies of the
ledger: R3-MIMO alone still measures 98.2% overlap against the remaining book.
A full pairwise pass over the canonical ledger (223 strategies, calendar-day
share-of-smaller) finds 16,151 pairs above 50%; making every pair pass would
require retiring 196 of 223 strategies.

Retiring 196 of 223 strategies is not the answer. The number is the finding:
the book is effectively one correlated exposure (crypto momentum dominating),
so a per-strategy overlap gate cannot be greened by cherry-picking a few names.

## What the red means now

- Keep the gate visible and failing; it is telling the truth about the book.
- The real fix is diversification at the strategy-authoring level (new,
  genuinely uncorrelated families), not deleting correlated ones.
- ELI5: five friends all betting on the same horse look like five bets, but if
  the horse loses, all five lose. The gate counts horses, not friends.

## Related finding (D3): convention fit and tradeable fill are mutually exclusive

`tests/test_t4_convention_split.py` requires the artifact to satisfy BOTH
`within >= 80%` (self-consistency) and `tradeable_row >= 80%` (executable
fills). Measured on this ledger, no convention map satisfies both:

| Map | Convention fit | Tradeable fill |
|---|---|---|
| tracked map (stale vs panel) | 31.8% (253/795) | 95.09% PASS |
| regenerated with the current panel | 89.4% (784/877) | 31.78% FAIL |

The ledger's returns are self-consistent only under same-bar (look-ahead)
conventions. That makes the T4 red a property of the ledger's return
construction, not of the convention map, and explains why it is red on main
too. ELI5: the recorded profits were calculated as if you could buy at the
price you only saw afterwards; any honest (next-bar) fill can't reproduce them.

## Related verified result (D1)

The four identical-timestamp FU-03 rows are flat no-op round trips
(entry price = exit price, gross 0.0, net -0.06 = costs only, session close).
A simulated retirement of exactly those four rows (from both `all_trades.json`
and `all_trades_canonical.json`, counts recomputed) gives 6 PASS / 3 FAIL:
`no identical-timestamp (zero-duration) trades` PASSES, identity and undated
stay PASS. The real ledger was NOT modified - the retirement still awaits
explicit approval. Script: scratch `apply_retirement.py` (backups + identity
assert + dry-run).
