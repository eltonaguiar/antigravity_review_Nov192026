# BOND reviewer notes (2026-12-14)
Hold (EW TLT/IEF/LQD/HYG, OOS): CAGR -0.08%, maxDD -25.4%, Sharpe 0.035. Repo best grid point (cap1.0/t0.20/f0): -0.35% / -25.5% / 0.002; 0 dominating.
Method: IS fit <=2019-12-31 only; OOS 2020-01-01..; FRED DGS3MO cash/borrow (rf+1%/252); cost 6bps RT on |dw|; exposure at t earns ret_next. OOS rf mean 0.0298/yr.
Swept 1400 configs: 7 families x 200 (caps 1-2, targets 0.05-0.30, floors 0-1): OLS full/reduced, trail20/60, EWMA0.94, 50/50 blend, OLS+regime (halve above IS p90).
Forecast OOS log-vol R2 (diagnostic): ols_full=0.6301, ols_reduced=0.6139, trail20=0.5783, trail60=0.5145, ewma94=0.5884, blend50=0.6182.
What worked: see winner below
Winner (max Sharpe among 14 shortlisted candidates, OOS-selected within sweeps): best_sharpe_trail60 CAGR 1.15%, maxDD -11.3%, Sharpe 0.283, dominates_hold=True.
Winner 2x-cost stress: CAGR 1.06%, maxDD -11.5%, Sharpe 0.263. Bootstrap P(dominates vs hold)=0.758 (conditional on selection).
Matched-vol static blend (w*=0.496): 1.57% / -12.6% / 0.379 - the dilution control; timing must beat this, not just hold.
Leverage (cap>1): 123/1120 levered configs dominate hold; best levered Sharpe 0.244 (CAGR 0.99%, DD -11.7%) vs best cap=1 Sharpe 0.283.
Low targets (0.05-0.10) mainly buy cash: shallower DD bought with rf, but timing (cut after vol spikes, re-enter late) gave back much of it; floors >=0.5 forced spend in the bear and hurt.
Best-Sharpe by family: ols_full=0.198 (t0.05/f0.25, 25 dominating), ols_reduced=0.218 (t0.05/f0.25, 27 dominating), trail20=0.251 (t0.05/f0.25, 33 dominating), trail60=0.283 (t0.05/f0.25, 32 dominating), ewma94=0.264 (t0.05/f0.25, 33 dominating), blend50=0.228 (t0.05/f0.25, 28 dominating), ols_full_regime=0.217 (t0.05/f0.25, 23 dominating).
Weighting variants: IS inverse-vol weights {'TLT': 0.16, 'IEF': 0.35, 'LQD': 0.29, 'HYG': 0.19}; IS-worst-Sharpe symbol dropped = TLT (IS Sharpe 0.51). See result.json for vs-EW-hold and own-hold numbers.
Portfolio-level trailing-vol sleeve: see candidates portfolio_level_trail20_* in result.json (single-weight version vs per-symbol sizing).
Regime halving above IS p90: best-Sharpe 0.217 vs plain OLS 0.198; 23 vs 25 dominating configs.
Caveats: (1) every 'best' here is picked on OOS - a grid-selection artefact by construction, bootstrap does not fix selection;
(2) cash rf is real FRED, so cash-heavy configs flatter CAGR ex-post in a period when bonds returned ~0 and T-bills paid up to ~5%;
(3) daily-rebalanced EW aggregation follows repo convention (no hold rebalancing cost); (4) costs are linear RT bps, no spread/impact regime change;
(5) 'drop worst symbol' variants use IS-only choice, but dropping TLT also drops the worst OOS bond - do not read that as foresight.
Verdict: Winner best_sharpe_trail60 dominates EW hold on both CAGR and maxDD in 2020-2026, but it is OOS-selected from 1400 swept configs, so treat as a grid artefact until proven live. Matched-vol static blend Sharpe 0.379 vs winner 0.283: static blend is at least as good, so vol timing adds nothing over constant cash dilution.
Files: reports/agent_reviews/BOND/{script.py,result.json,notes.md}. Script reruns the full sweep + bootstrap and rewrites result.json/notes.md.
