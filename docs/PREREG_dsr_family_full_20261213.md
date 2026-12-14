# Pre-registration — Deflated Sharpe over the FULL accumulated trial family
written: 2026-12-13 21:32:00 EST, BEFORE any harvesting or computation
scope: paper only, zero capital, no trade recommendations

## Question
The lane's best crypto result (TS-momentum 20/50, capped, pooled OOS SR 1.542 on the 8-name
daily panel; yahoo-5y replay 1.096) survived a DSR computed against a 12-trial sub-family
(round3, DSR 0.788 at N=12). It has never been deflated against the FULL family of
configurations this lane has evaluated. This run asks: is the best result distinguishable
from the expected maximum of the whole accumulated trial set?

## Family definition (fixed now, applied mechanically)
Source files (as of run start): C:/Users/zerou/diag/strategy_lane/hyp_*.json, round*.json,
results_*.json, multi_results_*.json.
An entry is a *trial SR* if and only if:
 1. it is a numeric value under a key in {ann_sharpe, sharpe, sr, oos_sharpe}; and
 2. its parent JSON object also carries key "n" with value in [280,320] (per-symbol OOS,
    n=299/300) or in [2300,2500] (pooled OOS stream, n=2392/2400); and
 3. the entry is either (a) inside a dict keyed by a crypto panel symbol
    (BTCUSDT ETHUSDT SOLUSDT XRPUSDT NEARUSDT BNBUSDT ADAUSDT DOGEUSDT/USDT), or
    (b) a pooled 2300-2500-bar entry in a file whose text names crypto (BTC/crypto/USDT);
 4. files whose own "markets"/"universe" field names equities, forex, commodity, futures,
    bond, ETF or mutual funds are excluded unless the entry is symbol-keyed per rule 3a.
Dedupe: keep one entry per (artifact file, JSON path). Additionally drop an entry when its
final two path components, lowercased and stripped to alnum, equal those of an already-kept
entry AND its SR rounds to the same 3 decimals (same config replayed, not a new trial).
Every kept and dropped entry is written to the result artifact for audit.

## Statistics
champion SR      = max(homogeneous trial SRs)  [reported; must equal 1.542 +- 0.01 for the
                   round3 family, else the harvest is wrong and the run aborts]
N_trials         = size of the deduped family
T                = median n of the family
skew, kurt       = of the champion's OOS return stream (recomputed from daily_ohlcv.json,
                   same code path as hyp_dsr_pbo_donchian_20261213.py)
sr0              = sqrt(Var(trial SRs, ddof=1)) * [(1-g)Z^{-1}(1-1/N) + g Z^{-1}(1-1/(Ne))]
DSR              = Phi( (SR_champ - sr0) * sqrt(T-1) / sqrt(1 - skew*SR + (kurt-1)/4*SR^2) )
(annualisation sqrt(365), identical to the round3/round4 implementation, so 0.788 at N=12 is
a reproduction check.)

## Pass rule (fixed)
PROVEN only if DSR >= 0.95 at the full N. If N < 12, or the champion does not reproduce
(1.542 +- 0.01), abort and report the abort as the result.
This test can only DEMOTE: DSR is a multiplicity correction, not a promotion gate. The standing
promotion gate also requires the OOS metric to beat base, both disjoint halves to be better, a
5000-draw bootstrap 95% CI of the mean difference excluding zero, and n_OOS>=100. DSR alone
never satisfies that, so no promotion is possible from this run regardless of outcome.

## Not tested here (stays open)
No parameter is re-estimated. No OOS data is used for tuning. Cross-class DSR (equities/ETF/
FX/commodity/futures streams) is deliberately excluded — mixing evaluation streams inflates
the trial-SR variance and would bias DSR downward for reasons unrelated to multiplicity.
