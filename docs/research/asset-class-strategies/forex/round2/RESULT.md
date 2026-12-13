# FOREX ROUND 2 (CARRY) RESULT: NO-IMPROVEMENT

Pre-registered N=11 (HYPOTHESES.md written before any run; no variants added). Daily, 7 ccys vs USD (EUR GBP AUD NZD JPY CAD CHF),
monthly rebalance, weights applied from t+1 close. Returns are EXCESS over USD cash, with accrual
`spot_ret + (r_f - r_USD)/100/252` (long); unit-tested (flat spot + high rate long => positive; short/low-rate long => negative; JPY/CAD/CHF inverted quotes).
Data: round-1 FRED DEX* spot CSVs + FRED OECD 3m interbank monthly IR3TIB01{US,EZ,GB,JP,AU,NZ,CA,CH}M156N (all fetched first try; SHA-256 in results.json).
Rate for month m usable from the 1st of month m+2 only. Window 2002-07..2026-02-27 (JPY rate starts 2002-04; EZ/GB rates end 2026-01, no stale fill).
OOS 2010-02-03..2026-02-27, 5 expanding folds, purge 21 + embargo 21d, variant chosen per fold on train net Sharpe only.

| OOS 2010-2026 (excess over USD cash) | Sharpe | Net return | MaxDD | Worst 20d | Skew |
|---|---|---|---|---|---|
| Walk-forward strategy gross | -0.30 | -20.7% | | | |
| Walk-forward strategy net 2bp | -0.31 | -21.2% | -24.6% | -5.0% | 0.00 (ex-kurt 8.3) |
| Strategy net 4bp (2x) / 5bp | -0.32 / -0.33 | -21.7% / -22.0% | | | |
| EW 7-ccy long basket WITH carry (decisive) | -0.11 | -14.6% | -34.0% | -7.2% | 0.00 |
| EW spot-only (round-1 style) | -0.07 | -11.1% | -32.4% | | |
| Cash (excess = 0) | 0 | 0 | 0 | | |

- Sharpe diff vs EW: 95% block-bootstrap CI [-0.69, +0.27] (includes 0). DSR prob 0.025. Bonferroni alpha 0.0045.
- Positive excess vs EW in 2 of 5 folds (folds 2, 3). Chosen per fold: CARRY_TF_63, TILT_EW_0.5, CARRY_TF_126, CARRY_LS_2, CARRY_TF_126.
- ~190 monthly decisions (>=100 ok).
- Checks: CI>0 FAIL, return>=EW FAIL, DD within +5pp PASS (-24.6 vs -34.0), 2x cost FAIL, folds>=3 FAIL, decisions PASS.
- Costs are negligible here (monthly turnover ~0.8%/day-weight); the failure is gross, not cost-driven.

Per-variant OOS 2010-2026 net Sharpe (fixed variants, NOT a result, shown only for diagnosis; selecting these on test would be best-of-N):
CARRY_LS_2 0.18, CARRY_LS_3 0.14, CARRY_VS 0.12/0.11, LONG_EW_POS_1pp 0.10, others -0.05..-0.16. All exceed the EW benchmark (-0.11)
but fold-wise selection on train never held them, and the best (0.18) is small, with 95% CI not computed for it and N=11 trials.
Carry-crash profile (full-sample, includes 2008): CARRY_LS_2 net return Sep-Dec 2008 -10.3%, Feb-Mar 2020 -4.2%; vol-scaled 10% variant -16.3% (2008),
-13.1% (2020), OOS maxdd -34%, worst 20d -16.5%. Skew of long/short carry variants -0.55..-0.79 (benchmark ~0): classic negative-skew carry crashes confirmed.

Comparison to current bars (FOREX PF 0.68 audit3 / 0.62 intrabar): indicative only; these are portfolio Sharpes, not signal PF.

Caveats
- 3m OECD interbank rates are a proxy for forward points / swap rates; they ignore actual FX forward basis, broker financing markups and bid/ask on swaps (these would cut carry further).
- Monthly rates lagged 2 months: conservative, understates responsiveness of the signal (costs some carry timing).
- Accrual uses /252 per business day (annual carry right; weekend/Wed-triple swap timing ignored).
- Benchmark EW long foreign basket is weak in 2010-2026 (USD bull market, JPY/CHF zero-rate funding); beating a negative-Sharpe benchmark is not a good bar.
- Excess-over-cash convention: long-only variants hold residual in cash (excess 0); no USD cash yield added to totals.
- FRED noon fixes, one daily price; 2bp may understate retail spreads. Survivorship N/A (fixed G10-ish list; NOK/SEK/SGD omitted).
- Fold-selection chose different variants every fold (instability); only 7 currencies, ~16 yr OOS = few independent carry regimes.
- Verdict: no improvement under the protocol; carry shows a modest raw OOS edge over EW (+0.1..+0.3 Sharpe, unselectable) but not significant and with negative skew.

Files: HYPOTHESES.md, run.py, test_causality.py (6 passed), results.json, data/ (8 rate CSVs).

## Stale EUR/GBP rates: choice and sensitivity (post-hoc, not new trials; results_sens_*.json)
Main run ends the window 2026-02-27 so EUR/GBP rates are never carried forward (their series ends 2026-01-01). Data note: my cached
IR3TIB01* CSVs (fetched earlier, start 1957-2002) are the same FRED series as data_fred/ (start 2004); they differ only in history length.
Extended to 2026-12-04, OOS Sharpe walk-forward (net 2bp) vs EW-with-carry; CI of difference; folds+:
- exEURGBP (5 ccys, only CARRY_LS_2/LONG_EW_POS/TILT_EW valid): +0.03 vs -0.09, CI [-0.30, +0.54], 2/5 folds, maxDD -23.9% vs -31.2%, worst20d -5.8%, skew -0.54. NO-IMPROVEMENT.
- carryfwd (7 ccys, stale EUR/GBP carried to Dec 2026): -0.25 vs -0.11, CI [-0.64, +0.28], 3/5 folds, maxDD -24.0%, worst20d -5.0%. NO-IMPROVEMENT.
Conclusion unchanged either way; stale rates are a limitation of the second case only. HYPOTHESES.md unchanged.
