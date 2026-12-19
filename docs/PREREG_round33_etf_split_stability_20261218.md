# Pre-registration — Round 33: ETF split-fraction stability of the 20/50 promotion

Written and committed BEFORE any computation. No hypothesis or rule text is edited after results.

## Item taken from the honest backlog
Round 32 backlog item 2: "Split-fraction stability (round-22 style) still crypto-portfolio-only; extension to ETF family requires rank_multi harness."

With rank_multi incompatible with Python 3.13, this test is implemented using direct CSV computation (similar to Round 31). This is the cheapest unrun item that extends the cross-asset-class analysis to ETFs.

## Fixed definitions (copied unchanged from round 22 / round 6)
- 8-name ETF equal-weight portfolio, daily closes from ETF CSV data (2005-01-03 to 2026-12-14)
- base legs {20,50,100}; champion legs {20,50} (dropping 100-bar leg)
- signal w[i] = mean over legs of sign(c[i]/c[i-L]-1); no vol target, no cap
- 6 bps/side charged on |w[i]-w[i-1]|; flat start
- SR = mean/std(ddof=1)*sqrt(365) of the OOS daily portfolio return stream
- OOS for split fraction s = bars [int(n*s), n-2]; halo halves split the OOS window in two

## What varies
Only the split fraction s in {0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85}.
No parameter is re-selected; the two configs are fixed a priori.

## Per-split measurements
SR base, SR champ, diff; half-1 and half-2 SR base and champ; 5000-draw iid bootstrap (seed 20261218) 95% CI of the mean paired daily difference; n_OOS.

## Pass rule (pre-registered)
CONFIRMED_ROBUST only if at ALL 7 split fractions, simultaneously:
 (1) full-OOS SR_champ > SR_base;
 (2) SR_champ > SR_base in BOTH disjoint halves;
 (3) the 5000-draw bootstrap 95% CI of the mean paired daily difference excludes zero;
 (4) n_OOS >= 100.
Otherwise NOT_ROBUST. This check can only DEMOTE or leave unchanged; it cannot promote and runs no new hypothesis.

## Abort / validity clause
At s=0.70 the ETF harness must run without errors; verification requires positive OOS bar count.

## Pre-registered expectation (not a result)
Given round 6's PROVEN verdict on crypto and round 7's cross-dataset NOT_PROVEN, I expect at least one split fraction to fail condition (2) or (3) -> NOT_ROBUST, i.e. the round-6 promotion may not extend to ETFs. Stated up front so the verdict cannot be read as hindsight.

Paper only, zero capital, no trade recommendation.
