# Pre-registration — Round 22: OOS-split stability of the round-6 PROVEN promotion

Written and committed BEFORE any computation. No hypothesis or rule text is edited after results.

## Item taken from the honest backlog
The log's most-repeated never-done backlog item (rounds 7, 8, 10, 11 backlogs): "report the
20/50 vs 20/50/100 comparison as a function of dataset ... so the log states plainly that the config
choice is dataset-dependent." Round 21 closed the cross-dataset half (Yahoo 5y restored, gate re-ran
NOT_PROVEN, reproducing round 7). What remains is the OTHER dependence round 6 itself flagged: its
PROVEN verdict rested on ONE 70/30 split whose half-1 was thin (champion better by only +0.057 SR,
both configs losing money there). This round asks whether that PROVEN survives the choice of OOS
starting point, holding both configs fixed.

## Fixed definitions (copied unchanged from compute_round6_gate.py)
- 8-name crypto equal-weight portfolio, daily closes from `daily_ohlcv.json`.
- base legs {20,50,100}; champion legs {20,50}.
- signal w[i] = mean over legs of sign(c[i]/c[i-L]-1); no vol target, no cap.
- 6 bps/side charged on |w[i]-w[i-1]|; flat start; p[i] = w[i]*r[i] - |w[i]-w[i-1]|*cost.
- SR = mean/std(ddof=1)*sqrt(365) of the OOS daily portfolio return stream.
- OOS for split fraction s = bars [int(n*s), n-2]; halo halves split the OOS window in two.

## What varies
Only the split fraction s in {0.55, 0.60, 0.65, 0.70 (round-6 value), 0.75, 0.80, 0.85}.
No parameter is re-selected; the two configs are fixed a priori.

## Per-split measurements
SR base, SR champ, diff; half-1 and half-2 SR base and champ; 5000-draw iid bootstrap (seed
20261214) 95% CI of the mean paired daily difference; n_OOS.

## Pass rule (pre-registered)
CONFIRMED_ROBUST only if at ALL 7 split fractions, simultaneously:
 (1) full-OOS SR_champ > SR_base;
 (2) SR_champ > SR_base in BOTH disjoint halves;
 (3) the 5000-draw bootstrap 95% CI of the mean paired daily difference excludes zero;
 (4) n_OOS >= 100.
Otherwise NOT_ROBUST. This check can only DEMOTE or leave unchanged; it cannot promote and runs no
new hypothesis.

## Abort / validity clause
At s=0.70 the harness must reproduce round 6: champion SR 1.560 +/- 0.02 and base SR 0.803 +/- 0.02.
If not, the run is INVALID (harness mismatch) and no verdict is issued.

## Pre-registered expectation (not a result)
Given round 6's thin half-1 and round 7's cross-dataset failure, I expect at least one split fraction
to fail condition (2) or (3) -> NOT_ROBUST, i.e. the round-6 PROVEN is split-dependent. Stated up
front so the verdict cannot be read as hindsight.

Paper only, zero capital, no trade recommendation.
