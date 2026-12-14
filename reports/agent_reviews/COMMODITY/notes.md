# COMMODITY review — beating the leverage-frontier baseline

Data/universe: GLD+SLV only (USO.csv absent from the data dir; matches baseline docs). OOS 2020-01-01..2026-11-18, n=1730.
Rules honoured: OLS fitted on IS <=2019-12-31 only; w_t from data <=t earns ret_next; 10bps RT cost on |dw|; real FRED DGS3MO rf (cash earns rf below 1x, rf+1%/252 above); no new data.
Note: log_vol20/60 features are daily-scale vols, so trailing vols are annualised (x sqrt252) before use — unlike the OLS target, which is already annualised.
Baseline (documented): hold CAGR 14.18%, maxDD -48.6%, Sharpe 0.631. Best-Sharpe grid point cap1.0/t0.10/f0: 9.37/-16.8/0.857 (does not dominate). Pre-registered dominating cap1.5/t0.20/f0: 14.23/-33.8/0.717.
Reproduced hold here: 14.17/-48.6/0.630 (0.01pp rounding vs docs); reproductions of both baseline configs match the docs exactly.

## What I tried
Sweep: 7 vol forecasts (OLS full 6-feat, OLS reduced 3-feat, trailing 20d, trailing 60d, EWMA lambda0.94 on squared rets, 50/50 OLS+trail20, 50/50 OLS+EWMA) x {plain, regime-halved above IS p90 of predicted vol} x 200 configs (cap 1.0-2.0, target 0.05-0.30, floor 0-1.0) = 2800 configs, equal weight.
Plus: inverse-vol sleeve weights at winner params; GLD-only/SLV-only at winner params (SLV dropped on IS Sharpe 0.23 vs GLD 0.53, IS rows only); causal exposure smoothing (alpha 0.5) at the baseline config; 2x-cost stress on every candidate.
Winner rule (in script.py): max Sharpe among dominating configs in the equal-weight full-universe sweep. GLD-only/inverse-vol are not winner-eligible (different universe/weighting).

## What worked
Winner: EWMA94 + regime, cap1.25/target0.15/floor0.75 -> CAGR 14.99%, maxDD -25.2%, Sharpe 0.863; dominates hold on both; 2x costs: 14.47/-25.6/0.838, still dominates.
Vs baselines: +0.81pp CAGR / +23.4pp DD / +0.232 Sharpe vs hold; +0.76pp / +8.6pp / +0.146 vs cap1.5/t0.20/f0; Sharpe +0.006 vs the 0.857 best-Sharpe point (whose CAGR is only 9.37%).
Plateau, not a spike: neighbouring EWMA-regime configs (cap 1.0-2.0, target 0.10-0.20, floor 0.5-0.75) sit at Sharpe ~0.82-0.95. Avg exposure GLD 0.94, SLV 0.69 — floor 0.75 plus regime halving does most of the work; cap rarely binds.
Regime halving is the active ingredient for EWMA: same params without regime Sharpe 0.699, DD -37.8%.
Trailing-60d is the simplest robust family: plain best-dominating 15.29/-28.3/0.795 (cap2.0/t0.20/f0), regime 15.27/-27.6/0.825; at the fixed baseline config it already dominates (14.91/-28.2/0.790) and its 2x-cost versions still dominate.
Inverse-vol at winner params: 14.53/-23.3/0.885 (Sharpe/DD better, CAGR lower; 2x-cost CAGR 13.93% no longer dominates).
GLD-only at winner params: 14.86/-22.4/0.973 vs 2-symbol hold — flattering comparator, single-name concentration; 2x costs no longer dominate (14.06%). Reported, not adopted.
Smoothing OLS exposure (alpha0.5) at the baseline config: 14.56/-33.0/0.729 — small gain over 0.717, not pursued.

## What did not work
OLS full/reduced and both blends never beat EWMA/trailing-60 on dominating Sharpe (best 0.72-0.81). At fixed cap1.5/t0.20/f0: EWMA 0.766 and trail60 0.790 above OLS-full 0.717, trail20 0.702 below — consistent with docs (vol model adds nothing over trailing vol, OOS R2 delta -0.009).
Trailing-20 plain is the weakest dominating family (best 0.679, DD -40.0%).
Max-Sharpe overall (EWMA-regime cap1.0/t0.05/f0, Sharpe 1.323) has CAGR only 6.38% — Sharpe alone buys de-risking, not dominance.
SLV-only at winner params still dominates hold (14.51/-32.7/0.707) but far below GLD-only; dropping SLV is justified on IS keepers, not adopted as winner.

## Caveats / trust
Winner was selected over ~2800 OOS configs: a grid-search artefact until validated on future data. Bootstrap (paired stationary, block20, 5000 samples, conditional on choice): P(dominates)=0.576, P(DD smaller)=0.9996, P(CAGR higher)=0.577; DD diff +13.9pp CI [+4.5,+25.5], CAGR diff +0.53pp CI [-7.7,+7.4] — drawdown gain robust, CAGR gain not (baseline config P(dominates)=0.49).
Subperiods: 2020-22 winner 6.5/-23.0/0.443 vs hold 8.41/-29.1/0.456 (lags CAGR, shallower DD); 2023+ winner 22.05/-25.2/1.179 vs hold 18.85/-48.6/0.746. Edge concentrated post-2023.
Costs are not the binding risk for the winner (2x still dominates); selection bias and regime dependence are.
Bottom line: EWMA-regime winner beats every baseline point on the (CAGR, DD) pair and ties/beats best Sharpe, but trust the DD improvement, distrust the CAGR edge and exact params. Trail60 plain is the lower-maintenance alternative (0.795, 2x-robust).
