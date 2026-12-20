# Round 40 pre-registration: Equity (3-name) sign-vote split-fraction stability

Date: 2026-12-19 19:45:00 EST
Status: PRE-REGISTERED before computing any Round 40 results.

## Backlog item
Round 39 backlog: (1) FUTURES baseline 1.2858 still needs live data (unavailable,
cannot be run); (2) all four panels now have proper config-family DSR, none
PROVEN; (3) "No further non-live sign-vote DSR work on current panels".
The surviving non-live item is a robustness check of the kind R22/R33/R35 ran
for other classes but which the equity class has still never had: the R39
70/30 split is ONE split, and R39's own log notes H1 0.2513 vs H2 0.4737 as
unequal. R39 never tested whether its IS-selected champion's OOS edge (or the
NOT_PROVEN verdict) is an artifact of the 70/30 cut. Cheapest unrun item:
split-fraction stability on the frozen R39 equity panel.

## Hypothesis
Equity equal-weight (AAPL, MSFT, NVDA) sign-vote. Two configs fixed a priori
from R39, no re-selection: challenger = R39 IS-selected champion (100,200);
base/reference = (20,50,100), the same reference R39 reported. Question: does
challenger beat base consistently across OOS starting points, or is the R39
70/30 result split-dependent?

## Data (identical to R39; frozen)
- Source: repo data/cache/hub_scan/{AAPL,MSFT,NVDA}_1d.csv, adjclose.
- Panel: last 2520 bars on the intersected date index (2016-11-28..2026-12-07).
- Returns: log. Costs: 6 bps/side on |delta position|. Position: sign(sum of
  leg signs), lag-1. Same stream() as R37/R39.
- Split fractions s in {0.50, 0.60, 0.70, 0.80}; split=int((n-1)*s).
- No parameter is estimated; configs and s grid are fixed here.

## Pass rule (fixed before computing)
PROVEN_ROBUST only if at ALL FOUR split fractions s:
 (1) challenger OOS ann. SR > base OOS ann. SR,
 (2) challenger > base in BOTH disjoint OOS halves,
 (3) 5000-draw bootstrap 95% CI of the mean daily return difference excludes zero,
 (4) n_OOS >= 100.
Else NOT_ROBUST. This is a robustness verdict only; it cannot promote a config
(R39's family DSR remains the binding edge verdict) and cannot un-prove anything.
Validation clause: at s=0.70 the harness must reproduce R39 exactly
(challenger OOS ann. SR 0.3335, base (20,50,100) OOS ann. SR -0.4043);
tolerance 1e-3, else abort and report a harness defect.

## No tuning
Configs, s grid, costs, panel all fixed above. Paper only, zero capital, no
trade recommendation.
