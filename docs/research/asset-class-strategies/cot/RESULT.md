# RESULT: CFTC COT positioning (commodity/FX/equity-index ETFs) - verdict NO-IMPROVEMENT
Paper research only. CFTC legacy futures-only deacot2005..2026 (22 zips, SHA-256 in results.json), Yahoo adjclose ETFs, cash = DTB3 lagged 1 bday.
N=8 pre-registered variants (HYPOTHESES.md), 5 expanding folds (start 30%), 21d embargo, selection on train only, 5bp/side (2x = 10bp).
Benchmark = equal-weight monthly rebalance of same 10 ETFs, same costs, fully invested. Window 2011-11..2026-12, OOS 2016-05..2026-12 (10.6y).
Timing: Tuesday as-of value usable from Monday (Tue+6d), traded at that close, earns next day. test_causality.py: 4 tests OK (publication lag, feature truncation, daily-weight truncation, next-bar).

Mapping (ETF is NOT the future: roll/contango, fees, tracking): GOLD-GLD, SILVER-SLV, WTI-USO, NATGAS-UNG, COPPER-CPER, CORN-DBA (basket, imperfect), EURO-FXE, YEN-FXY, E-MINI S&P-SPY, NASDAQ-100-QQQ.

| OOS (net 5bp) | Sharpe | Total ret | MaxDD |
|---|---|---|---|
| Walk-forward strategy | 0.790 | 83.3% | -12.4% |
| EW same 10 ETFs | 0.610 | 104.8% | -23.1% |
| SPY (single index) | 0.828 | 301% | -33.7% |
| Strategy gross | 0.828 | - | - |
| 2x cost: strategy / EW | 0.752 / 0.600 | | |

Sharpe diff +0.180, block-bootstrap 95% CI [-0.059, +0.473] (includes 0); Bonferroni 99.38% CI [-0.143, +0.579]. Deflated Sharpe prob (N=8) 0.967 - this tests Sharpe vs the selection-noise null, NOT vs the EW benchmark, so it does not rescue the result.
Folds with positive excess return: 1/5 (-0.008, -0.010, -0.064, +0.036, -0.091); need >=3. contra_52 selected in all 5 folds.
Criteria: (a) CI excludes 0 FAIL; (b) return >= EW FAIL (83% vs 105%); (c) DD OK pass; (d) 2x FAIL (Sharpe ok, return < EW); (e) folds FAIL; (f) decision days 2652 pass but overstated (counts drift-rebalance days).

All variants, net full-sample-from-first-test (Sharpe / ret / DD): contra_52 .79/.83/-.12; contra_156 .75/.73/-.14; contra_260 .80/.78/-.12;
trend_2 .38/.31/-.20; trend_4 .51/.45/-.16; trend_8 .54/.47/-.14; comm_156 .74/.68/-.14; combo .75/.71/-.13; EW .61/1.05/-.23. Gross/2x per variant in results.json.

## Caveats
- The Sharpe edge is mostly de-risking: positions are 0/0.5/1 so average exposure is ~50% with the rest in T-bills (4% yrs); lower vol and DD, lower return than EW. Sharpe here is of total return (not excess over cash), same for both sides.
- Contrarian spec beat trend-following (trend variants Sharpe 0.38-0.54 < EW), consistent with COT extremes carrying some mean-reversion info, but excess return is not significant and negative in 4/5 folds. Hedger tilt adds nothing over contrarian.
- Legacy report: non-commercial/commercial, not managed money. Indices/FX commercial = dealers, interpretation loose. COT rows for holiday weeks may publish late; Monday rule plus next-day earning covers it conservatively.
- Single contract per ETF (DBA corn only); ETF returns include roll drag and FX ETFs interest; USO/UNG poor trackers. Fixed list, survivorship caveat; CPER start limits window to 15y, ~10 independent regimes at most. Weekly signals => real independent decisions far fewer than 2652.
- Peer PF stats (commodity 1.0498/251, forex 0.6231/702, equity 1.1507/422) are signal-pick PFs, not Sharpe: not comparable.
- No UUP (USD index) leg; no shorts, no financing costs. Yahoo/CFTC fetches succeeded; no source failures (fetch_log empty).
Reproduce: `python run.py --offline`; `python test_causality.py`.
