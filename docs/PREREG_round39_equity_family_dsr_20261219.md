# Round 39 pre-registration: Equity (3-name) sign-vote accumulated-family DSR

Date: 2026-12-19 13:31:00 EST
Status: PRE-REGISTERED before computing any Round 39 results.

## Backlog item
Round 38 backlog: (1) FUTURES needs live data; (2) freeze dated panel copy —
executed inside this run's artifact (panel dates/hash recorded, raw panel NOT
modified); (3) "No further non-live sign-vote DSR work on current panels".
That blanket claim has never been tested for the equity class under the
proper config-family definition: Round 31 treated 3 symbols as trials
(N=3, NOT_TESTED) and Round 32 treated SPY alone days as trials (N=1657) —
both superseded constructions, exactly as Round 34's N=8-symbols-as-trials
was superseded by Round 36. Cheapest unrun item: equity equal-weight
sign-vote config-family DSR, N=configs, mirroring R36 (crypto) / R37 (ETF).

## Hypothesis
Equal-weight 3-name equity portfolio (AAPL, MSFT, NVDA), sign vote over
momentum legs {10,20,30,50,100,200}. Family: all 1-leg and 2-leg configs,
N=21. Champion = max IS Sharpe. If the equity sign-vote family genuinely
survived multiplicity, its IS-selected champion would clear DSR>=0.95 OOS.

## Data (frozen for this run; recorded before computing)
- Source: repo data/cache/hub_scan/{AAPL,MSFT,NVDA}_1d.csv, adjclose.
- Panel: last 2520 bars on the intersected date index of the 3 symbols
  (same bar count as Round 37 ETF panel). Dates recorded in artifact.
- Split: 70/30 IS/OOS on the return stream (as R37: split=int((n-1)*0.70)).
- Returns: log. Costs: 6 bps/side on |delta position|, same-bar as prereg.
- Position: sign(sum of leg signs), lag-1 (pos[:-1] x logret), per R37 stream().

## Pass rule (fixed before computing)
PROVEN only if DSR >= 0.95 AND N >= 12 AND T_OOS >= 100; else NOT_PROVEN.
Also report OOS halves and 5000-draw bootstrap 95% CI (seed 39) as standing
context; CI/halves do not override the DSR pass rule.
Promotion (standing gate) additionally requires OOS > base AND both halves
better AND bootstrap CI of mean difference excluding zero AND n_OOS>=100 —
base here is the (20,50,100) reference reported for context only.

## No tuning
Family, legs, split, cost, panel length all fixed above. No parameter is
selected on OOS data. Paper only, zero capital, no trade recommendation.
