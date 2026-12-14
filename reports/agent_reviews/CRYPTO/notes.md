# CRYPTO agent review (2026-12-14)
Hold (OOS 2020-01-01+): CAGR 48.16% DD -76.5% Sharpe 0.952.
Published best-Sharpe: cap1.0/tgt0.10/fl0 OLS -> CAGR 10.88% DD -18.7% SR 1.068; 0 dominating.
Replication check (matrix vs published code): baseline_best_sharpe_replication: Sharpe 1.068 CAGR 10.88% DD -18.7% dom=False 2xcost SR 1.012 CAGR 10.26%.
Sweep: 8 vol families x 200 (capx target x floor) = 1600 configs, real FRED rf, 20bp RT cost.
Families: OLS full/reduced/2-feat (IS-fit <=2019 only), trail20, trail60, EWMA94, 50/50 OLS+trail20 blends.
Variants retried: regime halve above per-symbol IS p90, inverse-vol weights, drop worst-IS symbol.
Worst-IS symbol dropped in variant: ADA-USD (IS CAGR -65.1%, IS-only choice).
## Results (cost_stress_x2 in result.json per candidate)
- baseline_best_sharpe_replication: Sharpe 1.068 CAGR 10.88% DD -18.7% dom=False 2xcost SR 1.012 CAGR 10.26%
- trail60_best_sharpe: Sharpe 1.516 CAGR 6.92% DD -7.9% dom=False 2xcost SR 1.500 CAGR 6.84%
- ewma94_best_sharpe: Sharpe 1.471 CAGR 6.67% DD -7.9% dom=False 2xcost SR 1.433 CAGR 6.49%
- ols_full_best_sharpe_finergrid: Sharpe 1.362 CAGR 7.03% DD -9.5% dom=False 2xcost SR 1.307 CAGR 6.72%
- ols_reduced_best_sharpe: Sharpe 1.414 CAGR 7.35% DD -9.5% dom=False 2xcost SR 1.374 CAGR 7.13%
- trail20_best_sharpe: Sharpe 1.352 CAGR 6.72% DD -8.8% dom=False 2xcost SR 1.302 CAGR 6.46%
- blend_best_sharpe: Sharpe 1.376 CAGR 6.84% DD -9.0% dom=False 2xcost SR 1.328 CAGR 6.59%
- dominating_best_cagr: Sharpe 0.962 CAGR 49.21% DD -76.4% dom=True 2xcost SR 0.959 CAGR 48.92%
- balanced_maxCAGR_DDgt-30: Sharpe 1.115 CAGR 19.11% DD -28.1% dom=False 2xcost SR 1.094 CAGR 18.70%
- regime_trail60_best: Sharpe 1.484 CAGR 6.55% DD -7.8% dom=False 2xcost SR 1.466 CAGR 6.47%
- invvol_trail60_best: Sharpe 1.544 CAGR 7.28% DD -8.2% dom=False 2xcost SR 1.526 CAGR 7.19%
- dropworst_trail60_best: Sharpe 1.544 CAGR 7.03% DD -7.9% dom=False 2xcost SR 1.527 CAGR 6.95%
- dominating_best: dominating_best_cagr: Sharpe 0.962 CAGR 49.21% DD -76.4% dom=True 2xcost SR 0.959 CAGR 48.92%; n_dominating=17/1600.
Winner (max Sharpe among candidates): invvol_trail60_best: Sharpe 1.544 CAGR 7.28% DD -8.2% dom=False 2xcost SR 1.526 CAGR 7.19%.
Winner params: {'family': 'trail60', 'cap': 1.0, 'target_vol': 0.05, 'floor': 0.0, 'regime_halve_above_IS_p90': False, 'portfolio_weight': 'invvol', 'dropped_symbol': None, 'cost_bps_rt': 20.0}; mean exposure 0.091, mean |dw|/sym/day 0.0014.
Winner 2x-cost stress: SR 1.526 CAGR 7.19% DD -8.2%. Extra drag ~7bp/yr.
Matched-vol static blend for winner (w*=0.076, no timing): SR 1.552 CAGR 7.31% DD -8.5%.
Subperiods winner SR: 2020-22 1.260 (hold 1.276); 2023-26 1.782 (hold 0.612).
Winner bootstrap (2000, block20): P(dom)=0.061 P(DD smaller)=1.000.
## What worked / did not
- Finer target grid (0.05) and smoother vol forecasts (trail60/EWMA) raise Sharpe mainly by cutting exposure and turnover at 20bp RT; caps rarely bind at low targets.
- OLS reduced/2-feat and blends do not beat plain trail60/EWMA on Sharpe; OLS full adds ~nothing over trailing vol (known R2 delta +0.0045).
- Regime/inv-vol/drop-worst variants: see candidate rows; none transforms CAGR toward hold's 48%.
- Dominating: 17/1600 configs, all floor=1.0 near-hold (w~1.01); best CAGR 49.21% DD -76.4% SR 0.962 - margins <=1.1pp CAGR / <=0.1pp DD vs hold = noise, Sharpe below baseline best.
## Caveats
- ALL reported winners are selected on OOS (grid artefacts per brief rule 1); IS-only choices were OLS fit, IS p90 thresholds, worst-IS drop.
- Winner Sharpe is flattered by rf on ~90% cash under real FRED rf; matched static blend above shows how much is dilution vs timing.
- SHIB (2021) and SOL (2020-06) have no IS data and enter the panel on listing, exactly as published code; early-OOS panel is 8 names.
- Costs are linear 20bp RT on |dw| per symbol; no slippage/spread widening in crashes. 2x stress in result.json.
- Bootstrap is paired stationary (block20, 2000 samples), conditional on the selected config; it cannot undo selection bias.
Verdict: Winner beats published best Sharpe but does NOT dominate hold (CAGR far below hold); it is an OOS-grid-selected artefact, largely a low-exposure/cash-yield effect (see static blend in notes), so distrust it as a live config without fresh OOS. 17/1600 floor=1 near-hold configs dominate on rounded metrics by noise-level margins (best CAGR 49.21% DD -76.4%, Sharpe 0.962 below baseline best), so treat dominance as nil.
