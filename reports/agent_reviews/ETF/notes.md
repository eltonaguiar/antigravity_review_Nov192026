# ETF review - finer grid, alt vol forecasts, weighting/regime variants (2026-12-14)

## Baseline (OOS 2020-01-01.., real FRED rf, 6bp RT cost)
- Hold (EW, 7 symbols): CAGR 14.17%, maxDD -38.1%, Sharpe 0.72, excess Sharpe 0.583.
- Prior best grid (OLS cap1.0/tgt0.10/fl0): CAGR 7.49%, maxDD -14.6%, Sharpe 0.812; naive trail20 0.862, static blend 0.898; 0 prior dominators.
- Universe note: DIA.csv absent from data dir, so ETF = SPY, QQQ, IWM, EEM, XLE, XLF, XLK (7 symbols). Replicated prior best exactly (sanity check).

## Method
- OLS fitted ONLY <=2019-12-31; thresholds/weights/drop-choice also IS-only. Exposure clip(max(floor,target/pv),floor,cap) on ret_next; cash (1-w)*rf, leverage rf+1%/252.
- Swept 1600 configs: 8 forecast families (OLS full/reduced, trail20/60, EWMA.94, 50/50 blend, portfolio-level trail20/EWMA) x caps [1.0, 1.25, 1.5, 1.75, 2.0] x targets [0.05, 0.075, 0.1, 0.125, 0.15, 0.2, 0.25, 0.3] x floors [0.0, 0.25, 0.5, 0.75, 1.0].
- Winner rule: max EXCESS Sharpe (ret-rf) among configs dominating hold on CAGR+DD. Reported repo Sharpe is non-excess, so near-cash configs inflate it - ranked by excess instead.
- Found 91 dominating configs in finer grid (prior grid had 0); all are high-target (0.25-0.30), floor>=0.5, cap>=1.25, avg exposure ~1.2x.

## Winner
- ols_full cap1.25/tgt0.3/floor0.5: CAGR 14.98%, maxDD -33.5%, Sharpe 0.738, excess 0.604, avgExp 1.195x. Dominates hold: YES (point estimate).
- 2x cost stress: CAGR 14.65%, maxDD -33.6%, Sharpe 0.725 - still dominates, margin thinner. Costs are not the binding issue.
- Matched static blend (w*=1.028): CAGR 14.42%, maxDD -39.0%, Sharpe 0.716, excess 0.583 - timing adds only ~0.021 excess Sharpe over it.
- Paired block bootstrap (2000, block20): P(CAGR higher) 0.69, P(DD smaller) 0.47, P(dominates) 0.36; both diff CIs include 0.
- Subperiods vs hold: 2020-21 win (DD cut in COVID crash), 2022-23 lose (DD -25.2 vs -21.3), 2024-26 CAGR up but DD worse (-22.1 vs -19.3). Full-period dominance rests on 2020 DD + leverage in calm bull years.

## What else worked / did not
- Near-tie dominator: trail20_portfolio cap1.25/tgt0.3/floor0.5 CAGR 15.06%, maxDD -31.2%, Sharpe 0.736, excess 0.604.
- Best excess overall (non-dominating): trail20_portfolio cap1.0/tgt0.25/floor0.5 CAGR 13.41%, maxDD -27.2%, Sharpe 0.776, excess 0.614, avgExp 0.966x.
- Regime filter (halve when pv>IS90): winner+regime CAGR 13.97%, maxDD -26.1%, excess 0.618 - better risk-adj, but CAGR < hold so no dominance.
- Weighting: static IS inv-vol winner CAGR 15.61%, maxDD -32.8%, excess 0.622, but matched inv-vol HOLD alone {'sharpe': 0.737, 'cagr_pct': 14.68, 'max_dd_pct': -37.1, 'n_days': 1730} excess 0.6 - mostly weighting, not timing.
- Drop worst-IS symbol (XLF): CAGR 15.19%, maxDD -33.0%, excess 0.604; matched hold ex-XLF excess 0.594. Minor.
- Reported-Sharpe artefact: trail20 tgt0.05 Sharpe 1.174 but excess 0.516 < hold 0.583, CAGR 5.36% - cash-yield inflation, reject.
- Blend50/EWMA/reduced-OLS family bests are near-static (floor-dominated) or below winner excess; OLS full vs trailing forecasts are within noise of each other.

## Caveats / verdict
- Selection: winner chosen from ~1600 OOS configs - by BRIEF rule this is a grid-search artefact; bootstrap conditions on selection and cannot undo it. 91 dominators clustered at high target/floor = leveraged hold with mild timing.
- Economics: avg exposure ~1.2x financed at rf+1%; 2x cost (12bp) barely dents it, but real margin/leverage frictions and the non-excess Sharpe definition flatter low-exposure rivals.
- Verdict: POINT-ESTIMATE DOMINATOR, NOT A PROVEN EDGE: winner beats hold on CAGR and maxDD (also at 2x costs) but reported Sharpe 0.738 is below prior best grid 0.812 and static blend 0.898; excess-Sharpe gain over hold and over its own matched static blend is only ~+0.02, bootstrap P(dominates) is well below 0.5, and the config was selected from 1600 OOS grid configs - treat as grid-search artefact.
