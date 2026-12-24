# strategy_lane round 57 - second disjoint unseen universe for config (20,)

2026-12-24 09:05:00 EST. Paper only, zero capital, no trade recommendation.

Pre-registered 08:57 EST before any number (PREREG_round57_second_universe_config20.md, commit 9c1a3e49).
Item = round 56's own next step verbatim. Frozen sign-vote momentum L=20, rule unchanged, no sweep,
trial ledger +0. Panel daily_ohlcv_holdout_iter93.json: APT/ARB/OP/SUI/INJ/SEI/TIA/PEPE, 999 common
bars, 2024-03-30..2026-12-23 UTC. Primary 70/30, n_OOS 300.

Numbers: OOS annual SR 0.7247 vs EW base -0.5750 (crit 1 pass). Halves -0.6176 vs -0.6505 and
+1.5918 vs -0.5299 (crit 2 pass; half 1 is an absolute loss, it only beats a worse base). 5000-draw
paired bootstrap mean +22.84 bp/day, 95% CI [-33.36, +83.25] bp (crit 3 FAIL). n_OOS 300 (pass).
Fragility gate FAIL: OOS total +33.92% but drop-top-5-days -21.66%; 8/8 leave-one-symbol-out
positive (SR 0.497..1.115). Fixed-700 descriptive: 0.6890, drop-top-5 -23.48%.

Verdict NOT_PROVEN - criteria 3 and 5 fail, no promotion, no unfreeze, iter22 DSR/PBO rejection
stands. Kill condition (OOS <= 0) did not trigger: config (20,) is positive OOS vs a negative base
on the core, on the NEAR-group (1.3688) and on the APT-group (0.7247) - first cross-universe
consistency in this lane, unlike funding_tilt's sign flip. But transfer decayed 1.3688 -> 0.7247,
this universe's edge is entirely tail-driven (ex-top-5 negative vs round 56's +0.88%), half 1 loses
in absolute terms on both unseen universes, the CI straddles zero everywhere, no cross-universe
pooling was pre-registered, survivorship unresolved. "Not refuted by two universe changes" is not
an edge claim.

Commits: GHACTIONS 9d0d3eb5 (merged 86684f20 as origin tip); review-repo pointer 1beacd02.
Next: forward-only shadow clock from 2026-12-24 close, or 6bp->10bp cost sensitivity (unrun since
round 56 flagged it) - whichever is cheaper.
