# ROUND 2 RESULT: COMMODITY ETF - verdict ARTEFACT-CONFIRMED, and NO PASS (bar still failed)
Paper research only. Pre-registered in HYPOTHESES.md before running. N=19 (16 round-1 unchanged + 3 new), cash = FRED DTB3 (past-only ffill, lag 1d), 5bp/side (and 10bp).
Primary = 8 commodity ETFs (PDBC from 2014-11 -> OOS only 2019-09..2026-12, ~7.3y, ~1 regime cycle: LOW POWER). Futures (roll-spliced, unadjusted) secondary.
Benchmark that decides: EW monthly rebalance 5bp, same ETFs (fully invested, cash-independent).

## Walk-forward OOS (5 expanding folds, 21d embargo, net 5bp)
| ETF stream | Sharpe | Total ret | MaxDD |
|---|---|---|---|
| EW monthly 5bp (decides) | 0.566 | 84.1% | -30.5% |
| EW daily, zero cost | 0.574 | 86.1% | -30.4% |
| GLD alone | 0.747 | 141% | -34.9% |
| Round-1 16 variants, cash 0 (replica of round 1) | 0.517 | 51.8% | -25.0% |
| Round-1 16 variants, T-bill | 0.799 | 91.5% | -22.6% |
| All N=19, T-bill (selected on train) | 0.832 | 78.9% | -18.7% |
(Replica of round 1 matches its RESULT.md: 0.517 / 51.8%.)

N=19 selection: Sharpe diff vs EW +0.266, paired block-bootstrap 95% CI [-0.172, +0.790]; Bonferroni (0.05/19) [-0.404, +1.065]. DSR prob 0.785 (not >0.95).
Criteria: (a) CI excludes 0 FAIL; (b) return >= EW FAIL (78.9% vs 84.1%); (c) DD OK; (d) 2x cost FAIL on return (Sharpe 0.783 vs 0.558 ok, return <EW); (e) positive folds 3/5 needed, got 2/5 FAIL; (f) decisions 1790 (overstated, includes drift) OK.
Folds excess return N=19: +13.1%, -9.0%, +4.0%, -10.3%, -3.6%. PASS = False.
Round-1 16 with T-bill alone: passes b,c,d,e but fails (a) (CI [-0.202,+0.737]) -> still no PASS.

## Artefact quantification (OOS window = last 60%, per variant, net Sharpe, cash 0 -> T-bill; EW 0.566)
Always-invested variants unchanged (csmom, invvol, tsmom_ls). Cash-holding variants rise 0.02-0.17 Sharpe:
tsmom_lf_21 .503->.613, lf_63 .292->.392, lf_252 .582->.659, ma_100 .464->.568, ma_200 .636->.729, voltgt_10 .546->.640, voltgt_15 .577->.596,
donchian_55 .652->.813, donchian_100 .390->.551, donchian_200 .797->.932.
SIGN FLIPS vs EW (of 16 round-1): 3 -> tsmom_lf_21, ma_100 (diff +0.002, a tie), voltgt_10. Futures: 0 flips (all still below EW; secondary).
New variants (T-bill Sharpe): tb_invvol_trend6 1.039, tb_invvol_trend12 0.855, tb_voltgt10_trend12 0.745 (note: whole-window numbers, not selected OOS; do not read as results).
Round 1's "de-risking gives up return" was partly the 0% cash artefact: T-bill added ~0.28 Sharpe to the walk-forward stream and ~13pp return.

## Why still no PASS
- The Sharpe gain is mostly lower vol (10-12% vs 17.7%), not higher return; the selected N=19 stream earns less total return than EW and has 2/5 positive folds.
- Folds 2, 4, 5 lose to EW (commodity bull-run years: trend filters sit in cash). Bootstrap CI of +-0.5 Sharpe on 7y cannot resolve a 0.27 edge.
- Best of N on the full window (trend6 1.04) is selection on test data, not a result.
## Futures (secondary, weak evidence)
N=19 T-bill OOS (2011-05..2026-12): Sharpe 0.438 vs EW 0.552, return 50% vs 172%, 1/5 folds. Round-1 16 w/ T-bill 0.429. T-bill does not rescue futures (T-bill rates before 2004 = 0 in selection training only).

## Caveats
- Cash weight = max(0, 1 - gross); no short rebate/borrow cost; Sharpe is on total returns, not excess over cash.
- Decisions count includes drift rebalances. Survivorship: fixed ETF list. USO/UNG roll drag is in adjclose.
- Sign flips among non-selected variants are small-margin (ma_100 +0.002); the material effect is the +0.28 Sharpe level shift.
- A future test needs longer history (e.g. adjusted futures) or fresh forward data; this window cannot confirm or kill a 0.27 Sharpe edge.
Reproduce: `python run.py --offline`; `python test_causality.py` (4 tests OK). Data/hash in results.json.
