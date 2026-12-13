# FOREX RESULT: NO-IMPROVEMENT

Pre-registered N=9 (TSM/XSM/vol-targeted TSM x 21/63/252d), 10 pairs, daily, next-fix execution, spot-only.
Data: FRED DEXUSEU/UK/JPUS/USAL/USNZ/CAUS/SZUS (Stooq blocked by JS challenge, dropped after 1 failure). Crosses synthesized.
SHA-256 of each CSV in results.json. Window 1999-01-04..2026-12-04; OOS 2010-02-03..2026-12-04, 5 expanding folds,
purge 21 + embargo 21 d, variant picked per fold on train net Sharpe only.

| OOS 2010-2026 | Sharpe | Net return | MaxDD |
|---|---|---|---|
| Strategy gross (2bp model) | 0.04 | +1.5% | |
| Strategy net 2bp | -0.05 | -6.3% | -22.5% |
| Strategy net 4bp (2x) | -0.14 | -13.5% | |
| Strategy net 5bp | -0.19 | -16.9% | |
| EW 10-pair buy-hold (decisive) | 0.23 | +13.9% | -10.0% |
| EURUSD buy-hold | -0.13 | -20.7% | -35.8% |
| Cash | 0 | 0 | 0 |

- Sharpe diff vs EW: 95% block-bootstrap CI [-1.00, +0.43] (includes 0). Bonferroni alpha 0.0056. DSR prob 0.08.
- Positive excess in 1 of 5 folds (fold 1 only). Fold chosen variant was VT_252 every time.
- ~200 independent monthly decisions (>=100 ok).
- Checks: CI>0 FAIL, return>=EW FAIL, DD within +5pp FAIL (-22.5 vs -10.0), 2x cost FAIL, folds>=3 FAIL.
- Best full-sample variants (TSM_252 / VT_252, net Sharpe ~0.15) fall to ~0 on the OOS window; fast variants (21d) are
  destroyed by costs (turnover 0.2-0.3 of gross per day).

Comparison to current bars (PF 0.68 audit3 / 0.62 intrabar): indicative only; these are portfolio Sharpes, not signal PF.
Not tested: carry, PPP value (skipped, no rate/PPP series pulled).

Caveats
- SPOT-ONLY: no swap/carry accrual for strategy or benchmark. Carry is the main known FX premium; omission could flip
  results for either side. The EW long-base benchmark's own carry (USD-quoted bases vs USD, JPY/CHF funding) is also omitted.
- FRED noon-NY fixes, one price per day; not tradable quotes; 2bp may understate retail spreads on crosses.
- Benchmark is long-only EW (Sharpe 0.23 is itself weak); strategy is long/short, so DD/return are not like-for-like.
- Synthetic crosses are derived from USD pairs, not quoted.
- Not run: pytest needs PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 here (a global plugin conflicts on --browser).
